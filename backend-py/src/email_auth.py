"""Single-use email challenges shared by all API workers."""
from datetime import datetime, timedelta, timezone
from email.utils import parseaddr
import hashlib
import hmac
import logging
import os
import secrets
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, PyMongoError
import requests

from models.userModel import check_password_bytes
from utils.password import Password

log = logging.getLogger(__name__)
TTL = 600
RESEND_WAIT = 60
MAX_TRIES = 5


def now():
    return datetime.now(timezone.utc)


def unavailable():
    return HTTPException(503, "Email authentication is temporarily unavailable. Please try again later.")


def invalid():
    return HTTPException(400, "That code is incorrect or expired. Check the latest email or request a new code.")


class Address(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class CodeRequest(Address):
    purpose: Literal["login", "reset"]


class Verify(Address):
    challenge_id: str = Field(pattern=r"^[0-9a-f]{48}$")
    code: str = Field(pattern=r"^[0-9]{6}$")


class Reset(Verify):
    new_password: str = Field(min_length=12, max_length=72)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, value):
        return check_password_bytes(value)


class EmailAuth:
    def __init__(self, database, api_key, sender, secret):
        self.users = database["user"]
        self.state = database["email_challenges"]
        self.state.create_index("expires", expireAfterSeconds=0)
        self.api_key = api_key
        self.sender = sender
        self.key = hmac.digest(secret.encode(), b"qurate/email-auth/v1", "sha256") if secret else None

    def delivery(self):
        if not self.api_key or not self.sender or not self.key:
            return "unavailable"
        if parseaddr(self.sender)[1].lower().endswith("@resend.dev"):
            return "testing"
        return "configured"

    def digest(self, *parts):
        if not self.key:
            raise unavailable()
        return hmac.new(self.key, "\0".join(parts).encode(), hashlib.sha256).hexdigest()

    def limit(self, bucket, identity, maximum, seconds):
        current = now()
        bucket_id = self.digest(bucket, identity, str(int(current.timestamp()) // seconds))
        try:
            record = self.state.find_one_and_update(
                {"_id": bucket_id}, {"$inc": {"count": 1}, "$setOnInsert": {
                    "expires": current + timedelta(seconds=seconds * 2)
                }}, upsert=True, return_document=ReturnDocument.AFTER,
            )
        except PyMongoError:
            raise unavailable() from None
        if record["count"] > maximum:
            raise HTTPException(429, "Too many requests. Wait a few minutes before trying again.")

    def send(self, email, purpose, code=None):
        if purpose == "notice":
            subject = "Your Qurate password was changed"
            text = ("Your password was changed and your previous sessions were signed out. "
                    "If you did not make this change, secure your email account and reset your Qurate password.")
        else:
            action = "sign in to Qurate" if purpose == "login" else "reset your Qurate password"
            subject = "Your Qurate sign-in code" if purpose == "login" else "Reset your Qurate password"
            text = (f"Use this code to {action}.\n\n{code}\n\n"
                    "It expires in 10 minutes. Keep it private, even if someone asks for it. "
                    "If you didn't request this code, you can ignore this email.")
        try:
            result = requests.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"from": self.sender, "to": [email], "subject": subject, "text": text},
                timeout=(3, 8), allow_redirects=False,
            )
            if result.status_code in (200, 201):
                return True
            log.warning("Email authentication delivery rejected (%s)", result.status_code)
        except requests.RequestException:
            log.warning("Email authentication delivery unavailable")
        return False

    def deliver_code(self, email, purpose, code, key, challenge_id):
        if not self.send(email, purpose, code):
            try:
                self.state.update_one({"_id": key, "challenge": challenge_id}, {
                    "$set": {"attempts": MAX_TRIES}, "$unset": {"digest": ""}
                })
            except PyMongoError:
                log.warning("Could not expire undelivered challenge")

    def issue(self, body, client, background):
        if self.delivery() == "unavailable":
            raise unavailable()
        self.limit("send-ip", client, 20, 900)
        email, purpose = body.email, body.purpose
        self.limit("send-email", email, 6, 900)
        key = self.digest("challenge", email, purpose)
        current = now()
        challenge = secrets.token_hex(24)
        code = f"{secrets.randbelow(1_000_000):06d}"
        try:
            user = self.users.find_one({"email": email}, {"user_id": 1, "auth_version": 1})
            # Apply the same cooldown, write and response for unknown addresses.
            self.state.replace_one(
                {"_id": key, "resend": {"$lte": current}},
                {"_id": key, "challenge": challenge, "digest": self.digest(key, challenge, code),
                 "attempts": 0, "expires": current + timedelta(seconds=TTL),
                 "resend": current + timedelta(seconds=RESEND_WAIT),
                 "user_id": (user or {}).get("user_id"), "version": (user or {}).get("auth_version", 0)},
                upsert=True,
            )
        except DuplicateKeyError:
            raise HTTPException(429, "Wait one minute before requesting another code.") from None
        except PyMongoError:
            raise unavailable() from None
        if user:
            background.add_task(self.deliver_code, email, purpose, code, key, challenge)
        return {"challenge_id": challenge, "expires_in": TTL, "resend_after": RESEND_WAIT,
                "message": "If this email has a Qurate account, a code will arrive shortly."}

    def consume(self, body, purpose, client):
        self.limit("check-ip", client, 60, 900)
        key = self.digest("challenge", body.email, purpose)
        expected = self.digest(key, body.challenge_id, body.code)
        query = {"_id": key, "challenge": body.challenge_id, "expires": {"$gt": now()}}
        try:
            attempt = self.state.find_one_and_update(
                {**query, "attempts": {"$lt": MAX_TRIES}}, {"$inc": {"attempts": 1}},
                return_document=ReturnDocument.AFTER,
            )
            if not attempt or not hmac.compare_digest(attempt["digest"], expected):
                raise invalid()
            # Match the challenge again so simultaneous requests cannot replay
            # the same code or consume a newer one during a resend.
            record = self.state.find_one_and_delete({**query, "expires": {"$gt": now()}, "digest": expected})
            if not record or not record.get("user_id"):
                raise invalid()
            user = self.users.find_one({"user_id": record["user_id"], "email": body.email})
            if not user or user.get("auth_version", 0) != record["version"]:
                raise invalid()
            return user
        except PyMongoError:
            raise unavailable() from None

    def reset(self, body, client, background):
        user = self.consume(body, "reset", client)
        password = Password(body.new_password)
        password.generate_salt()
        try:
            result = self.users.update_one(
                {"_id": user["_id"], "password": user["password"]},
                {"$set": {"password": password.hashPassword()}, "$inc": {"auth_version": 1}},
            )
        except PyMongoError:
            raise unavailable() from None
        if not result.modified_count:
            raise invalid()
        background.add_task(self.send, user["email"], "notice")
        return {"status": 200, "message": "Password changed. Sign in with your new password."}


def client_address(request):
    if os.getenv("VERCEL") == "1":
        address = request.headers.get("x-vercel-forwarded-for")
        if address:
            return address.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def routes(service, start_session):
    router = APIRouter(prefix="/auth/email", tags=["Email authentication"])

    @router.get("/status")
    def status(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return {"delivery": service.delivery()}

    @router.post("/request", status_code=202)
    def request_code(body: CodeRequest, request: Request, response: Response, background: BackgroundTasks):
        response.headers["Cache-Control"] = "no-store"
        return service.issue(body, client_address(request), background)

    @router.post("/verify")
    def verify(body: Verify, request: Request, response: Response):
        user = service.consume(body, "login", client_address(request))
        return start_session(user, response)

    @router.post("/reset")
    def reset(body: Reset, request: Request, response: Response, background: BackgroundTasks):
        response.headers["Cache-Control"] = "no-store"
        return service.reset(body, client_address(request), background)

    return router
