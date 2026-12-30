
import hashlib
import hmac
import json
import os
import time

import requests

BASE_URL = os.environ.get("CLICKPESA_BASE_URL", "https://api.clickpesa.com").rstrip("/") + "/third-parties"
CLIENT_ID = os.environ.get("CLICKPESA_CLIENT_ID")
API_KEY = os.environ.get("CLICKPESA_API_KEY")
CHECKSUM_KEY = os.environ.get("CLICKPESA_CHECKSUM_KEY")

_token_cache = {"value": None, "expires_at": 0}


class ClickPesaError(Exception):
    pass


def is_configured():
    return bool(CLIENT_ID and API_KEY)


def _canonicalize(value):

    if isinstance(value, dict):
        return {k: _canonicalize(value[k]) for k in sorted(value.keys())}
    if isinstance(value, list):
        return [_canonicalize(v) for v in value]
    return value


def compute_checksum(payload):
    
    if not CHECKSUM_KEY:
        return None
    canonical = _canonicalize(payload)
    body = json.dumps(canonical, separators=(",", ":"))
    return hmac.new(CHECKSUM_KEY.encode("utf-8"), body.encode("utf-8"), hashlib.sha256).hexdigest()


def verify_checksum(payload, checksum):
    if not CHECKSUM_KEY or not checksum:
        return False
    expected = compute_checksum(payload)
    return bool(expected) and hmac.compare_digest(expected, checksum)


def _get_token():
    now = time.time()
    if _token_cache["value"] and _token_cache["expires_at"] > now:
        return _token_cache["value"]

    resp = requests.post(
        f"{BASE_URL}/generate-token",
        headers={"client-id": CLIENT_ID, "api-key": API_KEY},
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    token = data.get("token")
    if not data.get("success") or not token:
        raise ClickPesaError("ClickPesa did not return a token")

    _token_cache["value"] = token  # already prefixed "Bearer "
    _token_cache["expires_at"] = now + 55 * 60
    return token


def _request(method, path, **kwargs):
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = _get_token()
    resp = requests.request(method, f"{BASE_URL}{path}", headers=headers, timeout=20, **kwargs)
    if resp.status_code >= 400:
        raise ClickPesaError(f"ClickPesa {method} {path} failed ({resp.status_code}): {resp.text[:300]}")
    return resp.json()


def initiate_ussd_push(order_reference, amount, currency, phone_number):
    payload = {
        "amount": str(amount),
        "currency": currency,
        "orderReference": order_reference,
        "phoneNumber": phone_number,
    }
    checksum = compute_checksum(payload)
    if checksum:
        payload["checksum"] = checksum
    return _request("POST", "/payments/initiate-ussd-push-request", json=payload)


def create_checkout_link(order_reference, amount, currency, customer_name, customer_email, customer_phone, description):
    payload = {
        "totalPrice": str(amount),
        "orderReference": order_reference,
        "orderCurrency": currency,
        "customerName": customer_name,
        "customerEmail": customer_email,
        "customerPhone": customer_phone,
        "description": description,
    }
    checksum = compute_checksum(payload)
    if checksum:
        payload["checksum"] = checksum
    data = _request("POST", "/checkout-link/generate-checkout-url", json=payload)
    link = data.get("checkoutLink")
    if not link:
        raise ClickPesaError("ClickPesa did not return a checkoutLink")
    return link


def get_payment_status(order_reference):
   
    data = _request("GET", "/payments/all", params={"orderReference": order_reference})
    rows = data.get("data") or []
    if not rows:
        return None
    return rows[0].get("status")
