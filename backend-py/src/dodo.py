"""Dodo-hosted checkout and localized quotes. No card details touch Qurate."""
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from threading import Lock
from urllib.parse import urlsplit

import requests
from babel.core import get_global
from babel.numbers import get_currency_precision, get_territory_currencies
from fastapi import HTTPException

log = logging.getLogger(__name__)
COUNTRIES = sorted(c for c in get_global("territory_currencies")
                   if re.fullmatch("[A-Z]{2}", c) and c not in {"AC", "DG", "EA", "EU", "IC", "TA", "XK"}
                   and get_territory_currencies(c))
BASE = {"US": ("USD", 1200), "IN": ("INR", 49900)}
MODES = {"test_mode": "https://test.dodopayments.com", "live_mode": "https://live.dodopayments.com"}


@dataclass(frozen=True)
class Config:
    mode: str
    app_url: str
    product: str
    api_key: str = field(repr=False)
    webhook_key: str = field(repr=False)
    country_header: str = ""

    @classmethod
    def load(cls):
        mode = os.getenv("DODO_ENVIRONMENT", "disabled").strip()
        production = os.getenv("ENVIRONMENT", "").lower() == "production"
        origin = os.getenv("PUBLIC_APP_URL", "").strip().rstrip("/")
        if not origin and not production and mode != "live_mode":
            origin = "http://localhost:5173"
        config = cls(mode, origin, os.getenv("DODO_PRO_PRODUCT_ID", "").strip(),
                     os.getenv("DODO_PAYMENTS_API_KEY", "").strip(),
                     os.getenv("DODO_WEBHOOK_KEY", "").strip(),
                     os.getenv("BILLING_COUNTRY_HEADER", "").strip().lower())
        if config.country_header not in ("", "cf-ipcountry", "x-vercel-ip-country", "cloudfront-viewer-country"):
            raise RuntimeError("Unsupported billing country header")
        if mode != "disabled":
            if mode not in MODES or not (config.api_key and config.webhook_key and config.product):
                raise RuntimeError("Incomplete Dodo billing configuration")
            if production and mode != "live_mode":
                raise RuntimeError("Test payments cannot grant production access")
            if ((mode == "live_mode" and config.api_key.startswith("dodo_test_"))
                    or (mode == "test_mode" and config.api_key.startswith("dodo_live_"))):
                raise RuntimeError("Dodo credentials do not match the selected environment")
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", config.product):
                raise RuntimeError("Invalid Dodo product ID")
            url = urlsplit(origin)
            local = url.hostname in ("localhost", "127.0.0.1", "::1")
            if (not url.hostname or url.username or url.password or url.path or url.query or url.fragment
                    or (mode == "live_mode" and local)
                    or (url.scheme != "https" and not (local and url.scheme == "http"))):
                raise RuntimeError("Use the public HTTPS frontend origin for PUBLIC_APP_URL")
        return config


def unavailable():
    return HTTPException(503, "Billing is temporarily unavailable. Please try again shortly.")


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,160}", value):
        raise unavailable()
    return value


def hosted_url(value):
    if not isinstance(value, str) or any(c.isspace() or c == "\\" for c in value):
        raise unavailable()
    try:
        parsed = urlsplit(value)
    except ValueError:
        raise unavailable() from None
    if parsed.scheme != "https" or not re.fullmatch(r"([a-z0-9-]+\.)+dodopayments\.com", parsed.netloc):
        raise unavailable()
    return value


def country_code(value):
    if value not in COUNTRIES:
        raise HTTPException(422, "Choose a valid billing country.")
    return value


def amount(value):
    if type(value) is not int or not 0 < value <= 10**12:
        raise unavailable()
    return value


def preview_quote(result, country, product):
    items = result.get("product_cart")
    currency = result.get("currency")
    totals = result.get("recurring_breakup")
    if (result.get("billing_country") != country or not isinstance(currency, str)
            or not re.fullmatch("[A-Z]{3}", currency) or not isinstance(totals, dict)
            or not isinstance(items, list) or len(items) != 1 or not isinstance(items[0], dict)
            or items[0].get("product_id") != product or items[0].get("quantity") != 1
            or items[0].get("is_subscription") is not True or items[0].get("is_usage_based")
            or result.get("trial_period_days") or totals.get("discount")):
        raise unavailable()
    subtotal = amount(totals.get("subtotal"))
    if country in BASE and (currency, subtotal) != BASE[country]:
        log.error("Dodo price differs from published price for %s", country)
        raise unavailable()
    total = amount(totals.get("total_amount"))
    if total < subtotal:
        raise unavailable()
    return {"currency": currency, "amount_minor": subtotal, "total_minor": total, "source": "dodo"}


@lru_cache(maxsize=1)
def _rates(hour):
    # One common feed. We never send the visitor's IP or selected region to an FX service.
    response = requests.get("https://api.frankfurter.dev/v2/rates?base=USD", timeout=(2, 4))
    response.raise_for_status()
    return {row["quote"]: row for row in response.json() if row.get("base") == "USD"}


def indicative_quote(country):
    currency, minor = BASE.get(country, BASE["US"])
    base = {"currency": currency, "amount_minor": minor, "source": "list"}
    if country in BASE:
        return base
    local = get_territory_currencies(country)[0]
    if local == "USD":
        return base
    try:
        row = _rates(int(time.time() // 3600))[local]
        age = (date.today() - date.fromisoformat(row["date"])).days
        price = Decimal(minor) / 100 * Decimal(str(row["rate"])) * 10**get_currency_precision(local)
        # A market's business date can be one day ahead of the UTC server.
        if not -1 <= age <= 7 or not 0 < price <= 10**12:
            return base
        return {"currency": local, "amount_minor": int(price.quantize(1, rounding=ROUND_HALF_UP)),
                "source": "estimate", "rate_date": row["date"]}
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError, InvalidOperation):
        return base


class Dodo:
    def __init__(self, config):
        self.config = config
        self._quotes = {}
        self._lock = Lock()

    def call(self, method, path, body=None, *, key=None, params=None):
        headers = {"Authorization": f"Bearer {self.config.api_key}"}
        if key:
            headers["X-Idempotency-Key"] = key
        try:
            res = requests.request(method, MODES[self.config.mode] + path, headers=headers,
                                   json=body, params=params, timeout=(3, 9), allow_redirects=False)
            if res.status_code not in (200, 201):
                log.warning("Dodo request failed with status %s", res.status_code)
                raise unavailable()
            data = res.json()
            if not isinstance(data, dict):
                raise unavailable()
            return data
        except (requests.RequestException, ValueError):
            raise unavailable() from None

    def cart(self, country):
        return {"product_cart": [{"product_id": self.config.product, "quantity": 1}],
                "billing_address": {"country": country_code(country)}}

    def check_product(self):
        product = self.call("GET", "/products/" + identifier(self.config.product))
        price = product.get("price") or {}
        if (not isinstance(price, dict) or product.get("product_id") != self.config.product or not product.get("is_recurring")
                or product.get("pricing_mode") != "by_country" or price.get("type") != "recurring_price"
                or price.get("payment_frequency_interval") != "Month" or price.get("payment_frequency_count") != 1
                or (price.get("currency"), price.get("price")) != BASE["US"]
                or any(price.get(k) for k in ("trial_period_days", "purchasing_power_parity",
                                              "discount", "discount_bps", "tax_inclusive"))):
            log.error("Dodo product configuration differs from Qurate Pro")
            raise unavailable()

    def preview(self, country, *, fresh=False):
        with self._lock:
            expires, cached = self._quotes.get(country, (0, None))
            if not fresh and time.monotonic() < expires:
                return cached
        quote = preview_quote(self.call("POST", "/checkouts/preview", self.cart(country)),
                              country, self.config.product)
        with self._lock:
            self._quotes[country] = (time.monotonic() + 60, quote)
        return quote

    def create_session(self, account, email):
        customer = ({"customer_id": account["customer"]} if account.get("customer") else {"email": email})
        data = self.call("POST", "/checkouts", {
            **self.cart(account["country"]), "customer": customer,
            "metadata": {"qurate_ref": account["ref"]},
            "return_url": self.config.app_url + "/billing?checkout=return",
            "cancel_url": self.config.app_url + "/billing?checkout=cancelled",
            "show_saved_payment_methods": False,
            "feature_flags": {
                "allow_customer_editing_email": False, "allow_currency_selection": False,
                "allow_customer_editing_country": True, "allow_discount_code": False,
                "always_create_new_customer": not bool(account.get("customer")),
            },
        }, key=account["ref"])
        return identifier(data.get("session_id")), hosted_url(data.get("checkout_url"))

    def portal(self, customer):
        result = self.call("POST", f"/customers/{identifier(customer)}/customer-portal/session",
                           params={"send_email": "false", "return_url": self.config.app_url + "/billing"})
        return hosted_url(result.get("link"))
