from fastapi import FastAPI, Response, Request, UploadFile, File, HTTPException, Header
from fastapi.responses import StreamingResponse
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from dotenv import load_dotenv
import asyncio
import json
import logging
import secrets
import smtplib
import os
import hashlib
import hmac
import uuid
import requests
import re
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from psycopg import sql as pgsql
from psycopg import Error as PostgresError
from models import falseRes, userModel, trueRes, payload, promptModel, workspaceModel
from utils import generateuuid, password
from db import mongo
from utils.jwt import JWToken
from redisdb.redis_main import RedisBasic
from postgresdb.main_postgres import Postgres, _safe_db_name
from postgresdb import member_access
from agents.agent import Agent
from agents.shortcuts import greeting
from agents.bulk import check_conflicts, SampleError
from src.explorer import browse
from agents.snapshots import SnapshotStore
from src.billing import Billing, routes as billing_routes
from src.email_auth import EmailAuth, routes as email_routes
from decorators.auth import authentication_decorator

load_dotenv()

def _clean_env(val: str | None) -> str:
    if val is None:
        return ""
    return str(val).strip().strip('"').strip("'")

mongo_uri        = _clean_env(os.getenv("MONGO_URI"))
openrouter_api   = _clean_env(os.getenv("OPENROUTER_API_KEY"))
openrouter_model = _clean_env(os.getenv("OPENROUTER_MODEL"))
access_secret    = _clean_env(os.getenv("ACCESS_TOKEN_SECRET_KEY"))
access_duration  = int(_clean_env(os.getenv("ACCESS_TOKEN_DURATION", "60")))
refresh_secret   = _clean_env(os.getenv("REFRESH_TOKEN_SECRET_KEY") or os.getenv("REFRESH_TOKNE_SECRET_KEY"))
refresh_duration = int(_clean_env(os.getenv("REFRESH_TOKEN_DURATION", "30")))
postgres_pass    = _clean_env(os.getenv("POSTGRES_PASSWORD"))
# Database creation, per-role logins and advisory locks require a direct connection.
postgres_host    = _clean_env(os.getenv("PGHOST_UNPOOLED") or os.getenv("POSTGRES_HOST", "localhost"))
postgres_user    = _clean_env(os.getenv("POSTGRES_USER", "defaultUser@Qurate"))
postgres_port    = int(_clean_env(os.getenv("POSTGRES_PORT", "5432")))
postgres_role_secret = _clean_env(os.getenv("POSTGRES_APP_ROLE_SECRET") or postgres_pass)
procedure_admin_token = _clean_env(os.getenv("PROCEDURE_ADMIN_TOKEN"))
smtp_host = _clean_env(os.getenv("SMTP_HOST"))
smtp_from = _clean_env(os.getenv("SMTP_FROM"))
public_app_url = _clean_env(os.getenv("PUBLIC_APP_URL")).rstrip("/")
resend_api_key = _clean_env(os.getenv("RESEND_API_KEY"))
resend_from_email = _clean_env(os.getenv("RESEND_FROM_EMAIL"))

app = FastAPI()
server = app


@server.exception_handler(RequestValidationError)
async def safe_validation(request: Request, exc: RequestValidationError):
    if request.url.path in ("/login", "/sign-up") or request.url.path.startswith("/auth/email/"):
        # FastAPI's default response includes invalid input, including passwords.
        return JSONResponse(status_code=422, content={"detail": "Check the email, code or password and try again."})
    return await request_validation_exception_handler(request, exc)

cors_origins = [
    origin.strip().rstrip("/")
    for origin in _clean_env(os.getenv("CORS_ALLOWED_ORIGINS")).split(",")
    if origin.strip()
]
if not cors_origins and os.getenv("ENVIRONMENT", "development").lower() != "production":
    cors_origins = ["http://localhost:5173", "http://127.0.0.1:5173"]

server.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "accesstoken", "refreshtoken", "Authorization", "Accept", "X-Procedure-Admin-Token", "X-Workspace-Id", "X-Chat-Id"],
    expose_headers=["accesstoken", "refreshtoken"], 
)

mongo_db      = mongo.MongoDB(mongo_uri)
server.state.user_lookup = mongo_db.retreieveUserInfo
server.state.workspace_lookup = mongo_db.getWorkspace
access_token  = JWToken(secret=access_secret,  duration=access_duration,  typeof="access")
refresh_token = JWToken(secret=refresh_secret, duration=refresh_duration, typeof="refresh")
redis_client  = RedisBasic(database=mongo_db.database)
billing = Billing(mongo_db.database, redis_client.redisClient)
server.include_router(billing_routes(billing, access_token))
llm_agent     = Agent(
    api_key=openrouter_api, model=openrouter_model,
    schema_cache=redis_client, vector_store=mongo_db,
)
snapshot_store = SnapshotStore(postgres_role_secret, database=mongo_db.database)

def _database_role(dbname: str) -> tuple[str, str]:
    role_name = "q_" + hashlib.sha256(dbname.encode("utf-8")).hexdigest()[:32]
    role_password = hmac.new(
        postgres_role_secret.encode("utf-8"), role_name.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return role_name, role_password


def _provision_user_db(email: str) -> None:
    _provision_user_database(_safe_db_name(email))


def _provision_user_database(dbname: str) -> None:
    role_name, role_password = _database_role(dbname)
    admin_db = Postgres(
        password=postgres_pass, dbname="postgres", host=postgres_host,
        user=postgres_user, port=postgres_port,
    )
    try:
        admin_db.provisionUserDatabase(dbname, role_name, role_password)
        redis_client.markDatabaseRoleReady(dbname)
    finally:
        admin_db.close()


def _open_user_db(email: str) -> Postgres:
    return _open_user_database(_safe_db_name(email))


def _open_user_database(dbname: str) -> Postgres:
    role_name, role_password = _database_role(dbname)
    try:
        if not redis_client.isDatabaseRoleReady(dbname):
            _provision_user_database(dbname)
    except Exception:
        raise
    return Postgres(
        password=role_password, dbname=dbname, host=postgres_host,
        user=role_name, port=postgres_port,
    )


def _sync_member_access(dbname: str, user_id: str, access: dict[str, list[str]]) -> None:
    member_access.sync_member_views(
        dbname, user_id, access, postgres_role_secret,
        postgres_host, postgres_port, postgres_user, postgres_pass,
    )
    redis_client.markDatabaseRoleReady(f"{dbname}:{user_id}", ttl=86400)
    redis_client.invalidateSchemaContext(f"{dbname}:{user_id}")


def _open_request_database(request: Request, user_id: str) -> Postgres:
    dbname = request.state.database_name
    if request.state.workspace_role == "owner":
        return _open_user_database(dbname)
    access_key = f"{dbname}:{user_id}"
    if not redis_client.isDatabaseRoleReady(access_key):
        _sync_member_access(dbname, user_id, request.state.workspace_access)
    return member_access.open_member_database(
        dbname, user_id, postgres_role_secret, postgres_host, postgres_port,
    )


def _request_schema_name(request: Request, user_id: str) -> str:
    if request.state.workspace_role == "owner":
        return "public"
    return member_access.member_identity(
        request.state.database_name, user_id, postgres_role_secret,
    )[1]


def _open_admin_database(dbname: str) -> Postgres:
    return Postgres(
        password=postgres_pass, dbname=dbname, host=postgres_host,
        user=postgres_user, port=postgres_port,
    )


def _send_workspace_invite(email: str, workspace_name: str, token: str) -> bool:
    if not (smtp_host and smtp_from and public_app_url):
        return False
    message = EmailMessage()
    message["From"] = smtp_from
    message["To"] = email
    message["Subject"] = "Your Qurate workspace invitation"
    message.set_content(
        f"You have been invited to join {workspace_name} on Qurate.\n\n"
        f"Open {public_app_url}/join?token={token}\n\n"
        "This invitation expires in seven days and can only be accepted by this email address."
    )
    port = int(_clean_env(os.getenv("SMTP_PORT", "587")))
    username = _clean_env(os.getenv("SMTP_USERNAME"))
    password = _clean_env(os.getenv("SMTP_PASSWORD"))
    if port == 465:
        with smtplib.SMTP_SSL(smtp_host, port, timeout=10) as smtp:
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
    else:
        with smtplib.SMTP(smtp_host, port, timeout=10) as smtp:
            smtp.starttls()
            if username:
                smtp.login(username, password)
            smtp.send_message(message)
    return True


@server.get("/")
def homeRoute():
    return {"status": 200, "message": "Welcome to Qurate Backend"}


@server.get("/about")
def about():
    return {
        "status": 200,
        "message": (
            "this is our smart database service where you can do everything "
            "without needing to actually interact with the database directly, "
            "just tell it what and how you want to get the work done"
        )
    }


@server.post("/sign-up", response_model=falseRes.ErrRes | trueRes.SuccessRes)
def signUp(user: userModel.UserRes):
    uuid        = generateuuid.generateUUID()
    user_model  = user.model_dump()
    userPass    = password.Password(str(user_model["password"]))
    userPass.generate_salt()
    user_model["password"] = userPass.hashPassword()
    user_model  = userModel.User(user_id=uuid, **user_model)

    email_check = mongo_db.retreieveUserInfo(email=user.email)
    phone_check = mongo_db.retreieveUserInfo(phone_number=user.phone_number) if user.phone_number is not None else None

    if email_check.get("status") != 200 or (phone_check and phone_check.get("status") != 200):
        raise HTTPException(status_code=503, detail="Account storage is temporarily unavailable.")

    if (
        (email_check.get("anotherValid") is not None) or
        (phone_check and phone_check.get("anotherValid") is not None)
    ):
        return falseRes.ErrRes(
            status=409,
            message="An account with this email or phone number already exists",
            anotherValid=None
        )

    try:
        _provision_user_db(user.email)
    except Exception as e:
        logging.error("Could not provision workspace (%s)", type(e).__name__)
        raise HTTPException(status_code=503, detail="Your workspace could not be created. Please try again.")

    return mongo_db.addUserInfoToDB(user_model)


@server.post("/login", response_model=falseRes.ErrRes | trueRes.SuccessRes)
def login(user: userModel.loginReq, response: Response):
    db_user_res = mongo_db.retreieveUserInfo(email=user.email)
    if not db_user_res or db_user_res.get("status") != 200 or db_user_res.get("anotherValid") is None:
        return falseRes.ErrRes(status=401, message="user not found or database error", anotherValid=None)

    db_user      = db_user_res["anotherValid"]
    password_byte = user.password.encode()
    is_valid = len(password_byte) <= 72 and password.Password.verifyPassword(
        password_byte, db_user["password"].encode("utf-8")
    )

    if not is_valid:
        return falseRes.ErrRes(status=401, message="invalid password", anotherValid=None)

    return _start_session(db_user, response)


def _start_session(db_user, response):
    claims = payload.Payload.model_validate(db_user)
    access = access_token.createToken(claims)
    refresh = refresh_token.createToken(claims)
    if access.status != 201 or refresh.status != 201:
        raise HTTPException(503, "Could not start your session. Please try again.")
    accToken, rfToken = access.anotherValid, refresh.anotherValid
    if redis_client.addRefreshTokenToRedis(rfToken, db_user["email"]).status != 201:
        raise HTTPException(503, "Session storage is temporarily unavailable.")
    response.headers["Cache-Control"] = "no-store"
    response.headers["accesstoken"] = accToken
    response.headers["refreshtoken"] = rfToken

    return trueRes.SuccessRes(
        status=200,
        message="Signed in successfully",
        anotherValid={
            "accessToken": accToken,
            "refreshToken": rfToken,
            "user": {
                "name": db_user["name"],
                "email": db_user["email"],
                "user_id": db_user["user_id"]
            }
        }
    )


email_auth = EmailAuth(mongo_db.database, resend_api_key, resend_from_email, refresh_secret)
server.include_router(email_routes(email_auth, _start_session))


@server.post("/refresh")
def refreshTokenGeneration(response: Response, request: Request) -> falseRes.ErrRes | trueRes.SuccessRes:
    rfToken = request.headers.get("refreshtoken")
    if rfToken is not None:
        verificationStatus = refresh_token.verifyToken(rfToken)
        if verificationStatus.status == 200:
            if verificationStatus.anotherValid is None:
                raise HTTPException(status_code=401, detail="Invalid token payload")

            userEmail           = str(verificationStatus.anotherValid.get("email"))
            user_id = verificationStatus.anotherValid.get("user_id")
            account = mongo_db.retreieveUserInfo(user_id=user_id) if user_id else None
            if account and account.get("status") != 200:
                raise HTTPException(status_code=503, detail="Account verification is temporarily unavailable.")
            if not account or not account.get("anotherValid"):
                raise HTTPException(status_code=401, detail="Account no longer exists. Please sign in again.")
            if verificationStatus.anotherValid.get("auth_version", 0) != account["anotherValid"].get("auth_version", 0):
                raise HTTPException(401, "Your password changed. Sign in again.")
            refreshTokenStatus = redis_client.checkRefreshTokenStatus(refreshToken=rfToken, email=userEmail)

            if refreshTokenStatus.status != 200:
                raise HTTPException(503, "Session storage is temporarily unavailable.")
            if refreshTokenStatus.anotherValid is True:
                redis_client.invalidateRefreshToken(rfToken, userEmail)
                payload_instance = payload.Payload.model_validate(verificationStatus.anotherValid)
                newRf            = refresh_token.createToken(payload_instance).anotherValid
                if redis_client.addRefreshTokenToRedis(str(newRf), userEmail).status != 201:
                    raise HTTPException(503, "Session storage is temporarily unavailable.")
                accToken = str(access_token.createToken(payload_instance).anotherValid)
                response.headers["accesstoken"]  = accToken
                response.headers["refreshtoken"] = str(newRf)
                response.headers["Cache-Control"] = "no-store"
                return trueRes.SuccessRes(
                    status=200,
                    message="Valid refresh token used",
                    anotherValid={
                        "accessToken": accToken,
                        "refreshToken": str(newRf)
                    }
                )
            else:
                raise HTTPException(status_code=401, detail="Invalid Refresh token used")
        else:
            raise HTTPException(
                status_code=401,
                detail="Tampered or expired refresh token is provided by the client"
            )
    else:
        raise HTTPException(status_code=404, detail="Refresh Token not found in the headers")


@server.get("/workspaces")
@authentication_decorator(access_token)
async def list_workspaces(request: Request, verifiedObj: dict):
    user_id = str(verifiedObj["user_id"])
    workspaces = await run_in_threadpool(mongo_db.listWorkspaces, user_id)
    return {"status": 200, "data": workspaces}


@server.post("/workspaces")
@authentication_decorator(access_token)
async def create_workspace(body: workspaceModel.WorkspaceCreate, request: Request, verifiedObj: dict):
    user_id = str(verifiedObj["user_id"])
    workspace_id = uuid.uuid4().hex
    dbname = _safe_db_name(f"workspace_{workspace_id}")
    try:
        await run_in_threadpool(_provision_user_database, dbname)
        workspace = await run_in_threadpool(
            mongo_db.createWorkspace, workspace_id, body.name.strip(),
            dbname, user_id, str(verifiedObj["email"]),
        )
    except Exception:
        raise HTTPException(status_code=503, detail="Workspace could not be created. Please try again.")
    return {"status": 201, "data": {key: value for key, value in workspace.items() if key != "database"}}


@server.get("/workspaces/{workspace_id}/members")
@authentication_decorator(access_token)
async def workspace_members(workspace_id: str, request: Request, verifiedObj: dict):
    workspace = await run_in_threadpool(mongo_db.getWorkspace, workspace_id)
    if not workspace or not any(m["user_id"] == verifiedObj["user_id"] for m in workspace["members"]):
        raise HTTPException(status_code=403, detail="Workspace access denied.")
    return {"status": 200, "data": mongo_db.workspaceForUser(workspace, verifiedObj["user_id"])["members"]}


def _workspace_base_columns(dbname: str) -> dict[str, list[str]]:
    database = _open_admin_database(dbname)
    try:
        database.cursor.execute(
            "SELECT c.table_name, c.column_name FROM information_schema.columns c "
            "JOIN information_schema.tables t ON t.table_schema = c.table_schema "
            "AND t.table_name = c.table_name "
            "WHERE c.table_schema = 'public' AND t.table_type = 'BASE TABLE' "
            "ORDER BY c.table_name, c.ordinal_position"
        )
        result: dict[str, list[str]] = {}
        for table, column in database.cursor.fetchall():
            result.setdefault(table, []).append(column)
        return result
    finally:
        database.close()


@server.get("/workspaces/{workspace_id}/access-options")
@authentication_decorator(access_token)
async def workspace_access_options(workspace_id: str, request: Request, verifiedObj: dict):
    workspace = await run_in_threadpool(mongo_db.getWorkspace, workspace_id)
    actor = next((m for m in (workspace or {}).get("members", []) if m["user_id"] == verifiedObj["user_id"]), None)
    if not actor or actor["role"] not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only owners and admins can manage access.")
    available = await run_in_threadpool(_workspace_base_columns, workspace["database"])
    if actor["role"] == "admin":
        assigned = actor.get("access") or {}
        available = {
            table: [column for column in columns if column in assigned.get(table, [])]
            for table, columns in available.items() if table in assigned
        }
    return {"status": 200, "data": available}


@server.put("/workspaces/{workspace_id}/members/{member_id}/access")
@authentication_decorator(access_token)
async def update_workspace_member_access(
    workspace_id: str, member_id: str, body: workspaceModel.MemberAccessUpdate,
    request: Request, verifiedObj: dict,
):
    workspace = await run_in_threadpool(mongo_db.getWorkspace, workspace_id)
    actor = next((m for m in (workspace or {}).get("members", []) if m["user_id"] == verifiedObj["user_id"]), None)
    target = next((m for m in (workspace or {}).get("members", []) if m["user_id"] == member_id), None)
    if not actor or not target or not (
        actor["role"] == "owner" and target["role"] in ("admin", "member")
        or actor["role"] == "admin" and target["role"] == "member"
    ):
        raise HTTPException(status_code=403, detail="You cannot change this member's access.")
    if len(body.tables) > 50 or any(len(columns) > 100 for columns in body.tables.values()):
        raise HTTPException(status_code=400, detail="Select at most 50 tables and 100 columns per table.")
    available = await run_in_threadpool(_workspace_base_columns, workspace["database"])
    actor_scope = available if actor["role"] == "owner" else actor.get("access") or {}
    proposed: dict[str, list[str]] = {}
    for table, columns in body.tables.items():
        if table not in available or table not in actor_scope or not columns or len(columns) != len(set(columns)):
            raise HTTPException(status_code=400, detail="Select existing tables and unique columns you can access.")
        if not set(columns).issubset(set(available[table]) & set(actor_scope[table])):
            raise HTTPException(status_code=403, detail="You cannot grant columns outside your own access.")
        proposed[table] = [column for column in available[table] if column in columns]
    previous = target.get("access") or {}
    if actor["role"] == "admin":
        for table, columns in previous.items():
            retained = [column for column in columns if column not in actor_scope.get(table, [])]
            if retained:
                proposed[table] = [
                    column for column in available.get(table, [])
                    if column in set(retained) | set(proposed.get(table, []))
                ]
    try:
        await run_in_threadpool(_sync_member_access, workspace["database"], member_id, proposed)
        updated = await run_in_threadpool(mongo_db.setWorkspaceMemberAccess, workspace_id, member_id, proposed)
        if not updated:
            raise RuntimeError("Member disappeared during access update")
    except Exception:
        try:
            await run_in_threadpool(_sync_member_access, workspace["database"], member_id, previous)
        except Exception:
            pass
        raise HTTPException(status_code=503, detail="Access could not be updated. Please try again.")
    if any(set(columns) - set(proposed.get(table, [])) for table, columns in previous.items()):
        try:
            await run_in_threadpool(mongo_db.purge_workspace_chats, f"{member_id}:{workspace_id}")
        except Exception:
            pass
    visible_access = proposed if actor["role"] == "owner" else {
        table: [column for column in columns if column in actor_scope.get(table, [])]
        for table, columns in proposed.items()
        if table in actor_scope and any(column in actor_scope[table] for column in columns)
    }
    return {"status": 200, "data": {"user_id": member_id, "access": visible_access}}


@server.delete("/workspaces/{workspace_id}/members/{member_id}")
@authentication_decorator(access_token)
async def remove_workspace_member(workspace_id: str, member_id: str, request: Request, verifiedObj: dict):
    workspace = await run_in_threadpool(mongo_db.getWorkspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="Workspace not found.")
    actor = next((m for m in workspace["members"] if m["user_id"] == verifiedObj["user_id"]), None)
    target = next((m for m in workspace["members"] if m["user_id"] == member_id), None)
    if not actor or not target:
        raise HTTPException(status_code=403, detail="Workspace access denied.")
    if target["role"] == "owner" or (
        actor["role"] != "owner" and not (actor["role"] == "admin" and target["role"] == "member")
    ):
        raise HTTPException(status_code=403, detail="You cannot remove this workspace member.")
    try:
        await run_in_threadpool(_sync_member_access, workspace["database"], member_id, {})
    except Exception:
        raise HTTPException(status_code=503, detail="Member access could not be revoked. Please try again.")
    removed = await run_in_threadpool(mongo_db.removeWorkspaceMember, workspace_id, member_id)
    if not removed:
        raise HTTPException(status_code=409, detail="Member removal could not be completed.")
    try:
        await run_in_threadpool(mongo_db.purge_workspace_chats, f"{member_id}:{workspace_id}")
    except Exception:
        pass
    return {"status": 200, "message": "Member removed"}


@server.post("/workspaces/{workspace_id}/invitations")
@authentication_decorator(access_token)
async def invite_workspace_member(
    workspace_id: str, body: workspaceModel.InvitationCreate,
    request: Request, verifiedObj: dict,
):
    workspace = await run_in_threadpool(mongo_db.getWorkspace, workspace_id)
    actor = next(
        (m for m in (workspace or {}).get("members", []) if m["user_id"] == verifiedObj["user_id"]),
        None,
    )
    if not actor or actor["role"] not in ("owner", "admin"):
        raise HTTPException(status_code=403, detail="Only workspace owners and admins can invite members.")
    if actor["role"] == "admin" and body.role != "member":
        raise HTTPException(status_code=403, detail="Admins can invite members only.")
    invited_email = str(body.email).lower()
    if any(m["email"] == invited_email for m in workspace["members"]):
        raise HTTPException(status_code=409, detail="This person is already a workspace member.")
    token = secrets.token_urlsafe(36)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    await run_in_threadpool(mongo_db.createWorkspaceInvitation, {
        "token_sha256": hashlib.sha256(token.encode()).hexdigest(),
        "workspace_id": workspace_id,
        "email": invited_email,
        "role": body.role,
        "created_by": verifiedObj["user_id"],
        "expires_at": expires_at,
        "accepted_at": None,
    })
    try:
        emailed = await run_in_threadpool(_send_workspace_invite, invited_email, workspace["name"], token)
    except Exception:
        emailed = False
    return {
        "status": 201,
        "data": {"token": token, "email": invited_email, "role": body.role, "expires_at": expires_at, "emailed": emailed},
    }


@server.post("/invitations/accept")
@authentication_decorator(access_token)
async def accept_workspace_invitation(
    body: workspaceModel.InvitationAccept, request: Request, verifiedObj: dict,
):
    token_sha256 = hashlib.sha256(body.token.encode()).hexdigest()
    invitation = await run_in_threadpool(mongo_db.getWorkspaceInvitation, token_sha256)
    expiry = invitation["expires_at"] if invitation else None
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if not invitation or invitation["accepted_at"] or expiry <= datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="This invitation has expired or was already used.")
    if invitation["email"] != str(verifiedObj["email"]).lower():
        raise HTTPException(status_code=403, detail="Sign in with the invited email address.")
    workspace = await run_in_threadpool(mongo_db.getWorkspace, invitation["workspace_id"])
    if not workspace:
        raise HTTPException(status_code=410, detail="This workspace no longer exists.")
    added = await run_in_threadpool(
        mongo_db.addWorkspaceMember, invitation["workspace_id"],
        str(verifiedObj["user_id"]), invitation["email"], invitation["role"],
    )
    if not added and not any(m["user_id"] == verifiedObj["user_id"] for m in workspace["members"]):
        raise HTTPException(status_code=409, detail="This invitation could not be accepted.")
    await run_in_threadpool(mongo_db.acceptWorkspaceInvitation, token_sha256)
    return {"status": 200, "data": {"workspace_id": invitation["workspace_id"]}}


@billing.metered
async def _prompt2query_handler(body: promptModel.PromptRequest, request: Request, verifiedObj: dict, progress=None) -> dict | falseRes.ErrRes:
    """Serve direct requests first. Read model context only when planning is needed."""
    user_id = str(verifiedObj.get("user_id"))
    dbname = request.state.database_name
    conversation_id = request.state.conversation_id
    reply = greeting(body.prompt)
    if reply:
        agent_res = trueRes.SuccessRes(status=200, message="Greeting", anotherValid={"type": "text", "response": reply})
    else:
        if progress:
            progress({"stage": "connect", "detail": "Opening your workspace database"})
        try:
            user_db = _open_request_database(request, user_id)
        except Exception:
            return {"status": 503, "message": "Could not connect to the workspace database",
                    "data": {"type": "text", "response": "Database connection failed. Please try again."}}

        try:
            agent_res = llm_agent.execute_agent_query(
                user_prompt=body.prompt,
                postgres_client=user_db,
                user_dbname=dbname,
                chat_history=lambda: mongo_db.chat_context(conversation_id),
                progress=progress,
                user_id=conversation_id,
                schema_name=_request_schema_name(request, user_id),
                selected_table=body.table,
            )
        finally:
            user_db.close()

    typed_response = agent_res.anotherValid if agent_res.anotherValid else {"type": "text", "response": agent_res.message}
    validated_sql = typed_response.pop("_validated_sql", None) if isinstance(typed_response, dict) else None
    if (agent_res.status == 200 and validated_sql and typed_response.get("type") in ("table", "graph")
            and re.search(r"\b(?:create|build|make|save)\b.{0,60}\bdashboard\b", body.prompt, re.IGNORECASE)):
        try:
            dashboard = mongo_db.saveDashboard(user_id, dbname, body.prompt.strip()[:100], validated_sql, typed_response["type"])
            typed_response["dashboard"] = dashboard
            typed_response["starter"] = f"{typed_response.get('starter', '').rstrip()} Saved to Dashboards.".strip()
        except Exception:
            logging.exception("Could not save prompted dashboard")
    if isinstance(typed_response, dict) and typed_response.get("type") == "confirmation":
        pending_sql = typed_response.pop("_pending_sql", None)
        operation_data = typed_response.get("response", {})
        token = secrets.token_urlsafe(32)
        pending = {
            "conversation_id": conversation_id,
            "unique_columns": typed_response.pop("_unique_columns", []),
            "user_id": user_id,
            "database": dbname,
            "sql": pending_sql,
            "action": operation_data.get("action"),
            "table": operation_data.get("table"),
            "column": operation_data.get("column"),
            "requires_code": operation_data.get("action") in ("drop_table", "drop_view", "truncate_table", "delete_all_rows"),
        }
        try:
            if not pending_sql or not redis_client.storePendingOperation(token, pending):
                raise RuntimeError("Could not save confirmation request")
        except Exception:
            return {"status": 503, "message": "Could not prepare the confirmation request", "data": {"type": "text", "response": "Please try your request again."}}
        operation_data["token"] = token
        operation_data["details"] = pending_sql
        operation_data["requires_code"] = pending["requires_code"]

    content = typed_response.get("response") if typed_response.get("type") == "text" else typed_response.get("starter")
    try:
        mongo_db.save_turns(conversation_id, [
            {"role": "user", "content": body.prompt, "table": body.table,
             "response": {"type": "text", "response": body.prompt}},
            {"role": "assistant", "content": content or "", "response": typed_response},
        ])
    except Exception:
        logging.warning("Unable to persist chat turn")
        return {"status": agent_res.status, "message": agent_res.message, "data": typed_response, "saved": False}

    return {"status": agent_res.status, "message": agent_res.message, "data": typed_response}


@server.post(
    "/prompt2query",
    response_model=None,
    summary="Natural language → SQL → typed response"
)
@authentication_decorator(access_token)
async def prompt2query(body: promptModel.PromptRequest, request: Request, verifiedObj: dict):
    """
    Authenticated route. Requires 'accesstoken' header.
    Returns one of: {"type":"text",...} | {"type":"table",...} | {"type":"graph",...}
    """
    return await _prompt2query_handler(body=body, request=request, verifiedObj=verifiedObj)


@server.post("/prompt2query/stream")
@authentication_decorator(access_token)
async def prompt2query_stream(body: promptModel.PromptRequest, request: Request, verifiedObj: dict):
    loop = asyncio.get_running_loop()
    events: asyncio.Queue[dict | None] = asyncio.Queue()

    def report(message: dict):
        loop.call_soon_threadsafe(events.put_nowait, message)

    async def run_query():
        return await asyncio.to_thread(
            lambda: asyncio.run(_prompt2query_handler(body=body, request=request, verifiedObj=verifiedObj, progress=report))
        )

    task = asyncio.create_task(run_query())
    task.add_done_callback(lambda _: events.put_nowait(None))

    async def stream():
        while True:
            try:
                message = await asyncio.wait_for(events.get(), timeout=7)
            except asyncio.TimeoutError:
                # SSE comment keeps idle connections open without inventing progress.
                yield ": keep-alive\n\n"
                continue
            if message is None:
                break
            yield f"event: progress\ndata: {json.dumps(message)}\n\n"
        try:
            result = task.result()
            yield f"event: result\ndata: {json.dumps(jsonable_encoder(result))}\n\n"
        except HTTPException as exc:
            yield f"event: error\ndata: {json.dumps(exc.detail)}\n\n"
        except Exception:
            yield 'event: error\ndata: "The request could not be completed."\n\n'

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@server.post("/summarize-result")
@authentication_decorator(access_token)
@billing.metered
async def summarize_result(body: promptModel.DataSummaryRequest, request: Request, verifiedObj: dict):
    data = body.data
    if body.type == "table":
        columns, rows = data.get("columns"), data.get("rows")
        if not isinstance(columns, list) or len(columns) > 30 or not isinstance(rows, list) or len(rows) > 100:
            return falseRes.ErrRes(status=400, message="Table summary is limited to 100 rows and 30 columns", anotherValid=None)
        if any(not isinstance(row, list) or len(row) != len(columns) for row in rows):
            return falseRes.ErrRes(status=400, message="Invalid table result", anotherValid=None)
    else:
        x_values, y_values = data.get("x"), data.get("y")
        if not isinstance(x_values, list) or not isinstance(y_values, list) or len(x_values) != len(y_values) or len(x_values) > 500:
            return falseRes.ErrRes(status=400, message="Invalid graph result", anotherValid=None)
    try:
        summary = llm_agent.summarize_data(body.starter, body.type, data)
        return trueRes.SuccessRes(status=200, message="Result summarized", anotherValid={"summary": summary})
    except ValueError as exc:
        return falseRes.ErrRes(status=400, message=str(exc), anotherValid=None)
    except Exception:
        return falseRes.ErrRes(status=502, message="Could not summarize this result", anotherValid=None)


def _allowed_tables_from_schema(schema_context: str) -> dict[str, set[str]]:
    allowed: dict[str, set[str]] = {}
    current_table = ""
    for line in schema_context.splitlines():
        if line.startswith("Table: "):
            current_table = line.removeprefix("Table: ").strip().casefold()
            allowed[current_table] = set()
        elif current_table and line.startswith("  "):
            allowed[current_table].add(line.strip().split()[0].casefold())
    return allowed


def _is_procedure_admin(token: str) -> bool:
    return bool(procedure_admin_token) and secrets.compare_digest(token, procedure_admin_token)


@server.post("/procedure-proposals")
@authentication_decorator(access_token)
@billing.metered
async def draftProcedure(body: promptModel.ProcedureDraftRequest, request: Request, verifiedObj: dict):
    """Draft a reusable read-only query; it is never executed before admin approval."""
    user_id = str(verifiedObj.get("user_id"))
    if request.state.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Saved routines are managed by workspace owners.")
    dbname = request.state.database_name
    try:
        user_db = _open_user_database(dbname)
    except Exception:
        return {"status": 503, "message": "Could not open your database"}
    try:
        schema = llm_agent._get_schema_context(user_db, dbname, body.request)
        routine_prompt = f"Draft a reusable read-only query named '{body.name}' ({body.description}). Request: {body.request}"
        plan = llm_agent._generate_plan(
            routine_prompt,
            schema,
            "No conversation history. Return a single SELECT query only.",
            read_only=True,
        )
        sql, operation, _, _ = llm_agent._validate_sql(
            plan["sql"], _allowed_tables_from_schema(schema)
        )
        if operation != "read":
            plan = llm_agent._generate_plan(
                routine_prompt, schema,
                "No conversation history. Return a single SELECT query only.",
                correction="A saved routine must be a read-only SELECT", read_only=True,
            )
            sql, operation, _, _ = llm_agent._validate_sql(
                plan["sql"], _allowed_tables_from_schema(schema)
            )
            if operation != "read":
                return {"status": 400, "message": "Only read-only SELECT routines can be proposed"}
        proposal_id = secrets.token_urlsafe(18)
        mongo_db.addProcedureProposal({
            "proposal_id": proposal_id,
            "user_id": user_id,
            "database": dbname,
            "name": body.name,
            "description": body.description,
            "request": body.request,
            "sql": sql,
            "status": "pending",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        return {
            "status": 201,
            "message": "Read-only routine draft saved for administrator review",
            "data": {"proposal_id": proposal_id, "name": body.name, "sql": sql, "status": "pending"},
        }
    except ValueError as exc:
        return {"status": 400, "message": str(exc)}
    except Exception:
        logging.exception("Saved routine draft failed")
        return {"status": 502, "message": "Could not prepare a safe routine draft"}
    finally:
        user_db.close()


@server.get("/admin/procedure-proposals")
async def listProcedureProposals(x_procedure_admin_token: str = Header(default="")):
    if not _is_procedure_admin(x_procedure_admin_token):
        raise HTTPException(status_code=401, detail="Administrator token is invalid")
    return {"status": 200, "data": mongo_db.listProcedureProposals()}


@server.post("/admin/procedure-proposals/{proposal_id}/approve")
async def approveProcedureProposal(proposal_id: str, x_procedure_admin_token: str = Header(default="")):
    if not _is_procedure_admin(x_procedure_admin_token):
        raise HTTPException(status_code=401, detail="Administrator token is invalid")
    proposal = mongo_db.getProcedureProposal(proposal_id)
    if not proposal or proposal.get("status") != "pending":
        raise HTTPException(status_code=404, detail="Pending routine proposal was not found")
    try:
        user_db = _open_user_database(proposal["database"])
    except Exception:
        raise HTTPException(status_code=503, detail="Could not open the proposal database")
    try:
        schema = llm_agent._get_schema_context(user_db, proposal["database"])
        sql, operation, _, _ = llm_agent._validate_sql(
            proposal["sql"], _allowed_tables_from_schema(schema)
        )
        if operation != "read" or sql != proposal["sql"]:
            raise HTTPException(status_code=409, detail="The proposal changed or is no longer safe")
    finally:
        user_db.close()
    try:
        approved = mongo_db.approveProcedureProposal(proposal_id, "administrator")
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    if not approved:
        raise HTTPException(status_code=409, detail="The proposal was already reviewed")
    return {"status": 200, "message": "Read-only routine approved", "data": {"proposal_id": proposal_id}}


@server.post("/admin/procedure-proposals/{proposal_id}/reject")
async def rejectProcedureProposal(proposal_id: str, x_procedure_admin_token: str = Header(default="")):
    if not _is_procedure_admin(x_procedure_admin_token):
        raise HTTPException(status_code=401, detail="Administrator token is invalid")
    if not mongo_db.rejectProcedureProposal(proposal_id, "administrator"):
        raise HTTPException(status_code=404, detail="Pending routine proposal was not found")
    return {"status": 200, "message": "Routine proposal rejected"}


@server.post("/admin/procedures/{proposal_id}/revoke")
async def revokeApprovedProcedure(proposal_id: str, x_procedure_admin_token: str = Header(default="")):
    if not _is_procedure_admin(x_procedure_admin_token):
        raise HTTPException(status_code=401, detail="Administrator token is invalid")
    if not mongo_db.revokeApprovedProcedure(proposal_id, "administrator"):
        raise HTTPException(status_code=404, detail="Approved routine was not found")
    return {"status": 200, "message": "Approved routine revoked"}


@server.get("/procedures")
@authentication_decorator(access_token)
async def listApprovedProcedures(request: Request, verifiedObj: dict):
    if request.state.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Saved routines are managed by workspace owners.")
    return {"status": 200, "data": mongo_db.listApprovedProcedures(
        str(verifiedObj.get("user_id")),
        request.state.database_name,
    )}


@server.post("/procedures/{proposal_id}/run")
@authentication_decorator(access_token)
async def runApprovedProcedure(proposal_id: str, request: Request, verifiedObj: dict):
    if request.state.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Saved routines are managed by workspace owners.")
    user_id = str(verifiedObj.get("user_id"))
    dbname = request.state.database_name
    procedure = mongo_db.getApprovedProcedure(proposal_id, user_id, dbname)
    if not procedure:
        raise HTTPException(status_code=404, detail="Approved routine was not found")
    try:
        user_db = _open_user_database(dbname)
    except Exception:
        return {"status": 503, "message": "Could not open your database"}
    try:
        schema = llm_agent._get_schema_context(user_db, dbname)
        sql, operation, _, _ = llm_agent._validate_sql(
            procedure["sql"], _allowed_tables_from_schema(schema)
        )
        if operation != "read":
            return {"status": 403, "message": "Saved routine is no longer read-only"}
        rows, columns = llm_agent._execute_and_get_columns(user_db, sql)
        if isinstance(rows, falseRes.ErrRes):
            return {"status": 400, "message": "Saved routine could not be executed"}
        result = {
            "type": "table",
            "response": {"columns": columns, "rows": jsonable_encoder(rows)},
            "starter": procedure["description"],
        }
        return {"status": 200, "message": "Saved routine executed", "data": result}
    finally:
        user_db.close()


@server.get("/dashboards")
@authentication_decorator(access_token)
async def list_dashboards(request: Request, verifiedObj: dict):
    items = await run_in_threadpool(mongo_db.listDashboards, str(verifiedObj["user_id"]), request.state.database_name)
    return {"status": 200, "data": items}


@server.get("/dashboards/{dashboard_id}")
@authentication_decorator(access_token)
async def get_dashboard(dashboard_id: str, request: Request, verifiedObj: dict):
    user_id = str(verifiedObj["user_id"])
    dashboard = mongo_db.getDashboard(user_id, request.state.database_name, dashboard_id)
    if not dashboard:
        return {"status": 404, "message": "Dashboard not found"}
    user_db = None
    try:
        user_db = _open_request_database(request, user_id)
        schema = llm_agent._get_schema_context(user_db, request.state.database_name)
        allowed: dict[str, set[str]] = {}
        current = ""
        for line in schema.splitlines():
            if line.startswith("Table: "):
                current = line.removeprefix("Table: ").strip().casefold()
                allowed[current] = set()
            elif current and line.startswith("  "):
                allowed[current].add(line.strip().split()[0].casefold())
        sql, operation, _, _ = llm_agent._validate_sql(dashboard["sql"], allowed, _request_schema_name(request, user_id))
        if operation != "read":
            return {"status": 403, "message": "Saved dashboard query is no longer read-only"}
        rows, columns = llm_agent._execute_and_get_columns(user_db, sql)
        if isinstance(rows, falseRes.ErrRes):
            return {"status": 400, "message": "Dashboard query could not run against the current schema"}
        rows = jsonable_encoder(rows)
        result_type = dashboard["presentation"]
        if result_type == "graph" and len(columns) >= 2:
            try:
                data = {"x": [row[0] for row in rows], "y": [float(row[1]) for row in rows],
                        "x_label": columns[0], "y_label": columns[1]}
            except (TypeError, ValueError):
                result_type = "table"
                data = {"columns": columns, "rows": rows}
        else:
            result_type = "table"
            data = {"columns": columns, "rows": rows}
        return {"status": 200, "data": {"dashboard_id": dashboard_id, "title": dashboard["title"],
                "type": result_type, "response": data}}
    except ValueError as exc:
        return {"status": 403, "message": f"Dashboard access changed: {str(exc)[:150]}"}
    except Exception:
        logging.exception("Saved dashboard refresh failed")
        return {"status": 503, "message": "Could not refresh this dashboard right now"}
    finally:
        if user_db:
            user_db.close()


@server.post("/operation-code")
@authentication_decorator(access_token)
async def request_operation_code(body: promptModel.OperationCodeRequest, request: Request, verifiedObj: dict):
    """Email a short-lived approval code to the workspace owner."""
    user_id = str(verifiedObj.get("user_id"))
    try:
        pending = redis_client.getPendingOperation(body.token)
    except Exception:
        return {"status": 503, "message": "Confirmation service is unavailable"}
    if (not pending or pending.get("user_id") != user_id or pending.get("database") != request.state.database_name
            or pending.get("conversation_id", request.state.conversation_id) != request.state.conversation_id):
        return {"status": 404, "message": "This change is no longer available"}
    if not pending.get("requires_code"):
        return {"status": 400, "message": "This change does not need an email code"}
    if not resend_api_key or not resend_from_email:
        return {"status": 503, "message": "Email approval is not configured. An administrator must set RESEND_API_KEY and RESEND_FROM_EMAIL."}
    recipient = str(verifiedObj.get("email", ""))
    if request.state.workspace_id:
        workspace = mongo_db.getWorkspace(request.state.workspace_id)
        owner = next((member for member in (workspace or {}).get("members", []) if member.get("role") == "owner"), None)
        if not owner:
            return {"status": 503, "message": "Workspace owner email is unavailable"}
        recipient = owner["email"]
    if not recipient:
        return {"status": 503, "message": "Account email is unavailable"}
    cooldown = f"operation-code-cooldown:{body.token}"
    if not redis_client.redisClient.set(cooldown, "1", ex=60, nx=True):
        return {"status": 429, "message": "A code was sent recently. Please wait one minute."}
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = hmac.new(access_secret.encode(), f"{body.token}:{code}".encode(), hashlib.sha256).hexdigest()
    try:
        response = await run_in_threadpool(requests.post,
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {resend_api_key}", "Content-Type": "application/json"},
            json={"from": resend_from_email, "to": [recipient], "subject": "Qurate destructive change approval",
                  "text": f"Your Qurate approval code is {code}. It expires in five minutes. Only share it with the person making the reviewed change."},
            timeout=10,
        )
        response.raise_for_status()
        redis_client.storeOperationCode(body.token, digest)
    except Exception:
        redis_client.redisClient.delete(cooldown)
        return {"status": 503, "message": "Could not send the approval code. Check the Resend sender and try again."}
    local, _, domain = recipient.partition("@")
    masked = f"{local[:2]}***@{domain}" if domain else "the workspace owner"
    return {"status": 200, "message": f"A six-digit approval code was sent to {masked}."}


@server.post("/confirm-operation")
@authentication_decorator(access_token)
async def confirm_operation(body: promptModel.ConfirmOperationRequest, request: Request, verifiedObj: dict):
    user_id = str(verifiedObj.get("user_id"))
    dbname = request.state.database_name
    try:
        pending = redis_client.getPendingOperation(body.token)
    except Exception:
        return {"status": 503, "message": "Confirmation service is unavailable"}
    if not pending:
        return {"status": 410, "message": "This confirmation has expired or was already used"}
    if (pending.get("user_id") != user_id or pending.get("database") != dbname
            or pending.get("conversation_id", request.state.conversation_id) != request.state.conversation_id):
        return {"status": 403, "message": "This confirmation does not belong to this account"}
    if pending.get("requires_code"):
        if not body.code:
            return {"status": 428, "message": "Enter the approval code sent to the workspace owner"}
        digest = hmac.new(access_secret.encode(), f"{body.token}:{body.code}".encode(), hashlib.sha256).hexdigest()
        if not redis_client.verifyOperationCode(body.token, digest):
            return {"status": 403, "message": "The approval code is incorrect or expired"}
    try:
        pending = redis_client.consumePendingOperation(body.token)
    except Exception:
        return {"status": 503, "message": "Confirmation service is unavailable"}
    if not pending:
        return {"status": 410, "message": "This confirmation has expired or was already used"}

    user_db = None
    admin_db = None
    lock_acquired = False
    snapshot_created = False
    committed = False
    version_id = str(uuid.uuid4())
    try:
        user_db = _open_request_database(request, user_id)
        user_db.cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", (dbname,))
        lock_acquired = True
        redis_client.invalidateSchemaContext(getattr(user_db, "schema_cache_key", dbname))
        schema_context = llm_agent._get_schema_context(user_db, dbname)
        allowed_tables: dict[str, set[str]] = {}
        current_table = ""
        for line in schema_context.splitlines():
            if line.startswith("Table: "):
                current_table = line.removeprefix("Table: ").strip().casefold()
                allowed_tables[current_table] = set()
            elif current_table and line.startswith("  "):
                allowed_tables[current_table].add(line.strip().split()[0].casefold())
        sql, action, table, column = llm_agent._validate_sql(
            pending["sql"], allowed_tables, _request_schema_name(request, user_id),
        )
        scoped = request.state.workspace_role != "owner"
        if scoped and action not in ("insert_rows", "update_rows", "delete_rows", "delete_all_rows"):
            return {"status": 403, "message": "Members can change rows only through assigned views"}
        # sqlglot expands SERIAL/BIGSERIAL into identity syntax when the reviewed
        # SQL is serialized. Revalidating that same SQL changes the column-type
        # description, but not the statement or its target.
        if (action, table) != (pending.get("action"), pending.get("table")) or (
            action != "create_table" and column != pending.get("column")
        ):
            return {"status": 403, "message": "The operation changed and must be reviewed again"}

        if action == "insert_rows" and pending.get("unique_columns"):
            # Run through the member's view, with the same lock as the snapshot and write.
            try:
                check_conflicts(user_db.cursor, _request_schema_name(request, user_id),
                                table, sql, pending["unique_columns"])
            except SampleError as exc:
                return {"status": 409, "message": f"{exc} Nothing was changed."}

        role_name, _ = _database_role(dbname)
        admin_db = _open_admin_database(dbname)
        admin_db.ensureDatabaseVersionLedger(role_name)
        admin_db.cursor.execute(
            "SELECT version_id::text FROM qurate_internal.database_versions "
            "ORDER BY created_at DESC, version_id DESC LIMIT 1"
        )
        parent_row = admin_db.cursor.fetchone()
        parent_version_id = parent_row[0] if parent_row else None
        try:
            snapshot = snapshot_store.create(dbname, version_id)
            snapshot_created = True
        except Exception:
            return {"status": 503, "message": "Could not preserve the previous database version; no changes were made"}

        execution_db = user_db
        if scoped or action in ("create_table", "create_view"):
            execution_db = admin_db
        with execution_db.connection.transaction():
            execution_db.cursor.execute("SET LOCAL statement_timeout = '15s'")
            execution_db.setAuditActor(user_id)
            if scoped:
                member_role, schema_name, _ = member_access.member_identity(dbname, user_id, postgres_role_secret)
                execution_db.cursor.execute(pgsql.SQL("SET LOCAL ROLE {}").format(pgsql.Identifier(member_role)))
                execution_db.cursor.execute(pgsql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(
                    pgsql.Identifier(schema_name),
                ))
            execution_db.cursor.execute(sql)
            affected = execution_db.cursor.rowcount
            if scoped:
                execution_db.cursor.execute("RESET ROLE")
                execution_db.cursor.execute("RESET search_path")
            if action == "create_table":
                execution_db.transferPublicTableOwner(table, _database_role(dbname)[0])
                execution_db.ensureAuditTriggers()
            elif action == "create_view":
                execution_db.transferPublicRelationOwner(table, "v", _database_role(dbname)[0])
            statement_hash = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            execution_db.recordOperationAudit(
                user_id, action, table if not column else f"{table}.{column}", statement_hash
            )
            execution_db.recordDatabaseVersion(
                version_id, parent_version_id, user_id, action, table,
                statement_hash, snapshot,
            )
        committed = True
        message = (
            f"Deleted {affected} rows from '{table}'." if action in ("delete_rows", "delete_all_rows") else
            f"Removed all rows from '{table}'." if action == "truncate_table" else
            f"Added {affected} rows to '{table}'." if action == "insert_rows" else
            f"Updated {affected} rows in '{table}'." if action == "update_rows" else
            f"Created table '{table}'." if action == "create_table" else
            f"Created view '{table}'." if action == "create_view" else
            f"Added column '{column}' to table '{table}'." if action == "add_column" else
            f"Dropped column '{column}' from table '{table}'." if action == "drop_column" else
            f"Dropped view '{table}'." if action == "drop_view" else
            f"Dropped table '{table}'."
        )
        if action in ("create_table", "create_view", "add_column", "drop_column", "drop_table", "drop_view"):
            redis_client.invalidateSchemaContext(dbname)
        mongo_db.record_confirmation(request.state.conversation_id, body.token, message)
        return {"status": 200, "message": "Operation confirmed", "data": {"type": "text", "response": message}}
    except ValueError as exc:
        return {"status": 403, "message": f"The operation failed deterministic validation: {str(exc)[:180]}"}
    except PostgresError as exc:
        logging.exception("Confirmed SQL failed in assigned database")
        reason = (exc.diag.message_primary or "The database rejected the statement")[:180]
        return {"status": 400, "message": f"The database rejected this change: {reason}. No change was applied."}
    except Exception:
        logging.exception("Confirmed SQL failed")
        return {"status": 400, "message": "The operation could not be completed. No change was applied; please review the SQL and try again."}
    finally:
        if snapshot_created and not committed:
            try:
                snapshot_store.delete(dbname, version_id)
            except Exception:
                pass
        if user_db and lock_acquired:
            try:
                user_db.cursor.execute("SELECT pg_advisory_unlock(hashtext(%s))", (dbname,))
            except Exception:
                pass
        if admin_db:
            admin_db.close()
        if user_db:
            user_db.close()


@server.get("/database-audit")
@authentication_decorator(access_token)
async def getDatabaseAudit(request: Request, verifiedObj: dict):
    """Return the authenticated user's recent database change audit entries."""
    if request.state.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Database audit records are available to workspace owners.")
    dbname = request.state.database_name
    admin_db = None
    try:
        admin_db = _open_admin_database(dbname)
        admin_db.ensureDatabaseVersionLedger(_database_role(dbname)[0])
        user_db = _open_user_database(dbname)
    except Exception:
        if admin_db:
            admin_db.close()
        return {"status": 503, "message": "Could not open your database audit log"}
    try:
        with user_db.connection.transaction():
            user_db.cursor.execute("SET TRANSACTION READ ONLY")
            user_db.cursor.execute("SET LOCAL statement_timeout = '5s'")
            user_db.cursor.execute(
                "SELECT id, created_at, actor_user_id, table_name, operation, old_row, new_row "
                "FROM qurate_internal.row_audit ORDER BY id DESC LIMIT 100"
            )
            row_columns = [column.name for column in user_db.cursor.description]
            row_changes = [dict(zip(row_columns, row)) for row in user_db.cursor.fetchall()]
            user_db.cursor.execute(
                "SELECT id, created_at, actor_user_id, operation, target_name, statement_sha256 "
                "FROM qurate_internal.operation_audit ORDER BY id DESC LIMIT 100"
            )
            operation_columns = [column.name for column in user_db.cursor.description]
            operations = [dict(zip(operation_columns, row)) for row in user_db.cursor.fetchall()]
            user_db.cursor.execute(
                "SELECT version_id::text, parent_version_id::text, created_at, actor_user_id, "
                "operation, target_name, statement_sha256, snapshot_sha256, snapshot_bytes "
                "FROM qurate_internal.database_versions ORDER BY created_at DESC LIMIT 100"
            )
            version_columns = [column.name for column in user_db.cursor.description]
            versions = [dict(zip(version_columns, row)) for row in user_db.cursor.fetchall()]
        return {"status": 200, "data": {
            "row_changes": row_changes, "operations": operations, "versions": versions,
        }}
    except Exception:
        return {"status": 500, "message": "Could not read the database audit log"}
    finally:
        user_db.close()
        if admin_db:
            admin_db.close()


def _browse(request: Request, uid: str, table=None, **options):
    db = _open_request_database(request, uid)
    try:
        return {"status": 200, "data": browse(db, _request_schema_name(request, uid), table, **options)}
    except PostgresError:
        raise HTTPException(503, "Could not read this table. Refresh or narrow the search.")
    finally:
        db.close()


@server.get("/tables")
@authentication_decorator(access_token)
async def tables(request: Request, verifiedObj: dict):
    return await run_in_threadpool(_browse, request, str(verifiedObj["user_id"]))


@server.post("/tables/preview")
@authentication_decorator(access_token)
async def preview(body: promptModel.TablePreview, request: Request, verifiedObj: dict):
    return await run_in_threadpool(_browse, request, str(verifiedObj["user_id"]), **body.model_dump())


@server.get("/chats")
@authentication_decorator(access_token)
async def chats(request: Request, verifiedObj: dict):
    data = await run_in_threadpool(mongo_db.list_chats, request.state.chat_scope)
    return {"status": 200, "data": data}


@server.put("/chat-history")
@authentication_decorator(access_token)
async def rename_chat(body: promptModel.ChatTitle, request: Request, verifiedObj: dict):
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "Enter a chat name.")
    result = await run_in_threadpool(mongo_db.chat_collection.update_one,
                                     {"user_id": request.state.conversation_id}, {"$set": {"title": title}})
    if not result.matched_count:
        raise HTTPException(404, "Chat not found.")
    return {"status": 200}


@server.get("/chat-history")
@authentication_decorator(access_token)
async def getChatHistory(request: Request, verifiedObj: dict, limit: int = 50):
    if not 1 <= limit <= 200:
        raise HTTPException(400, "History limit must be between 1 and 200.")
    return await run_in_threadpool(mongo_db.getChatHistory, request.state.conversation_id, limit)


@server.delete("/chat-history")
@authentication_decorator(access_token)
async def clearChatHistory(request: Request, verifiedObj: dict):
    return await run_in_threadpool(mongo_db.clearChatHistory, request.state.conversation_id)


@server.post("/upload-excel")
@authentication_decorator(access_token)
async def upload_excel(request: Request, verifiedObj: dict, file: UploadFile = File(...)):
    """
    Authenticated route. Accepts an Excel/CSV file, parses it with pandas,
    and creates a new table in the user's sandboxed Postgres database.
    """
    import pandas as pd
    import io
    import re as _re

    if request.state.workspace_role != "owner":
        raise HTTPException(status_code=403, detail="Only workspace owners can import new tables.")

    dbname = request.state.database_name

    filename = file.filename or "upload.xlsx"
    if not filename.endswith((".xlsx", ".xls", ".csv")):
        return falseRes.ErrRes(
            status=400,
            message="Only .xlsx, .xls, and .csv files are supported",
            anotherValid=None
        )

    contents = await file.read()

    try:
        if filename.endswith(".csv"):
            df = pd.read_csv(io.BytesIO(contents))
        else:
            df = pd.read_excel(io.BytesIO(contents))
    except Exception as e:
        return falseRes.ErrRes(
            status=400,
            message=f"Could not parse file: {str(e)}",
            anotherValid=None
        )

    if df.empty:
        return falseRes.ErrRes(
            status=400,
            message="The uploaded file contains no data",
            anotherValid=None
        )

    raw_table = _re.sub(r"[^a-z0-9]", "_", filename.rsplit(".", 1)[0].lower())
    table_name = f"t_{raw_table}"[:63]

    def pg_type(dtype) -> str:
        s = str(dtype)
        if "int" in s:
            return "BIGINT"
        if "float" in s:
            return "DOUBLE PRECISION"
        if "bool" in s:
            return "BOOLEAN"
        if "datetime" in s:
            return "TIMESTAMP"
        return "TEXT"

    columns = []
    for col in df.columns:
        safe_col = _re.sub(r"[^a-z0-9_]", "_", str(col).lower().strip())
        if not safe_col or safe_col[0].isdigit():
            safe_col = "c_" + safe_col
        columns.append(safe_col)
    df.columns = columns  # type: ignore[assignment]

    col_defs = ", ".join(f'"{c}" {pg_type(df[c].dtype)}' for c in columns)
    create_sql = f'CREATE TABLE IF NOT EXISTS "{table_name}" ({col_defs});'

    try:
        user_db = _open_user_database(dbname)
    except Exception as e:
        return falseRes.ErrRes(
            status=500,
            message=f"Could not connect to sandbox database: {str(e)}",
            anotherValid=None
        )

    admin_db = None
    lock_acquired = False
    snapshot_created = False
    committed = False
    version_id = str(uuid.uuid4())
    snapshot = None
    try:
        user_id = str(verifiedObj.get("user_id"))
        role_name, _ = _database_role(dbname)
        user_db.cursor.execute("SELECT pg_advisory_lock(hashtext(%s))", (dbname,))
        lock_acquired = True
        admin_db = _open_admin_database(dbname)
        admin_db.ensureDatabaseVersionLedger(role_name)
        user_db.cursor.execute(
            "SELECT version_id::text FROM qurate_internal.database_versions "
            "ORDER BY created_at DESC, version_id DESC LIMIT 1"
        )
        parent_row = user_db.cursor.fetchone()
        parent_version_id = parent_row[0] if parent_row else None

        placeholders = ", ".join(["%s"] * len(columns))
        insert_sql = f'INSERT INTO "{table_name}" ({", ".join(columns)}) VALUES ({placeholders})'
        statement_hash = hashlib.sha256((create_sql + insert_sql).encode("utf-8")).hexdigest()
        try:
            snapshot = snapshot_store.create(dbname, version_id)
            snapshot_created = True
        except Exception:
            return falseRes.ErrRes(
                status=503,
                message="Could not preserve the previous database version; no changes were made",
                anotherValid=None,
            )

        with admin_db.connection.transaction():
            admin_db.cursor.execute("SET LOCAL statement_timeout = '60s'")
            admin_db.setAuditActor(user_id)
            admin_db.cursor.execute(create_sql)  # type: ignore[arg-type]
            admin_db.transferPublicTableOwner(table_name, role_name)
            admin_db.ensureAuditTriggers()
            if len(df) > 0:
                values = [
                    tuple(None if pd.isna(value) else value for value in row)
                    for row in df.itertuples(index=False, name=None)
                ]
                admin_db.cursor.executemany(insert_sql, values)
            admin_db.recordOperationAudit(user_id, "import_table", table_name, statement_hash)
            admin_db.recordDatabaseVersion(
                version_id, parent_version_id, user_id, "import_table", table_name,
                statement_hash, snapshot,
            )
        committed = True
        redis_client.invalidateSchemaContext(dbname)
    except Exception as e:
        return falseRes.ErrRes(
            status=520,
            message=f"Error creating table: {str(e)[:180]}",
            anotherValid=None
        )
    finally:
        if snapshot_created and not committed:
            try:
                snapshot_store.delete(dbname, version_id)
            except Exception:
                pass
        if lock_acquired:
            try:
                user_db.cursor.execute(
                    "SELECT pg_advisory_unlock(hashtext(%s))", (dbname,)
                )
            except Exception:
                pass
        if admin_db:
            admin_db.close()
        user_db.close()

    return trueRes.SuccessRes(
        status=201,
        message=f"Table '{table_name}' created with {len(df)} rows and {len(columns)} columns",
        anotherValid={"table_name": table_name, "rows": len(df), "columns": columns}
    )
