"""Account-level subscriptions. Only authenticated API lookups can confer access."""
import functools
import json
import logging
import secrets
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict
from pymongo.errors import DuplicateKeyError, PyMongoError
from redis.exceptions import LockNotOwnedError, RedisError
from standardwebhooks.webhooks import Webhook, WebhookVerificationError

from decorators.auth import authentication_decorator
from src.dodo import COUNTRIES, Config, Dodo, country_code, identifier, indicative_quote, unavailable

log = logging.getLogger(__name__)
LIMITS = {"free": 30, "pro": 500}
TERMINAL = {"cancelled", "expired", "failed"}
MAX_EVENT = 256 * 1024


def now():
    return datetime.now(timezone.utc)


def epoch(value):
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if not dt.tzinfo:
            raise ValueError
        return int(dt.timestamp())
    except (AttributeError, TypeError, ValueError, OverflowError):
        raise unavailable() from None


def plan_for(record, at):
    if record.get("status") == "active" and record.get("until", 0) > at.timestamp():
        return "pro"
    return "free"


def entitlement(sub, payments):
    """Verify both the subscription and the latest charge. Never extend a missed renewal."""
    status = sub.get("status")
    if status not in TERMINAL | {"active", "paused", "pending", "past_due", "on_hold"}:
        raise unavailable()
    if status != "active":
        return status, 0
    until = epoch(sub.get("next_billing_date"))
    if sub.get("expires_at"):
        until = min(until, epoch(sub["expires_at"]))
    if not payments:
        return "pending", 0
    if any(not isinstance(item, dict) for item in payments):
        raise unavailable()
    # A usage adjustment or mandate can have a successful payment without
    # buying a month. Dodo lists the covered dates on subscription charges.
    payments = [p for p in payments if p.get("charge_type") in (None, "new", "renewal", "plan_change")
                and ("service_periods" not in p or p["service_periods"])]
    if not payments:
        return "pending", 0
    payment = max(payments, key=lambda item: epoch(item.get("created_at")))
    if (payment.get("subscription_id") != sub["subscription_id"]
            or not isinstance(payment.get("customer"), dict)
            or payment["customer"].get("customer_id") != sub["customer"]["customer_id"]
            or payment.get("status") != "succeeded" or type(payment.get("total_amount")) is not int
            or payment["total_amount"] <= 0):
        raise unavailable()
    if payment.get("refund_status") == "full":
        return "refunded", 0
    if payment.get("dispute_status") not in (None, "dispute_won", "dispute_cancelled"):
        return "disputed", 0
    if "service_periods" in payment:
        periods = payment["service_periods"]
        if not isinstance(periods, list) or any(not isinstance(p, dict) for p in periods):
            raise unavailable()
        covered = [epoch(p.get("ends_at")) for p in periods if p.get("subscription_id") == sub["subscription_id"]
                   and epoch(p.get("starts_at")) <= now().timestamp()]
        if not covered:
            return "pending", 0
        until = min(until, max(covered))
    else:
        # Older API versions omit service_periods. Require a payment for
        # the current billing cycle, even after a late retry of an old bill.
        created = epoch(payment.get("created_at"))
        if (not sub.get("previous_billing_date") or created < epoch(sub["previous_billing_date"])
                or created > now().timestamp() or until - created > 35 * 86400):
            return "pending", 0
    if until <= now().timestamp():
        return "pending", 0
    return "active", until


class Checkout(BaseModel):
    model_config = ConfigDict(extra="forbid")
    country: str


class Billing:
    def __init__(self, db, cache, config=None):
        self.config = config or Config.load()
        self.enabled = self.config.mode != "disabled"
        self.dodo = Dodo(self.config)
        self.cache = cache
        if self.enabled:
            self.accounts = db["billing_" + self.config.mode]
            self.usage = db["usage_" + self.config.mode]
            self.accounts.create_index("checked")
            for key in ("ref", "customer", "subscription", "session"):
                self.accounts.create_index(key, unique=True, sparse=True)
            self.usage.create_index("purge_at", expireAfterSeconds=0)

    @contextmanager
    def exclusive(self, uid):
        key = f"billing:{self.config.mode}:{uid}"
        try:
            with self.cache.lock(key, timeout=90, blocking_timeout=2):
                yield
        except LockNotOwnedError:
            raise unavailable() from None
        except (RedisError, PyMongoError):
            raise unavailable() from None

    def rate_limit(self, key, limit):
        bucket = f"billing:{self.config.mode}:{key}:{int(now().timestamp() // 60)}"
        try:
            count, _ = self.cache.pipeline().incr(bucket).expire(bucket, 120).execute()
        except RedisError:
            raise unavailable() from None
        if count > limit:
            raise HTTPException(429, "Please wait a minute and try again.")

    def quote(self, country):
        country = country_code(country)
        if self.enabled:
            # Cache is shared across API workers. Never cache checkout links.
            key = f"quote:{self.config.mode}:{self.config.product}:{country}"
            try:
                cached = self.cache.get(key)
                if cached:
                    return json.loads(cached)
                self.rate_limit("public-preview", 120)
                quote = self.dodo.preview(country)
                self.cache.setex(key, 60, json.dumps(quote))
                return quote
            except RedisError:
                raise unavailable() from None
        return indicative_quote(country)

    def status(self, uid):
        current = now()
        record = (self.accounts.find_one({"_id": uid}) or {}) if self.enabled else {}
        plan = plan_for(record, current) if self.enabled else "beta"
        counter = self.usage.find_one({"_id": f"{uid}:{current:%Y-%m}"}) if self.enabled else None
        return {"mode": self.config.mode, "plan": plan, "status": record.get("status", "none"),
                "used": (counter or {}).get("used", 0), "limit": LIMITS.get(plan),
                "period": current.strftime("%Y-%m"), "until": record.get("until") or None,
                "cancel_scheduled": record.get("cancel", False),
                "can_manage": bool(record.get("customer")),
                "can_checkout": self.enabled and record.get("status", "none") in TERMINAL | {"none", "checkout"}}

    def reserve(self, uid):
        if not self.enabled:
            return None
        current = now()
        key = f"{uid}:{current:%Y-%m}"
        try:
            record = self.accounts.find_one({"_id": uid}) or {}
            limit = LIMITS[plan_for(record, current)]
            # When at capacity a conditional upsert collides with the unique _id.
            self.usage.update_one({"_id": key, "used": {"$not": {"$gte": limit}}},
                                  {"$inc": {"used": 1}, "$setOnInsert": {"purge_at": current + timedelta(days=95)}},
                                  upsert=True)
        except DuplicateKeyError:
            raise HTTPException(429, "Monthly AI request limit reached. Open Billing to review your plan.") from None
        except PyMongoError:
            raise unavailable() from None
        return key

    def release(self, key):
        if key:
            self.usage.update_one({"_id": key, "used": {"$gt": 0}}, {"$inc": {"used": -1}})

    def metered(self, handler):
        """Wrap the completed AI operation, including the worker used by SSE."""
        @functools.wraps(handler)
        async def run(*args, **kwargs):
            if not self.enabled:
                return await handler(*args, **kwargs)
            uid = str(kwargs["verifiedObj"]["user_id"])
            key = await run_in_threadpool(self.reserve, uid)
            success = False
            try:
                result = await handler(*args, **kwargs)
                status = result.get("status", 200) if isinstance(result, dict) else result.status
                success = 200 <= status < 300
                return result
            finally:
                if not success:
                    await run_in_threadpool(self.release, key)
        return run

    def require_enabled(self):
        if not self.enabled:
            raise HTTPException(503, "Payments are disabled during the free beta.")

    def start(self, uid, email, country):
        self.require_enabled()
        country_code(country)
        self.rate_limit(f"checkout:{uid}", 5)
        with self.exclusive(uid):
            record = self.accounts.find_one({"_id": uid}) or {}
            if record.get("status", "none") not in TERMINAL | {"none", "checkout"}:
                raise HTTPException(409, "Manage your existing subscription from Billing.")
            if record.get("session") and record.get("status") == "checkout":
                session = identifier(record["session"])
                state = self.dodo.call("GET", "/checkouts/" + session)
                if state.get("id") != session:
                    raise unavailable()
                if state.get("payment_status") not in (None, "failed", "cancelled"):
                    raise HTTPException(409, "A payment is in progress. Refresh your billing status.")
                expired = bool(state.get("expires_at") and epoch(state["expires_at"]) <= now().timestamp())
                if (expired or country != record["country"] or now().timestamp() - record["started"] > 900
                        or state.get("payment_status") in ("failed", "cancelled")):
                    if not expired:
                        closed = self.dodo.call("POST", f"/checkouts/{session}/expire")
                        if closed.get("id") != session or closed.get("payment_status") not in (None, "failed", "cancelled"):
                            raise unavailable()
                    record["status"] = "none"
            # Failed price validation must not leave an account pinned to
            # a country where the provider cannot offer checkout.
            self.dodo.check_product()
            self.dodo.preview(country, fresh=True)
            if record.get("status") != "checkout":
                values = {"ref": secrets.token_hex(24), "country": country, "status": "checkout",
                          "started": int(now().timestamp()), "cancel": False, "checked": 0}
                self.accounts.update_one({"_id": uid}, {"$set": values, "$unset": {
                    "session": "", "subscription": "", "until": ""}}, upsert=True)
                record.update(values)
            elif country != record["country"]:
                raise HTTPException(409, "Retry checkout with your original country first.")
            session, url = self.dodo.create_session(record, email)
            self.accounts.update_one({"_id": uid, "ref": record["ref"]}, {"$set": {"session": session}})
            return {"url": url}

    def portal(self, uid):
        self.require_enabled()
        self.rate_limit(f"portal:{uid}", 5)
        record = self.accounts.find_one({"_id": uid}) or {}
        if not record.get("customer"):
            raise HTTPException(409, "There is no billing account to manage.")
        return {"url": self.dodo.portal(record["customer"])}

    def _reconcile(self, record, sid, event_id=None):
        """Read the current state under the user lock, even for delayed or reordered webhooks."""
        sid = identifier(sid)
        sub = self.dodo.call("GET", "/subscriptions/" + sid)
        customer = identifier((sub.get("customer") or {}).get("customer_id"))
        # Some renewal payloads carry only a subscription ID. For the first
        # binding, require our private reference or the provider's checkout ID.
        ref = (sub.get("metadata") or {}).get("qurate_ref")
        if (sub.get("subscription_id") != sid or sub.get("product_id") != self.config.product
                or sub.get("quantity") != 1 or sub.get("payment_frequency_interval") != "Month"
                or sub.get("payment_frequency_count") != 1 or sub.get("on_demand") or sub.get("trial_period_days")
                or (ref is not None and ref != record["ref"])
                or record.get("customer", customer) != customer
                or record.get("subscription", sid) != sid):
            raise HTTPException(409, "Subscription details do not match the account.")
        payments = []
        if sub.get("status") == "active":
            payments = self.dodo.call("GET", "/payments", params={
                "subscription_id": sid, "status": "succeeded", "page_size": 10,
            }).get("items")
            if not isinstance(payments, list) or any(not isinstance(p, dict) for p in payments):
                raise unavailable()
        if not ref and not record.get("subscription"):
            if not record.get("session") or not any(
                p.get("checkout_session_id") == record["session"] and p.get("subscription_id") == sid
                for p in payments
            ):
                raise HTTPException(409, "Payment is not linked to this checkout.")
        state, until = entitlement(sub, payments)
        update = {"$set": {"customer": customer, "subscription": sid, "status": state,
                           "until": until, "cancel": bool(sub.get("cancel_at_next_billing_date")),
                           "checked": int(now().timestamp())}}
        if event_id:
            update["$push"] = {"events": {"$each": [event_id], "$slice": -64}}
        self.accounts.update_one({"_id": record["_id"], "ref": record["ref"]}, update)

    def sync(self, uid):
        self.require_enabled()
        self.rate_limit(f"sync:{uid}", 12)
        with self.exclusive(uid):
            record = self.accounts.find_one({"_id": uid}) or {}
            sid = record.get("subscription")
            if not sid and record.get("session"):
                check = self.dodo.call("GET", "/checkouts/" + identifier(record["session"]))
                if check.get("id") == record["session"] and check.get("payment_status") == "succeeded":
                    payment = self.dodo.call("GET", "/payments/" + identifier(check.get("payment_id")))
                    sid = payment.get("subscription_id")
            if sid:
                self._reconcile(record, sid)
            return self.status(uid)

    def webhook(self, raw, headers):
        self.require_enabled()
        try:
            event = Webhook(self.config.webhook_key).verify(raw, headers)
        except (WebhookVerificationError, ValueError, TypeError, OverflowError, KeyError):
            raise HTTPException(400, "Invalid webhook.") from None
        if not isinstance(event, dict) or not isinstance(event.get("data"), dict):
            raise HTTPException(400, "Invalid webhook.")
        event_id = headers["webhook-id"]
        kind, data = event.get("type", ""), event["data"]
        if not isinstance(kind, str) or not kind.startswith(("subscription.", "payment.", "refund.", "dispute.")):
            return
        if kind.startswith(("refund.", "dispute.")):
            data = self.dodo.call("GET", "/payments/" + identifier(data.get("payment_id")))
        sid = data.get("subscription_id")
        if not sid:
            return
        ref = (data.get("metadata") or {}).get("qurate_ref")
        target = {"subscription": identifier(sid)}
        if isinstance(ref, str) and ref:
            target = {"ref": ref}
        elif data.get("checkout_session_id") and not self.accounts.find_one(target, {"_id": 1}):
            target = {"session": identifier(data["checkout_session_id"])}
        account = self.accounts.find_one(target)
        if not account:
            return
        with self.exclusive(account["_id"]):
            account = self.accounts.find_one(target)
            if not account or event_id in account.get("events", []):
                return
            self._reconcile(account, sid, event_id)


def routes(billing, token):
    router = APIRouter(prefix="/billing", tags=["Billing"])
    auth = authentication_decorator(token)

    @router.get("/catalog")
    async def catalog(request: Request, response: Response):
        response.headers["Cache-Control"] = "private, no-store"
        header = billing.config.country_header
        country = request.headers.get(header, "").upper() if header else None
        return {"countries": COUNTRIES, "country": country if country in COUNTRIES else None,
                "mode": billing.config.mode, "limits": LIMITS}

    @router.get("/quote")
    def quote(country: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        return billing.quote(country)

    @router.get("/me")
    @auth
    async def status(request: Request, response: Response, verifiedObj: dict):
        response.headers["Cache-Control"] = "private, no-store"
        return await run_in_threadpool(billing.status, str(verifiedObj["user_id"]))

    @router.post("/checkout")
    @auth
    async def checkout(request: Request, body: Checkout, verifiedObj: dict):
        return await run_in_threadpool(billing.start, str(verifiedObj["user_id"]), verifiedObj["email"], body.country)

    @router.post("/portal")
    @auth
    async def portal(request: Request, verifiedObj: dict):
        return await run_in_threadpool(billing.portal, str(verifiedObj["user_id"]))

    @router.post("/sync")
    @auth
    async def sync(request: Request, verifiedObj: dict):
        return await run_in_threadpool(billing.sync, str(verifiedObj["user_id"]))

    @router.post("/webhook", status_code=204)
    async def webhook(request: Request):
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_EVENT:
                raise HTTPException(413, "Webhook too large.")
            raw.extend(chunk)
        await run_in_threadpool(billing.webhook, bytes(raw), dict(request.headers))
        return Response(status_code=204)

    return router
