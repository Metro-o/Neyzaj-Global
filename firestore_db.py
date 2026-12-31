import datetime
import json
import os
import secrets
import time

import firebase_admin
from firebase_admin import credentials, firestore
from google.cloud.firestore_v1.base_query import FieldFilter

_CRED_JSON = os.environ.get("FIREBASE_CREDENTIALS_JSON")
_CRED_PATH = os.environ.get("FIREBASE_CREDENTIALS_PATH", "secrets/firebase-service-account.json")

if not firebase_admin._apps:
    # Hosts that can't mount a local secret file (e.g. Render) pass the
    # service account as a JSON env var instead of FIREBASE_CREDENTIALS_PATH.
    cred = credentials.Certificate(json.loads(_CRED_JSON)) if _CRED_JSON else credentials.Certificate(_CRED_PATH)
    firebase_admin.initialize_app(cred)

db = firestore.client()
DELETE_FIELD = firestore.DELETE_FIELD

_USERS = db.collection("users")
_PRODUCTS = db.collection("products")
_LOGIN_ATTEMPTS = db.collection("login_attempts")
_ORDERS = db.collection("orders")
_SUB_ORDERS = db.collection("sub_orders")
_LEDGER = db.collection("ledger_entries")
_RFQS = db.collection("rfq_inquiries")
_AUDIT_LOGS = db.collection("audit_logs")
_SETTINGS = db.collection("settings")
_SESSIONS = db.collection("sessions")
_PASSWORD_RESETS = db.collection("password_resets")
_NOTIFICATIONS = db.collection("notifications")

MAX_FAILED_LOGIN_ATTEMPTS = 5
LOGIN_ATTEMPT_WINDOW_MINUTES = 15
LOGIN_LOCKOUT_MINUTES = 15
COMMISSION_RATE = 0.15
PAYOUT_HOLD_DAYS = 7
PASSWORD_RESET_TTL_MINUTES = 60

SELLER_TIERS = ("starter", "pro", "enterprise")
KYB_STATUSES = ("pending", "verified", "rejected")

CURRENCY_DECIMALS = {"TZS": 0, "UGX": 0, "KES": 2, "USD": 2}

DEFAULT_SETTINGS = {
    "commission_rate": COMMISSION_RATE,
    "support_email": "support@neyzajglobal.com",
    "maintenance_mode": False,
    "categories": ["ebooks", "templates", "courses", "planners", "designs", "physical"],
}


def to_minor_units(amount, currency="USD"):
    code = (currency or "USD").upper()
    decimals = CURRENCY_DECIMALS.get(code, 2)
    scale = 10 ** decimals
    return int(round(float(amount or 0) * scale))


def format_minor_units(amount_minor, currency="USD"):
    code = (currency or "USD").upper()
    decimals = CURRENCY_DECIMALS.get(code, 2)
    val = int(amount_minor or 0) / (10 ** decimals)
    return f"{int(round(val)):,}" if decimals == 0 else f"{val:,.2f}"


def log_audit(actor_email, action, target_type, target_id, metadata=None):
    _AUDIT_LOGS.add({
        "actor_email": (actor_email or "").lower(),
        "action": action,
        "target_type": target_type,
        "target_id": str(target_id),
        "metadata": metadata or {},
        "created_at": firestore.SERVER_TIMESTAMP,
    })


def get_recent_audit_logs(limit=200):
    query = _AUDIT_LOGS.order_by("created_at", direction=firestore.Query.DESCENDING).limit(limit)
    logs = []
    for doc in query.stream():
        d = doc.to_dict() or {}
        d["id"] = doc.id
        logs.append(d)
    return logs


_SETTINGS_CACHE_TTL = 30
_settings_cache = {"data": None, "at": 0.0}


def get_settings():
    if _settings_cache["data"] is not None and (time.monotonic() - _settings_cache["at"]) < _SETTINGS_CACHE_TTL:
        return _settings_cache["data"]

    doc = _SETTINGS.document("platform").get()
    merged = dict(DEFAULT_SETTINGS)
    if doc.exists:
        merged.update({k: v for k, v in doc.to_dict().items() if v is not None})

    _settings_cache["data"] = merged
    _settings_cache["at"] = time.monotonic()
    return merged


def update_settings(data):
    _SETTINGS.document("platform").set(data, merge=True)
    _settings_cache["at"] = 0.0


def get_user(email):
    doc = _USERS.document(email).get()
    return doc.to_dict() if doc.exists else None


def get_all_users():
    users = [doc.to_dict() for doc in _USERS.stream()]
    users.sort(key=lambda u: u.get("created_at") or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc), reverse=True)
    return users


def create_user(email, name, role, password_hash, currency="USD"):
    _USERS.document(email).set({
        "name": name,
        "email": email,
        "role": role,
        "password": password_hash,
        "currency": currency,
        "suspended": False,
        "kyb_status": "pending",
        "seller_tier": "starter",
        "created_at": firestore.SERVER_TIMESTAMP,
    })


def update_user_role(email, role, default_currency=None):
    update = {"role": role}
    if default_currency:
        doc = _USERS.document(email).get()
        if not doc.exists or not doc.to_dict().get("currency"):
            update["currency"] = default_currency
    _USERS.document(email).update(update)


def admin_set_user_role(email, role):
    if role not in ("buyer", "seller", "admin"):
        raise ValueError("Invalid role")
    doc_ref = _USERS.document(email)
    if not doc_ref.get().exists:
        return False
    doc_ref.update({"role": role})
    return True


def set_user_kyb_status(email, status, reason=None):
    """Returns the user's data on success, or None."""
    if status not in KYB_STATUSES:
        raise ValueError("Invalid KYB status")
    doc_ref = _USERS.document(email)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    update = {"kyb_status": status}
    update["kyb_rejection_reason"] = (reason or "").strip() if status == "rejected" else firestore.DELETE_FIELD
    doc_ref.update(update)
    data = snap.to_dict() or {}
    data.update(update)
    return data


def submit_kyb(email, business_name, registration_number, country, doc_key=None):
    """A seller (re-)submitting their business details for review always
    resets status to pending and clears any previous rejection reason."""
    doc_ref = _USERS.document(email)
    if not doc_ref.get().exists:
        return False
    update = {
        "kyb_status": "pending",
        "kyb_business_name": business_name,
        "kyb_registration_number": registration_number,
        "kyb_country": country,
        "kyb_submitted_at": firestore.SERVER_TIMESTAMP,
        "kyb_rejection_reason": firestore.DELETE_FIELD,
    }
    if doc_key:
        update["kyb_doc_key"] = doc_key
    doc_ref.update(update)
    return True


def set_user_seller_tier(email, tier):
    if tier not in SELLER_TIERS:
        raise ValueError("Invalid seller tier")
    doc_ref = _USERS.document(email)
    if not doc_ref.get().exists:
        return False
    doc_ref.update({"seller_tier": tier})
    return True


def set_user_suspended(email, suspended):
    doc_ref = _USERS.document(email)
    if not doc_ref.get().exists:
        return False
    doc_ref.update({"suspended": bool(suspended)})
    return True


def update_user_currency(email, currency):
    _USERS.document(email).update({"currency": currency})


def update_user_name(email, name):
    _USERS.document(email).update({"name": name})


def update_user_password(email, password_hash):
    _USERS.document(email).update({"password": password_hash})


def create_password_reset(email):
    email = (email or "").strip().lower()
    now = datetime.datetime.now(datetime.timezone.utc)

    for doc in _PASSWORD_RESETS.where(filter=FieldFilter("email", "==", email)).where(filter=FieldFilter("used", "==", False)).stream():
        doc.reference.update({"used": True})

    token = secrets.token_urlsafe(32)
    _PASSWORD_RESETS.document(token).set({
        "email": email,
        "used": False,
        "created_at": firestore.SERVER_TIMESTAMP,
        "expires_at": now + datetime.timedelta(minutes=PASSWORD_RESET_TTL_MINUTES),
    })
    return token


def get_valid_password_reset(token):
    if not token:
        return None
    doc = _PASSWORD_RESETS.document(token).get()
    if not doc.exists:
        return None
    data = doc.to_dict() or {}
    if data.get("used"):
        return None
    expires_at = data.get("expires_at")
    if expires_at and expires_at < datetime.datetime.now(datetime.timezone.utc):
        return None
    return data


def consume_password_reset(token):
    doc_ref = _PASSWORD_RESETS.document(token)
    if doc_ref.get().exists:
        doc_ref.update({"used": True})


def revoke_sessions_for_user(email, except_session_id=None):
    for doc in _SESSIONS.where(filter=FieldFilter("user_email", "==", email)).where(filter=FieldFilter("revoked", "==", False)).stream():
        if doc.id == except_session_id:
            continue
        doc.reference.update({"revoked": True, "revoked_at": firestore.SERVER_TIMESTAMP})


def get_approved_products():
    items = []
    for doc in _PRODUCTS.where(filter=FieldFilter("approved", "==", True)).stream():
        data = doc.to_dict() or {}
        if (data.get("status") or "approved").lower() == "archived":
            continue
        items.append(data)
    items.sort(key=lambda p: not p.get("featured", False))
    return items


def get_product_by_slug(slug):
    doc = _PRODUCTS.document(slug).get()
    return doc.to_dict() if doc.exists else None


def get_products_by_slugs(slugs):
    slugs = [s for s in slugs if s]
    if not slugs:
        return {}
    refs = [_PRODUCTS.document(slug) for slug in slugs]
    return {doc.id: doc.to_dict() for doc in db.get_all(refs) if doc.exists}


def create_product(slug, data):
    doc_data = dict(data)
    doc_data["slug"] = slug
    doc_data.setdefault("status", "approved" if doc_data.get("approved") else "pending")
    doc_data.setdefault("featured", False)
    doc_data["created_at"] = firestore.SERVER_TIMESTAMP
    _PRODUCTS.document(slug).set(doc_data)


def set_product_featured(slug, featured):
    doc_ref = _PRODUCTS.document((slug or "").strip())
    if not doc_ref.get().exists:
        return False
    doc_ref.update({"featured": bool(featured)})
    return True


def get_products_by_seller(email):
    query = _PRODUCTS.where(filter=FieldFilter("seller_email", "==", email)).order_by(
        "created_at", direction=firestore.Query.DESCENDING
    )
    return [doc.to_dict() for doc in query.stream()]


def get_product_counts_by_seller():
    counts = {}
    for doc in _PRODUCTS.stream():
        seller_email = (doc.to_dict() or {}).get("seller_email")
        if seller_email:
            counts[seller_email] = counts.get(seller_email, 0) + 1
    return counts


def _has_active_physical_sub_orders(slug, seller_email):
    email = (seller_email or "").strip().lower()
    for doc in _SUB_ORDERS.where(filter=FieldFilter("seller_email", "==", email)).stream():
        data = doc.to_dict() or {}
        if (data.get("fulfillment_status") or "").lower() not in ("processing", "shipped"):
            continue
        for item in data.get("items", []):
            if item.get("slug") == slug and (item.get("fulfillment_type") or "").lower() == "physical":
                return True
    return False


def archive_seller_product(slug, seller_email):
    slug = (slug or "").strip()
    email = (seller_email or "").strip().lower()
    doc_ref = _PRODUCTS.document(slug)
    snap = doc_ref.get()
    if not snap.exists:
        return {"ok": False, "reason": "not_found"}

    data = snap.to_dict() or {}
    if (data.get("seller_email") or "").strip().lower() != email:
        return {"ok": False, "reason": "forbidden"}

    if _has_active_physical_sub_orders(slug, email):
        return {"ok": False, "reason": "active_orders"}

    doc_ref.update({
        "status": "archived",
        "approved": False,
        "featured": False,
        "archived_at": firestore.SERVER_TIMESTAMP,
        "archived_by": email,
    })
    log_audit(email, "product_archived", "product", slug, {"previous_status": data.get("status")})
    return {"ok": True}


def restore_seller_product(slug, seller_email):
    slug = (slug or "").strip()
    email = (seller_email or "").strip().lower()
    doc_ref = _PRODUCTS.document(slug)
    snap = doc_ref.get()
    if not snap.exists:
        return {"ok": False, "reason": "not_found"}

    data = snap.to_dict() or {}
    if (data.get("seller_email") or "").strip().lower() != email:
        return {"ok": False, "reason": "forbidden"}

    doc_ref.update({
        "status": "pending",
        "approved": False,
        "restored_at": firestore.SERVER_TIMESTAMP,
        "archived_at": firestore.DELETE_FIELD,
    })
    log_audit(email, "product_restored_to_pending", "product", slug, {})
    return {"ok": True}


def update_seller_product(slug, seller_email, data, reset_to_pending):
    slug = (slug or "").strip()
    email = (seller_email or "").strip().lower()
    doc_ref = _PRODUCTS.document(slug)
    snap = doc_ref.get()
    if not snap.exists:
        return {"ok": False, "reason": "not_found"}

    existing = snap.to_dict() or {}
    if (existing.get("seller_email") or "").strip().lower() != email:
        return {"ok": False, "reason": "forbidden"}
    if (existing.get("status") or "").lower() == "archived":
        return {"ok": False, "reason": "archived"}

    update = dict(data)
    if reset_to_pending:
        update["status"] = "pending"
        update["approved"] = False
        update["rejection_reason"] = firestore.DELETE_FIELD
    doc_ref.update(update)
    log_audit(email, "product_edited", "product", slug, {"reset_to_pending": reset_to_pending})
    return {"ok": True}


def get_login_lockout_minutes_remaining(email):
    doc = _LOGIN_ATTEMPTS.document(email).get()
    if not doc.exists:
        return None
    locked_until = doc.to_dict().get("locked_until")
    if not locked_until:
        return None
    now = datetime.datetime.now(datetime.timezone.utc)
    if locked_until <= now:
        return None
    return max(1, int((locked_until - now).total_seconds() // 60) + 1)


def record_failed_login(email):
    ref = _LOGIN_ATTEMPTS.document(email)
    doc = ref.get()
    now = datetime.datetime.now(datetime.timezone.utc)
    data = doc.to_dict() if doc.exists else {}

    first_attempt_at = data.get("first_attempt_at")
    count = data.get("count", 0)
    was_locked = bool(data.get("locked_until"))
    if not first_attempt_at or (now - first_attempt_at) > datetime.timedelta(minutes=LOGIN_ATTEMPT_WINDOW_MINUTES):
        count = 0
        first_attempt_at = now
        was_locked = False
    count += 1

    update = {"count": count, "first_attempt_at": first_attempt_at}
    newly_locked = False
    if count >= MAX_FAILED_LOGIN_ATTEMPTS:
        update["locked_until"] = now + datetime.timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
        newly_locked = not was_locked
    ref.set(update)
    return newly_locked


def clear_login_attempts(email):
    _LOGIN_ATTEMPTS.document(email).delete()


def create_session(session_id, user_email, user_name, role, ip_address, user_agent, browser, os_name):
    _SESSIONS.document(session_id).set({
        "user_email": user_email,
        "user_name": user_name,
        "role": role,
        "ip_address": ip_address,
        "user_agent": user_agent,
        "browser": browser,
        "os": os_name,
        "login_at": firestore.SERVER_TIMESTAMP,
        "last_seen_at": firestore.SERVER_TIMESTAMP,
        "revoked": False,
    })


def get_session(session_id):
    if not session_id:
        return None
    doc = _SESSIONS.document(session_id).get()
    return doc.to_dict() if doc.exists else None


def touch_session(session_id):
    if not session_id:
        return
    doc_ref = _SESSIONS.document(session_id)
    if doc_ref.get().exists:
        doc_ref.update({"last_seen_at": firestore.SERVER_TIMESTAMP})


def update_session_role(session_id, role):
    if not session_id:
        return
    doc_ref = _SESSIONS.document(session_id)
    if doc_ref.get().exists:
        doc_ref.update({"role": role})


def revoke_session(session_id):
    if not session_id:
        return False
    doc_ref = _SESSIONS.document(session_id)
    if not doc_ref.get().exists:
        return False
    doc_ref.update({"revoked": True, "revoked_at": firestore.SERVER_TIMESTAMP})
    return True


def get_all_sessions():
    sessions = []
    for doc in _SESSIONS.stream():
        data = doc.to_dict() or {}
        data["session_id"] = doc.id
        sessions.append(data)
    sessions.sort(
        key=lambda s: s.get("last_seen_at") or s.get("login_at") or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc),
        reverse=True,
    )
    return sessions


def create_notification(recipient_email, type_, message, link=None):
    _NOTIFICATIONS.add({
        "recipient_email": (recipient_email or "").strip().lower(),
        "type": type_,
        "message": message,
        "link": link,
        "read": False,
        "created_at": firestore.SERVER_TIMESTAMP,
    })


def get_notifications_for_recipients(emails, limit=20):
    
    emails = list({(e or "").strip().lower() for e in emails if e})
    if not emails:
        return []
    rows = []
    for doc in _NOTIFICATIONS.where(filter=FieldFilter("recipient_email", "in", emails[:10])).stream():
        d = doc.to_dict() or {}
        d["id"] = doc.id
        rows.append(d)
    rows.sort(key=lambda n: n.get("created_at") or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc), reverse=True)
    return rows[:limit]


def mark_notification_read(notification_id, allowed_recipients):
    allowed = {(e or "").strip().lower() for e in allowed_recipients if e}
    doc_ref = _NOTIFICATIONS.document(notification_id)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    if data.get("recipient_email") not in allowed:
        return None
    doc_ref.update({"read": True})
    return data


def mark_all_notifications_read(emails):
    emails = list({(e or "").strip().lower() for e in emails if e})
    if not emails:
        return
    for doc in _NOTIFICATIONS.where(filter=FieldFilter("recipient_email", "in", emails[:10])).stream():
        if not (doc.to_dict() or {}).get("read"):
            doc.reference.update({"read": True})


def get_sub_orders_by_seller(seller_email):
    email = (seller_email or "").strip().lower()
    query = _SUB_ORDERS.where(filter=FieldFilter("seller_email", "==", email)).order_by(
        "created_at", direction=firestore.Query.DESCENDING
    )
    rows = []
    for doc in query.stream():
        d = doc.to_dict() or {}
        d["sub_order_id"] = d.get("sub_order_id") or doc.id
        d["has_physical"] = any((it.get("fulfillment_type") or it.get("kind")) == "physical" for it in d.get("items", []))
        curr = d.get("currency") or "USD"
        d["earning_display"] = format_minor_units(d.get("seller_earning_minor", 0), curr)
        rows.append(d)
    return rows


def update_seller_sub_order(sub_order_id, seller_email, tracking_number, fulfillment_status):
    ref = _SUB_ORDERS.document(sub_order_id)
    snap = ref.get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    if (data.get("seller_email") or "").lower() != (seller_email or "").strip().lower():
        return None
    ref.update({
        "tracking_number": tracking_number,
        "fulfillment_status": fulfillment_status,
        "updated_at": firestore.SERVER_TIMESTAMP,
    })
    data["tracking_number"] = tracking_number
    data["fulfillment_status"] = fulfillment_status
    return data


def get_seller_ledger_summary(seller_email, currency=None):
    email = (seller_email or "").strip().lower()
    buckets = {}

    for doc in _SUB_ORDERS.where(filter=FieldFilter("seller_email", "==", email)).stream():
        d = doc.to_dict() or {}
        curr = (d.get("currency") or "").strip().upper()
        if not curr:
            items = d.get("items") or []
            curr = ((items[0].get("currency") if items and isinstance(items[0], dict) else None) or currency or "").strip().upper()
        if not curr:
            continue

        b = buckets.setdefault(curr, {"gross": 0, "fees": 0, "held": 0, "available": 0, "paid": 0})
        b["gross"] += int(d.get("gross_minor") or 0)
        b["fees"] += int(d.get("commission_minor") or 0)
        net_m = int(d.get("seller_earning_minor") or 0)
        status = (d.get("payout_status") or "held").lower()

        if status == "paid":
            b["paid"] += net_m
        elif status == "eligible":
            b["available"] += net_m
        elif status != "clawed_back":
            b["held"] += net_m

    by_currency = {
        curr: {
            "currency": curr,
            "gross_display": format_minor_units(vals["gross"], curr),
            "fees_display": format_minor_units(vals["fees"], curr),
            "held_display": format_minor_units(vals["held"], curr),
            "available_display": format_minor_units(vals["available"], curr),
            "paid_display": format_minor_units(vals["paid"], curr),
        }
        for curr, vals in buckets.items()
    }

    requested = (currency or "").strip().upper() or None
    if requested and requested in by_currency:
        primary_curr = requested
    elif by_currency:
        primary_curr = next(iter(by_currency))
    else:
        primary_curr = requested

    if primary_curr:
        primary = by_currency.get(primary_curr) or {
            "currency": primary_curr,
            "gross_display": format_minor_units(0, primary_curr),
            "fees_display": format_minor_units(0, primary_curr),
            "held_display": format_minor_units(0, primary_curr),
            "available_display": format_minor_units(0, primary_curr),
            "paid_display": format_minor_units(0, primary_curr),
        }
    else:
        primary = {
            "currency": None,
            "gross_display": "0",
            "fees_display": "0",
            "held_display": "0",
            "available_display": "0",
            "paid_display": "0",
        }

    return {
        **primary,
        "currencies": list(by_currency.keys()),
        "by_currency": by_currency,
    }


def get_rfqs_by_seller(seller_email):
    email = (seller_email or "").strip().lower()
    query = _RFQS.where(filter=FieldFilter("seller_email", "==", email)).order_by(
        "created_at", direction=firestore.Query.DESCENDING
    )
    rows = []
    for doc in query.stream():
        d = doc.to_dict() or {}
        d["id"] = doc.id
        rows.append(d)
    return rows


def create_rfq(product_slug, product_title, seller_email, buyer_email, quantity, notes):
    doc_ref = _RFQS.document()
    doc_ref.set({
        "product_slug": product_slug,
        "product_title": product_title,
        "seller_email": (seller_email or "").strip().lower(),
        "buyer_email": (buyer_email or "").strip().lower(),
        "quantity": quantity,
        "notes": notes,
        "status": "open",
        "created_at": firestore.SERVER_TIMESTAMP,
    })
    return doc_ref.id


def respond_to_rfq(rfq_id, seller_email, quoted_price, message):
    """Returns the updated RFQ data on success, or None if not found / not owned by this seller."""
    doc_ref = _RFQS.document(rfq_id)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    if (data.get("seller_email") or "") != (seller_email or "").strip().lower():
        return None
    update = {
        "status": "quoted",
        "quoted_price": quoted_price,
        "quoted_message": message,
        "quoted_at": firestore.SERVER_TIMESTAMP,
    }
    doc_ref.update(update)
    data.update(update)
    data["id"] = rfq_id
    return data


def close_rfq(rfq_id, seller_email):
    """Returns the updated RFQ data on success, or None if not found / not owned by this seller."""
    doc_ref = _RFQS.document(rfq_id)
    snap = doc_ref.get()
    if not snap.exists:
        return None
    data = snap.to_dict() or {}
    if (data.get("seller_email") or "") != (seller_email or "").strip().lower():
        return None
    doc_ref.update({"status": "closed"})
    data["status"] = "closed"
    data["id"] = rfq_id
    return data


def create_order_transactional(user_email, items, shipping=None, fx_rates=None, payment_provider="pending_gateway"):
    email = (user_email or "").strip().lower()
    fx_rates = fx_rates or {"USD": 1.0}
    now = datetime.datetime.now(datetime.timezone.utc)
    hold_until = now + datetime.timedelta(days=PAYOUT_HOLD_DAYS)

    @firestore.transactional
    def _txn(transaction):
        order_ref = _ORDERS.document()
        seller_groups = {}
        order_items = []
        total_minor = 0
        primary_currency = "USD"

        for idx, row in enumerate(items):
            p = row["product"] if isinstance(row["product"], dict) else {}
            slug = p.get("slug")
            qty = int(row["qty"] or 1)
            prod_ref = _PRODUCTS.document(slug)
            prod_snap = prod_ref.get(transaction=transaction)
            if not prod_snap.exists:
                raise ValueError(f"Missing product: {slug}")
            prod = prod_snap.to_dict() or {}
            ftype = (prod.get("fulfillment_type") or "digital").lower()
            curr = (prod.get("currency") or "USD").upper()
            if idx == 0:
                primary_currency = curr

            seller_email = (prod.get("seller_email") or "").lower()
            if seller_email and seller_email == email:
                raise ValueError(f"Self-purchase is not allowed for product: {slug}")

            if ftype == "physical":
                stock = prod.get("stock")
                if stock is not None:
                    if int(stock) < qty:
                        raise ValueError(f"Insufficient stock for {slug}")
                    transaction.update(prod_ref, {"stock": int(stock) - qty})
            else:
                qty = 1

            unit_minor = to_minor_units(prod.get("price") or 0, curr)
            line_minor = unit_minor * qty
            comm_minor = int(round(line_minor * COMMISSION_RATE))
            net_minor = line_minor - comm_minor

            line_doc = {
                "slug": slug,
                "title": prod.get("title"),
                "fulfillment_type": ftype,
                "currency": curr,
                "fx_rate_used": fx_rates.get(curr, 1.0),
                "unit_price_minor": unit_minor,
                "line_total_minor": line_minor,
                "commission_rate": COMMISSION_RATE,
                "commission_minor": comm_minor,
                "seller_earning_minor": net_minor,
                "seller_email": seller_email,
                "qty": qty,
                "payout_status": "held",
            }
            order_items.append(line_doc)
            total_minor += line_minor

            grp = seller_groups.setdefault(seller_email, {
                "items": [], "gross_minor": 0, "commission_minor": 0, "seller_earning_minor": 0, "currency": curr,
            })
            grp["items"].append(line_doc)
            grp["gross_minor"] += line_minor
            grp["commission_minor"] += comm_minor
            grp["seller_earning_minor"] += net_minor

        transaction.set(order_ref, {
            "user_email": email,
            "items": order_items,
            "currency": primary_currency,
            "total_minor": total_minor,
            "subtotal": total_minor / (10 ** CURRENCY_DECIMALS.get(primary_currency, 2)),
            "payment_provider": payment_provider,
            "payment_status": "pending_payment",
            "status": "pending_payment",
            "shipping": shipping,
            "created_at": firestore.SERVER_TIMESTAMP,
        })

        for seller_email, grp in seller_groups.items():
            sub_ref = _SUB_ORDERS.document()
            transaction.set(sub_ref, {
                "sub_order_id": sub_ref.id,
                "order_id": order_ref.id,
                "buyer_email": email,
                "seller_email": seller_email,
                "currency": grp["currency"],
                "items": grp["items"],
                "gross_minor": grp["gross_minor"],
                "commission_rate": COMMISSION_RATE,
                "commission_minor": grp["commission_minor"],
                "seller_earning_minor": grp["seller_earning_minor"],
                "fulfillment_status": "processing",
                "tracking_number": "",
                "payout_status": "held",
                "payment_status": "pending_payment",
                "hold_until": hold_until,
                "created_at": firestore.SERVER_TIMESTAMP,
            })
            transaction.set(_LEDGER.document(), {
                "seller_email": seller_email,
                "order_id": order_ref.id,
                "sub_order_id": sub_ref.id,
                "type": "sale_hold",
                "currency": grp["currency"],
                "delta_minor": grp["seller_earning_minor"],
                "hold_until": hold_until,
                "created_at": firestore.SERVER_TIMESTAMP,
            })

        return order_ref.id

    return _txn(db.transaction())

def create_order(user_email, items, subtotal, shipping):
    order_items = []
    for row in items:
        p = row["product"]
        order_items.append({
            "slug": p.get("slug") if isinstance(p, dict) else getattr(p, "slug", None),
            "title": p.get("title") if isinstance(p, dict) else getattr(p, "title", None),
            "price": p.get("price") if isinstance(p, dict) else getattr(p, "price", None),
            "seller_email": p.get("seller_email") if isinstance(p, dict) else getattr(p, "seller_email", None),
            "qty": row["qty"],
            "line_total": row["line_total"],
            "payout_status": "unpaid",
        })

    doc_ref = _ORDERS.document()
    doc_ref.set({
        "user_email": user_email,
        "items": order_items,
        "subtotal": subtotal,
        "shipping": shipping,
        "status": "pending",
        "created_at": firestore.SERVER_TIMESTAMP,
    })
    return doc_ref.id


def get_seller_sales(email, commission_rate=COMMISSION_RATE):
    gross = 0.0
    items_sold = 0
    order_ids = set()

    for order in _ORDERS.stream():
        data = order.to_dict()
        matched = False
        for item in data.get("items", []):
            if item.get("seller_email") == email:
                decimals = CURRENCY_DECIMALS.get((item.get("currency") or "USD").upper(), 2)
                gross += (item.get("line_total_minor") or 0) / (10 ** decimals)
                items_sold += item.get("qty") or 0
                matched = True
        if matched:
            order_ids.add(order.id)

    return {
        "gross": gross,
        "commission": gross * commission_rate,
        "net": gross * (1 - commission_rate),
        "items_sold": items_sold,
        "orders_count": len(order_ids),
    }


def get_seller_sales_by_day(email, days=14):
    today = datetime.datetime.now(datetime.timezone.utc).date()
    start_day = today - datetime.timedelta(days=days - 1)
    daily_totals = {start_day + datetime.timedelta(days=i): 0.0 for i in range(days)}

    for order in _ORDERS.stream():
        data = order.to_dict()
        created_at = data.get("created_at")
        if not created_at:
            continue
        order_day = created_at.date()
        if order_day not in daily_totals:
            continue
        for item in data.get("items", []):
            if item.get("seller_email") == email:
                decimals = CURRENCY_DECIMALS.get((item.get("currency") or "USD").upper(), 2)
                daily_totals[order_day] += (item.get("line_total_minor") or 0) / (10 ** decimals)

    return [
        {"date": d.isoformat(), "label": f"{d.strftime('%b')} {d.day}", "total": round(daily_totals[d], 2)}
        for d in sorted(daily_totals)
    ]


def get_all_products():
    items = [doc.to_dict() for doc in _PRODUCTS.stream()]
    items.sort(key=lambda p: p.get("created_at") or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc), reverse=True)
    return items


def set_product_status(slug, status, reason=None):
    """Returns the product's data (including seller_email/title) on success, or None."""
    status = (status or "").strip().lower()
    if status not in ("approved", "rejected", "pending", "archived"):
        raise ValueError("Invalid product status")
    doc_ref = _PRODUCTS.document((slug or "").strip())
    snap = doc_ref.get()
    if not snap.exists:
        return None
    update = {"status": status, "approved": status == "approved"}
    update["rejection_reason"] = (reason or "").strip() if status == "rejected" else firestore.DELETE_FIELD
    doc_ref.update(update)
    data = snap.to_dict() or {}
    data.update(update)
    data["slug"] = data.get("slug") or slug
    return data


def get_all_orders():
    orders = []
    for doc in _ORDERS.stream():
        o = doc.to_dict()
        o["id"] = doc.id
        orders.append(o)
    orders.sort(key=lambda o: o.get("created_at") or datetime.datetime.min.replace(tzinfo=datetime.timezone.utc), reverse=True)
    return orders


def get_orders_by_buyer(email):
    query = _ORDERS.where(filter=FieldFilter("user_email", "==", email)).order_by(
        "created_at", direction=firestore.Query.DESCENDING
    )
    orders = []
    for doc in query.stream():
        o = doc.to_dict()
        o["id"] = doc.id
        orders.append(o)
    return orders


def get_order_by_id(order_id):
    doc = _ORDERS.document(order_id).get()
    if not doc.exists:
        return None
    data = doc.to_dict()
    data["id"] = doc.id
    return data


def _get_sub_orders_for_order(order_id):
    return list(_SUB_ORDERS.where(filter=FieldFilter("order_id", "==", order_id)).stream())


def mark_order_paid(order_id):
    """Marks an order (and its sub-orders) paid. Called only after the
    payment is independently reconciled with ClickPesa's Query Payment API -
    see clickpesa.get_payment_status and the /webhooks/clickpesa route."""
    doc_ref = _ORDERS.document(order_id)
    doc = doc_ref.get()
    if not doc.exists:
        return None
    data = doc.to_dict()
    if data.get("payment_status") == "paid":
        return data  # already processed - webhooks can be delivered more than once

    doc_ref.update({"payment_status": "paid", "status": "paid"})
    for sub_doc in _get_sub_orders_for_order(order_id):
        sub_doc.reference.update({"payment_status": "paid"})

    data["payment_status"] = "paid"
    data["status"] = "paid"
    data["id"] = order_id
    return data


def mark_order_payment_failed(order_id, reason=None):
    doc_ref = _ORDERS.document(order_id)
    doc = doc_ref.get()
    if not doc.exists:
        return False
    doc_ref.update({"payment_status": "failed", "status": "payment_failed", "payment_failure_reason": reason})
    for sub_doc in _get_sub_orders_for_order(order_id):
        sub_doc.reference.update({"payment_status": "failed"})
    return True


def mark_order_seller_paid(order_id, seller_email, paid=True):
    doc_ref = _ORDERS.document(order_id)
    doc = doc_ref.get()
    if not doc.exists:
        return False
    data = doc.to_dict()
    items = data.get("items", [])
    changed = False
    for item in items:
        if item.get("seller_email") == seller_email:
            item["payout_status"] = "paid" if paid else "unpaid"
            changed = True
    if changed:
        doc_ref.update({"items": items})
    return changed


def get_seller_balances(commission_rate=COMMISSION_RATE):
    balances = {}

    for order in _ORDERS.stream():
        data = order.to_dict()
        for item in data.get("items", []):
            email = item.get("seller_email")
            if not email:
                continue
            b = balances.setdefault(email, {"gross": 0.0, "paid": 0.0, "unpaid": 0.0})
            decimals = CURRENCY_DECIMALS.get((item.get("currency") or "USD").upper(), 2)
            line_total = (item.get("line_total_minor") or 0) / (10 ** decimals)
            net = line_total * (1 - commission_rate)
            b["gross"] += line_total
            if item.get("payout_status") == "paid":
                b["paid"] += net
            else:
                b["unpaid"] += net

    return balances


def get_admin_analytics(commission_rate=COMMISSION_RATE):
    products = get_all_products()
    orders_docs = list(_ORDERS.stream())
    users_docs = list(_USERS.stream())

    gmv_total = 0.0
    commission_total = 0.0
    payout_total = 0.0
    daily_map = {}

    for d in orders_docs:
        o = d.to_dict() or {}
        total = float(o.get("subtotal") or 0)
        comm = round(total * commission_rate, 2)
        payout = round(total - comm, 2)

        gmv_total = round(gmv_total + total, 2)
        commission_total = round(commission_total + comm, 2)
        payout_total = round(payout_total + payout, 2)

        created_at = o.get("created_at")
        day_key = created_at.date().isoformat() if created_at else "unknown"
        if day_key not in daily_map:
            daily_map[day_key] = {"revenue": 0.0, "commission": 0.0}
        daily_map[day_key]["revenue"] = round(daily_map[day_key]["revenue"] + total, 2)
        daily_map[day_key]["commission"] = round(daily_map[day_key]["commission"] + comm, 2)

    sorted_days = sorted(k for k in daily_map if k != "unknown")[-10:]
    chart_series = {
        "labels": sorted_days,
        "revenue": [daily_map[k]["revenue"] for k in sorted_days],
        "commission": [daily_map[k]["commission"] for k in sorted_days],
    }

    status_counts = {"approved": 0, "pending": 0, "rejected": 0, "archived": 0}
    for p in products:
        st = (p.get("status") or ("approved" if p.get("approved") else "pending")).lower()
        status_counts[st] = status_counts.get(st, 0) + 1

    roles_counts = {"buyer": 0, "seller": 0, "admin": 0}
    for u in users_docs:
        r = ((u.to_dict() or {}).get("role") or "buyer").lower()
        roles_counts[r] = roles_counts.get(r, 0) + 1

    return {
        "metrics": {
            "gmv_total": gmv_total,
            "commission_total": commission_total,
            "payout_total": payout_total,
            "orders_count": len(orders_docs),
            "pending_count": status_counts["pending"],
            "approved_count": status_counts["approved"],
            "rejected_count": status_counts["rejected"],
            "archived_count": status_counts["archived"],
            "users_count": len(users_docs),
            "sellers_count": roles_counts["seller"],
        },
        "chart_series": chart_series,
        "status_counts": status_counts,
        "products": products,
    }


# Collections meaningful enough to back up. Excludes sessions/login_attempts/
# password_resets - live security tokens, not business data worth restoring.
BACKUP_COLLECTIONS = {
    "users": _USERS,
    "products": _PRODUCTS,
    "orders": _ORDERS,
    "sub_orders": _SUB_ORDERS,
    "ledger_entries": _LEDGER,
    "rfq_inquiries": _RFQS,
    "notifications": _NOTIFICATIONS,
    "settings": _SETTINGS,
    "audit_logs": _AUDIT_LOGS,
}

# Every collection in the app - used only for a full wipe, which (unlike
# backup) also needs to clear sessions/login_attempts/password_resets.
ALL_COLLECTIONS = {
    **BACKUP_COLLECTIONS,
    "sessions": _SESSIONS,
    "login_attempts": _LOGIN_ATTEMPTS,
    "password_resets": _PASSWORD_RESETS,
}


def get_backup_data():
    """Returns {collection_name: [doc_dict, ...]} for every backup-eligible
    collection, with each doc's Firestore id included as "id"."""
    data = {}
    for name, ref in BACKUP_COLLECTIONS.items():
        rows = []
        for doc in ref.stream():
            if name == "settings" and doc.id == "security":
                continue  # holds the wipe-key hash - not meaningful backup data
            d = doc.to_dict() or {}
            d["id"] = doc.id
            rows.append(d)
        data[name] = rows
    return data


def _delete_all(collection_ref, batch_size=400):
    deleted_total = 0
    while True:
        docs = list(collection_ref.limit(batch_size).stream())
        if not docs:
            break
        batch = db.batch()
        for doc in docs:
            batch.delete(doc.reference)
        batch.commit()
        deleted_total += len(docs)
    return deleted_total


def get_wipe_key_hash():
    doc = _SETTINGS.document("security").get()
    return (doc.to_dict() or {}).get("wipe_key_hash") if doc.exists else None


def set_wipe_key_hash(hash_value):
    _SETTINGS.document("security").set({"wipe_key_hash": hash_value}, merge=True)


def wipe_all_collections():
    """Deletes every document in every collection. Irreversible - callers
    must gate this behind their own confirmation/authorization checks."""
    counts = {}
    for name, ref in ALL_COLLECTIONS.items():
        counts[name] = _delete_all(ref)
    return counts
