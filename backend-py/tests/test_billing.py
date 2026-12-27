"""Unit and contract tests. No Dodo, FX, or customer account requests."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
import os
from types import SimpleNamespace
import uuid

import pytest
import redis
import requests
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pymongo import MongoClient
from standardwebhooks import Webhook

from src import billing, billing_check, billing_reconcile, dodo

KEY = "whsec_" + base64.b64encode(b"only-for-local-billing-tests-1234").decode()
CONFIG = dodo.Config("test_mode", "http://localhost:5173", "pdt_pro", "demo", KEY)
AUTH = {"accesstoken": "alice"}


def product():
    return {"product_id": "pdt_pro", "is_recurring": True, "pricing_mode": "by_country",
            "price": {"type": "recurring_price", "price": 1200, "currency": "USD",
                      "payment_frequency_interval": "Month", "payment_frequency_count": 1}}


@pytest.mark.parametrize("change", [{"type": "one_time_price"}, {"price": 12000}, {"currency": "EUR"},
                                     {"payment_frequency_interval": "Year"}, {"payment_frequency_count": 2},
                                     {"trial_period_days": 7}, {"purchasing_power_parity": True},
                                     {"discount_bps": 250}, {"tax_inclusive": True}])
def test_catalog_mistakes_fail_before_charging(monkeypatch, change):
    client = dodo.Dodo(CONFIG)
    entry = product()
    entry["price"].update(change)
    monkeypatch.setattr(client, "call", lambda *args: entry)
    with pytest.raises(HTTPException):
        client.check_product()


def preview():
    return {"billing_country": "IN", "currency": "INR", "product_cart": [
        {"product_id": "pdt_pro", "quantity": 1, "is_subscription": True, "is_usage_based": False}],
        "recurring_breakup": {"subtotal": 49900, "total_amount": 58882, "tax": 8982}}


def subscription(ref="ref"):
    return {"subscription_id": "sub_one", "customer": {"customer_id": "cus_one"},
            "product_id": "pdt_pro", "quantity": 1, "status": "active", "metadata": {"qurate_ref": ref},
            "payment_frequency_interval": "Month", "payment_frequency_count": 1,
            "previous_billing_date": (billing.now() - timedelta(hours=1)).isoformat(),
            "next_billing_date": (billing.now() + timedelta(days=30)).isoformat()}


def charge():
    return {"payment_id": "pay_one", "subscription_id": "sub_one", "customer": {"customer_id": "cus_one"},
            "status": "succeeded", "total_amount": 49900, "created_at": billing.now().isoformat()}


@pytest.mark.parametrize("url", [
    "http://checkout.dodopayments.com/foo", "javascript:alert(1)", "https://dodopayments.com.attacker.test",
    "https://x@checkout.dodopayments.com", "https://evil.test\\.dodopayments.com/", None, "",
])
def test_bad_hosted_destinations(url):
    with pytest.raises(HTTPException):
        dodo.hosted_url(url)


@pytest.mark.parametrize("country", ["in", "USA", "XX", "", "gb ", "ZZ", None])
def test_invalid_country(country):
    with pytest.raises(HTTPException):
        dodo.country_code(country)


@pytest.mark.parametrize("field", ["DODO_PRO_PRODUCT_ID", "DODO_WEBHOOK_KEY", "DODO_PAYMENTS_API_KEY"])
def test_incomplete_config_stops_startup(field, monkeypatch):
    for key in ("DODO_PRO_PRODUCT_ID", "DODO_WEBHOOK_KEY", "DODO_PAYMENTS_API_KEY"):
        monkeypatch.setenv(key, "test-only")
    monkeypatch.setenv("DODO_ENVIRONMENT", "test_mode")
    monkeypatch.delenv(field)
    with pytest.raises(RuntimeError):
        dodo.Config.load()


@pytest.mark.parametrize("mode,url", [
    ("live_mode", "http://example.com"), ("live_mode", "https://localhost:5173"),
    ("live_mode", "https://app.example.org/evil"), ("live_mode", "https://user@host.test"),
    ("test_mode", "https://example.org"), ("other", "https://example.org"),
])
def test_production_config_restrictions(mode, url, monkeypatch):
    for key in ("DODO_PRO_PRODUCT_ID", "DODO_WEBHOOK_KEY", "DODO_PAYMENTS_API_KEY"):
        monkeypatch.setenv(key, "test-only")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DODO_ENVIRONMENT", mode)
    monkeypatch.setenv("PUBLIC_APP_URL", url)
    with pytest.raises(RuntimeError):
        dodo.Config.load()


@pytest.mark.parametrize("change", [
    {"currency": "USD"}, {"billing_country": "GB"}, {"product_cart": []}, {"trial_period_days": 7},
    {"recurring_breakup": None}, {"recurring_breakup": {"subtotal": 49900, "total_amount": 49800}},
    {"recurring_breakup": {"subtotal": 100, "total_amount": 100}},
    {"recurring_breakup": {"subtotal": True, "total_amount": 200}},
    {"recurring_breakup": {"subtotal": 49900.0, "total_amount": 49900}},
])
def test_price_mismatch_blocks_checkout(change):
    with pytest.raises(HTTPException):
        dodo.preview_quote({**preview(), **change}, "IN", "pdt_pro")


def test_correct_product_price_and_tax():
    assert dodo.preview_quote(preview(), "IN", "pdt_pro") == {
        "source": "dodo", "amount_minor": 49900, "total_minor": 58882, "currency": "INR"}


@pytest.mark.parametrize("country,currency,rate,expected", [
    ("JP", "JPY", 150, 1800), ("GB", "GBP", 0.781, 937), ("KW", "KWD", 0.3064, 3677),
    ("DE", "EUR", 0.9, 1080), ("AU", "AUD", 1.5, 1800),
])
def test_local_currency_minor_units(monkeypatch, country, currency, rate, expected):
    monkeypatch.setattr(dodo, "_rates", lambda _: {currency: {"rate": rate, "date": dodo.date.today().isoformat()}})
    assert dodo.indicative_quote(country)["amount_minor"] == expected


@pytest.mark.parametrize("rate,age", [(0, 0), (-1, 0), ("bad", 0), (1, 8), (1, -10)])
def test_broken_fx_falls_back_to_list_price(rate, age, monkeypatch):
    day = (dodo.date.today() - timedelta(days=age)).isoformat()
    monkeypatch.setattr(dodo, "_rates", lambda _: {"EUR": {"rate": rate, "date": day}})
    assert dodo.indicative_quote("DE") == dodo.indicative_quote("US")


@pytest.mark.parametrize("status", ["paused", "cancelled", "expired", "on_hold", "past_due", "failed", "pending"])
def test_non_active_subscription_has_no_entitlement(status):
    assert billing.entitlement({**subscription(), "status": status}, [charge()]) == (status, 0)


@pytest.mark.parametrize("change", [
    {"refund_status": "full"}, {"dispute_status": "dispute_lost"}, {"dispute_status": "dispute_opened"},
    {"created_at": (billing.now() - timedelta(days=40)).isoformat()},
])
def test_refunds_disputes_and_unpaid_renewals(change):
    assert billing.entitlement(subscription(), [{**charge(), **change}])[1] == 0


@pytest.mark.parametrize("change", [{"status": "pending"}, {"customer": {}}, {"total_amount": 0}, {"subscription_id": "sub_two"}])
def test_unrelated_or_failed_charge_rejected(change):
    with pytest.raises(HTTPException):
        billing.entitlement(subscription(), [{**charge(), **change}])


def test_mandate_alone_never_unlocks_pro():
    assert billing.entitlement(subscription(), []) == ("pending", 0)


def test_expiry_is_enforced_even_without_a_webhook():
    at = billing.now()
    assert billing.plan_for({"status": "active", "until": at.timestamp()}, at) == "free"
    assert billing.plan_for({"status": "active", "until": at.timestamp() + 1}, at) == "pro"


@pytest.mark.parametrize("code", [301, 400, 401, 403, 429, 500, 502])
def test_provider_rejection_does_not_leak_response(monkeypatch, code):
    def fail(method, url, **kwargs):
        assert url == "https://test.dodopayments.com/checkouts/preview"
        assert kwargs["allow_redirects"] is False
        return SimpleNamespace(status_code=code, text="private")
    monkeypatch.setattr(requests, "request", fail)
    with pytest.raises(HTTPException) as error:
        dodo.Dodo(CONFIG).preview("IN")
    assert error.value.status_code == 503 and "private" not in error.value.detail


def test_timeout_fails_closed(monkeypatch):
    def offline(*args, **kwargs):
        raise requests.Timeout("private")
    monkeypatch.setattr(requests, "request", offline)
    with pytest.raises(HTTPException, match="temporarily unavailable"):
        dodo.Dodo(CONFIG).create_session({"country": "IN", "ref": "ref"}, "demo@example.com")


def client_for(service):
    app = FastAPI()
    app.state.user_lookup = lambda user_id: {"status": 200, "anotherValid": {"user_id": user_id}}
    token = SimpleNamespace(verifyToken=lambda t: SimpleNamespace(
        status=200, anotherValid={"user_id": t, "email": t + "@example.org"}))
    app.include_router(billing.routes(service, token))
    return TestClient(app)


def test_disabled_beta_retains_access_without_redis_or_dodo():
    service = billing.Billing(None, None, dodo.Config("disabled", "", "", "", "", "cf-ipcountry"))
    client = client_for(service)
    assert client.get("/billing/catalog", headers={"cf-ipcountry": "in"}).json()["country"] == "IN"
    assert client.get("/billing/quote?country=IN").json()["amount_minor"] == 49900
    assert client.get("/billing/me", headers=AUTH).json()["plan"] == "beta"
    assert client.post("/billing/checkout", headers=AUTH, json={"country": "IN"}).status_code == 503
    assert service.reserve("alice") is None


@pytest.mark.parametrize("action", ["portal", "checkout", "sync", "me"])
def test_anonymous_billing_rejected(action):
    client = client_for(billing.Billing(None, None, dodo.Config("disabled", "", "", "", "")))
    response = client.request("GET" if action == "me" else "POST", "/billing/" + action, json={"country": "IN"})
    assert response.status_code == 401


@pytest.fixture
def sandbox(monkeypatch):
    if os.getenv("QURATE_INTEGRATION") != "1":
        pytest.skip("Disposable Docker integration only")
    assert os.getenv("QURATE_TEST_MONGO_URI") == "mongodb://mongo:27017"
    assert os.getenv("QURATE_TEST_REDIS_HOST") == "redis"
    mongo = MongoClient("mongodb://mongo:27017", serverSelectionTimeoutMS=3000)
    db = mongo["billing_tests_" + uuid.uuid4().hex]
    cache = redis.Redis(host="redis", db=7, decode_responses=True)
    service = billing.Billing(db, cache, CONFIG)
    uid = uuid.uuid4().hex
    state = SimpleNamespace(service=service, calls=[], user=uid, auth={"accesstoken": uid},
                            api=client_for(service), sub=subscription(), charge=charge(), session=None)

    def fake(method, path, body=None, **kwargs):
        state.calls.append((method, path, body, kwargs))
        if path == "/products/pdt_pro":
            return product()
        if path == "/checkouts/preview":
            return preview()
        if path == "/checkouts":
            state.sub["metadata"] = body["metadata"]
            state.session = {"id": "cks_one", "payment_status": None}
            return {"checkout_url": "https://checkout.dodopayments.com/demo", "session_id": "cks_one"}
        if path == "/checkouts/cks_one":
            return state.session
        if path == "/subscriptions/sub_one":
            return state.sub
        if path == "/payments/pay_one":
            return state.charge
        if path == "/payments":
            return {"items": [state.charge]}
        if path == "/customers/cus_one/customer-portal/session":
            return {"link": "https://customer.dodopayments.com/test"}
        pytest.fail("Unexpected provider call: " + path)

    monkeypatch.setattr(service.dodo, "call", fake)
    try:
        yield state
    finally:
        mongo.drop_database(db.name)
        mongo.close()
        cache.close()


def checkout(s):
    return s.api.post("/billing/checkout", headers=s.auth, json={"country": "IN"})


def send_event(s, event="subscription.active", event_id="evt_one", offset=0, tamper=False):
    raw = json.dumps({"type": event, "data": s.sub}).encode()
    time = billing.now() + timedelta(seconds=offset)
    signature = Webhook(KEY).sign(event_id, time, raw)
    headers = {"webhook-id": event_id, "webhook-timestamp": str(int(time.timestamp())),
               "webhook-signature": signature}
    return s.api.post("/billing/webhook", headers=headers, content=raw + (b" " if tamper else b""))


@pytest.mark.parametrize("field", ["price", "amount", "customer", "user_id", "metadata", "product_id", "currency", "return_url"])
def test_client_cannot_override_checkout(sandbox, field):
    s = sandbox
    assert s.api.post("/billing/checkout", headers=s.auth, json={"country": "IN", field: "bad"}).status_code == 422
    assert not s.calls


def test_checkout_portal_and_event_replay(sandbox):
    s = sandbox
    assert checkout(s).status_code == 200
    assert s.calls[-1][2]["customer"] == {"email": s.user + "@example.org"}
    assert s.calls[-1][2]["product_cart"] == [{"product_id": "pdt_pro", "quantity": 1}]
    key = s.calls[-1][3]["key"]
    assert checkout(s).status_code == 200 and s.calls[-1][3]["key"] == key
    assert s.service.status(s.user)["plan"] == "free"
    assert send_event(s).status_code == 204
    count = len(s.calls)
    assert send_event(s).status_code == 204 and len(s.calls) == count
    assert s.service.status(s.user)["plan"] == "pro"
    assert checkout(s).status_code == 409
    assert s.api.post("/billing/portal", headers=AUTH).status_code == 409
    assert s.api.post("/billing/portal", headers=s.auth).status_code == 200
    assert s.calls[-1][3]["params"]["send_email"] == "false"


@pytest.mark.parametrize("offset,tamper", [(0, True), (-900, False), (900, False)])
def test_invalid_or_stale_webhook(sandbox, offset, tamper):
    assert checkout(sandbox).status_code == 200
    assert send_event(sandbox, offset=offset, tamper=tamper).status_code == 400
    assert sandbox.service.status(sandbox.user)["plan"] == "free"


def test_unsigned_and_oversized_events(sandbox):
    api = sandbox.api
    assert api.post("/billing/webhook", content=b"{}").status_code == 400
    assert api.post("/billing/webhook", content=b"x" * (billing.MAX_EVENT + 1)).status_code == 413


def test_delayed_event_rechecks_canonical_state(sandbox):
    s = sandbox
    checkout(s)
    assert send_event(s).status_code == 204
    s.sub["status"] = "cancelled"
    assert send_event(s, "subscription.active", "late").status_code == 204
    assert s.service.status(s.user)["plan"] == "free"


def test_browser_return_uses_stored_checkout_only(sandbox):
    s = sandbox
    checkout(s)
    assert s.api.post("/billing/sync?paid=true", headers=s.auth).json()["plan"] == "free"
    s.session.update({"payment_status": "succeeded", "payment_id": "pay_one"})
    assert s.api.post("/billing/sync", headers=s.auth).json()["plan"] == "pro"
    assert s.api.post("/billing/sync", headers=AUTH).json()["plan"] == "free"


@pytest.mark.parametrize("change", [{"product_id": "wrong"}, {"quantity": 2}, {"payment_frequency_interval": "Year"}])
def test_unexpected_subscription_rejected(sandbox, change):
    checkout(sandbox)
    sandbox.sub.update(change)
    assert send_event(sandbox).status_code == 409
    assert sandbox.service.status(sandbox.user)["plan"] == "free"


def test_monthly_cap_concurrent_and_separate_accounts(sandbox):
    s = sandbox
    def attempt(_):
        try:
            s.service.reserve(s.user)
            return 1
        except HTTPException as exc:
            assert exc.status_code == 429
            return 0
    with ThreadPoolExecutor(max_workers=12) as pool:
        assert sum(pool.map(attempt, range(65))) == 30
    assert s.service.status(s.user)["used"] == 30
    assert s.service.status("different")["used"] == 0
    checkout(s)
    assert send_event(s).status_code == 204
    s.service.reserve(s.user)
    assert s.service.status(s.user)["used"] == 31


def test_failed_operations_return_quota_and_month_rollover(sandbox, monkeypatch):
    s = sandbox

    @s.service.metered
    async def operation(verifiedObj, code):
        if code == 500:
            raise RuntimeError
        return {"status": code}

    for status in (400, 403, 502, 503):
        asyncio.run(operation(verifiedObj={"user_id": s.user}, code=status))
    with pytest.raises(RuntimeError):
        asyncio.run(operation(verifiedObj={"user_id": s.user}, code=500))
    assert s.service.status(s.user)["used"] == 0
    asyncio.run(operation(verifiedObj={"user_id": s.user}, code=200))
    assert s.service.status(s.user)["used"] == 1
    future = billing.now() + timedelta(days=32)
    monkeypatch.setattr(billing, "now", lambda: future)
    assert s.service.status(s.user)["used"] == 0


def test_disabled_preflight_does_not_contact_provider(monkeypatch):
    monkeypatch.setattr(requests, "request", lambda *a, **k: pytest.fail("Unexpected request"))
    assert billing_check.check(dodo.Config("disabled", "", "", "", "")) == 2


@pytest.mark.parametrize("wrong_currency,expected", [(False, 0), (True, 1)])
def test_preflight_is_read_only(monkeypatch, wrong_currency, expected):
    def mock(self, method, path, body=None, **kwargs):
        if method == "GET" and path == "/products/pdt_pro":
            return product()
        assert method == "POST" and path == "/checkouts/preview"
        country = body["billing_address"]["country"]
        currency, amount = {"US": ("USD", 1200), "IN": ("INR", 49900),
                            "GB": ("USD" if wrong_currency else "GBP", 925),
                            "JP": ("JPY", 1850)}[country]
        return {**preview(), "currency": currency, "billing_country": country,
                "recurring_breakup": {"subtotal": amount, "total_amount": amount}}
    monkeypatch.setattr(dodo.Dodo, "call", mock)
    assert billing_check.check(CONFIG) == expected


@pytest.mark.parametrize("session,expected", [(None, 409), ("cks_other", 409), ("cks_one", 200)])
def test_verified_payment_binding_when_subscription_metadata_missing(sandbox, session, expected):
    s = sandbox
    checkout(s)
    s.session.update({"payment_status": "succeeded", "payment_id": "pay_one"})
    s.sub.pop("metadata")
    s.charge["checkout_session_id"] = session
    assert s.api.post("/billing/sync", headers=s.auth).status_code == expected
    assert s.service.status(s.user)["plan"] == ("pro" if expected == 200 else "free")


def test_cancellation_at_period_end_and_refund(sandbox):
    s = sandbox
    checkout(s)
    s.sub["cancel_at_next_billing_date"] = True
    assert send_event(s).status_code == 204
    account = s.service.status(s.user)
    assert account["plan"] == "pro" and account["cancel_scheduled"]
    s.charge["refund_status"] = "full"
    s.sub["payment_id"] = "pay_one"
    assert send_event(s, "refund.succeeded", "refunded").status_code == 204
    assert s.service.status(s.user)["plan"] == "free"


def test_repeat_checkout_blocked_while_payment_processing(sandbox):
    s = sandbox
    checkout(s)
    s.session["payment_status"] = "processing"
    assert checkout(s).status_code == 409
    assert len([c for c in s.calls if c[1] == "/checkouts"]) == 1


def test_cancelled_user_can_resubscribe_with_bound_customer(sandbox):
    s = sandbox
    checkout(s)
    first = s.sub["metadata"]["qurate_ref"]
    s.sub["status"] = "cancelled"
    assert send_event(s, "subscription.cancelled").status_code == 204
    assert checkout(s).status_code == 200
    assert s.calls[-1][2]["customer"] == {"customer_id": "cus_one"}
    assert s.sub["metadata"]["qurate_ref"] != first


def test_concurrent_checkout_requests_keep_one_reference(sandbox):
    s = sandbox
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: checkout(s).status_code, range(3)))
    assert results == [200, 200, 200]
    assert len({c[3]["key"] for c in s.calls if c[1] == "/checkouts"}) == 1


def period(start=-1, end=24, sid="sub_one"):
    at = billing.now()
    return {"subscription_id": sid, "starts_at": (at + timedelta(hours=start)).isoformat(),
            "ends_at": (at + timedelta(hours=end)).isoformat()}


@pytest.mark.parametrize("coverage", [[], [period(-5, -1)], [period(2, 6)], [period(sid="sub_other")]])
def test_uncovered_period_does_not_unlock_pro(coverage):
    payment = {**charge(), "service_periods": coverage}
    assert billing.entitlement(subscription(), [payment]) == ("pending", 0)


def test_verified_dates_cap_access_even_when_next_billing_date_changes():
    coverage = period()
    payment = {**charge(), "charge_type": "renewal", "service_periods": [coverage]}
    assert billing.entitlement(subscription(), [payment]) == ("active", billing.epoch(coverage["ends_at"]))


def test_usage_only_receipt_cannot_extend_or_shorten_paid_service():
    payment = {**charge(), "service_periods": [period()]}
    usage = {**charge(), "charge_type": "renewal", "service_periods": [], "includes_usage": True}
    assert billing.entitlement(subscription(), [payment, usage]) == billing.entitlement(subscription(), [payment])


def test_legacy_missing_billing_cycle_is_unverified():
    sub = subscription()
    sub.pop("previous_billing_date")
    assert billing.entitlement(sub, [charge()]) == ("pending", 0)


def test_legacy_recent_receipt_from_the_previous_cycle_is_insufficient():
    previous = {**charge(), "created_at": (billing.now() - timedelta(hours=3)).isoformat()}
    assert billing.entitlement(subscription(), [previous]) == ("pending", 0)


@pytest.mark.parametrize("bad", [True, None, "49", -1, 1.1])
def test_charge_must_have_valid_minor_units(bad):
    with pytest.raises(HTTPException):
        billing.entitlement(subscription(), [{**charge(), "total_amount": bad}])


def test_failed_quote_does_not_pin_billing_country(sandbox):
    s = sandbox
    assert s.api.post("/billing/checkout", headers=s.auth, json={"country": "US"}).status_code == 503
    assert s.service.status(s.user)["status"] == "none"
    assert checkout(s).status_code == 200


def test_expired_checkout_uses_new_reference(sandbox):
    s = sandbox
    checkout(s)
    original = s.sub["metadata"]["qurate_ref"]
    s.session["expires_at"] = (billing.now() - timedelta(minutes=1)).isoformat()
    assert checkout(s).status_code == 200
    assert original != s.sub["metadata"]["qurate_ref"]


def test_missed_webhook_recovered_once_and_refund_seen(sandbox):
    s = sandbox
    checkout(s)
    s.session.update({"payment_status": "succeeded", "payment_id": "pay_one"})
    assert billing_reconcile.reconcile(s.service, 10) == 0
    assert s.service.status(s.user)["plan"] == "pro"
    count = len(s.calls)
    assert billing_reconcile.reconcile(s.service, 10) == 0 and len(s.calls) == count
    s.service.accounts.update_one({"_id": s.user}, {"$set": {"checked": 0}})
    s.charge["refund_status"] = "full"
    assert billing_reconcile.reconcile(s.service, 10) == 0
    assert s.service.status(s.user)["plan"] == "free"


def test_recovery_backoff_preserves_last_verified_plan(sandbox, monkeypatch):
    s = sandbox
    checkout(s)
    assert send_event(s).status_code == 204
    s.service.accounts.update_one({"_id": s.user}, {"$set": {"checked": 0}})

    def offline(uid):
        raise HTTPException(503)
    monkeypatch.setattr(s.service, "sync", offline)
    assert billing_reconcile.reconcile(s.service, 1) == 1
    assert s.service.status(s.user)["plan"] == "pro"
    assert billing_reconcile.reconcile(s.service, 1) == 0
