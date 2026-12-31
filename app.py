import datetime
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import socket
import time
import zipfile
from urllib.parse import urlparse
from dotenv import load_dotenv
import requests
import cloudinary
import cloudinary.uploader
from werkzeug.utils import secure_filename
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory, send_file, abort, flash, g
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash, check_password_hash
from flask_limiter import Limiter

load_dotenv()

import chatbot
import clickpesa
import firestore_db

app = Flask(__name__)
# Render (and most PaaS hosts) terminate TLS at a proxy and forward plain
# HTTP with X-Forwarded-* headers - without this, url_for(_external=True)
# (used in password-reset emails) and request.is_secure would see http.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"

_secret_key = os.environ.get("SECRET_KEY")
if not _secret_key:
    if not DEBUG:
        raise RuntimeError(
            "SECRET_KEY environment variable must be set when FLASK_DEBUG is not enabled. "
            "A missing SECRET_KEY lets anyone forge session cookies (including admin sessions)."
        )
    _secret_key = "neyzaj-global-dev-secret-key"
    app.logger.warning("SECRET_KEY is not set - using an insecure development default. Set SECRET_KEY before deploying.")
app.secret_key = _secret_key

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=not DEBUG,
    PERMANENT_SESSION_LIFETIME=datetime.timedelta(days=7),
    MAX_CONTENT_LENGTH=25 * 1024 * 1024,
)

CLOUDINARY_CONFIGURED = bool(
    os.environ.get("CLOUDINARY_CLOUD_NAME")
    and os.environ.get("CLOUDINARY_API_KEY")
    and os.environ.get("CLOUDINARY_API_SECRET")
)
if CLOUDINARY_CONFIGURED:
    cloudinary.config(
        cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
        api_key=os.environ["CLOUDINARY_API_KEY"],
        api_secret=os.environ["CLOUDINARY_API_SECRET"],
        secure=True,
    )
else:
    app.logger.warning(
        "Cloudinary is not configured - cover images will be saved to local disk, "
        "which does not survive restarts/redeploys on most hosts."
    )

ADMIN_COOKIE_NAME = "neyzaj_admin_sid"
ADMIN_IDLE_SECONDS = 30 * 60
USER_IDLE_SECONDS = 5 * 60

EMAIL_RE = re.compile(r"^[A-Za-z0-9.+_-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

CURRENCIES = {
    "USD": {"label": "US Dollar (USD)", "symbol": "$"},
    "KES": {"label": "Kenyan Shilling (KES)", "symbol": "KSh"},
    "TZS": {"label": "Tanzanian Shilling (TZS)", "symbol": "TSh"},
    "UGX": {"label": "Ugandan Shilling (UGX)", "symbol": "USh"},
    "NGN": {"label": "Nigerian Naira (NGN)", "symbol": "₦"},
    "GHS": {"label": "Ghanaian Cedi (GHS)", "symbol": "GH₵"},
    "ZAR": {"label": "South African Rand (ZAR)", "symbol": "R"},
    "EUR": {"label": "Euro (EUR)", "symbol": "€"},
    "GBP": {"label": "British Pound (GBP)", "symbol": "£"},
}
DEFAULT_CURRENCY = "USD"

TIER_LISTING_LIMITS = {
    "starter": 25,
    "pro": 250,
    "enterprise": 5000,
}

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_ASSET_EXTS = {".zip", ".pdf", ".rar", ".7z", ".epub"}
ALLOWED_KYB_EXTS = {".pdf", ".png", ".jpg", ".jpeg"}


def _safe_next_url(target):
    if not target or not isinstance(target, str):
        return None
    target = target.strip()
    if "\\" in target:
        return None
    if target.startswith("/") and not target.startswith("//"):
        parsed = urlparse(target)
        if not parsed.netloc:
            return target
    return None


def _get_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


@app.before_request
def _csrf_protect():
    if request.method == "POST" and not request.is_json:
        token = session.get("_csrf_token")
        submitted = request.form.get("csrf_token")
        if not token or not submitted or not secrets.compare_digest(token, submitted):
            abort(400, description="Invalid or expired form. Please refresh the page and try again.")


@app.errorhandler(400)
def _handle_bad_request(err):
    message = err.description if isinstance(err.description, str) else "Something went wrong. Please try again."
    flash(message, "error")
    target = None
    if request.referrer:
        parsed = urlparse(request.referrer)
        if parsed.netloc == request.host:
            target = _safe_next_url(parsed.path)
    return redirect(target or url_for("index"))


def _email_is_admin(email, role=None):
    if role == "admin":
        return True
    admin_emails = {
        e.strip().lower()
        for e in os.environ.get("NEYZAJ_ADMIN_EMAILS", "").split(",")
        if e.strip()
    }
    return bool(email and email.strip().lower() in admin_emails)


def _resolve_user_role(email, stored_role):
    """Maps a Firestore user's stored role to the main-site session role,
    recognizing admins (by role or NEYZAJ_ADMIN_EMAILS) so they can browse
    the main site as themselves instead of being downgraded to 'buyer'."""
    if stored_role == "seller":
        return "seller"
    if _email_is_admin(email, stored_role):
        return "admin"
    return "buyer"


def _sign_admin_token(payload_dict):
    raw = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
    sig = hmac.new(app.secret_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    return f"{raw.hex()}.{sig}"


def _verify_admin_token(token):
    if not token or "." not in token:
        return None
    hex_raw, sig = token.rsplit(".", 1)
    try:
        raw = bytes.fromhex(hex_raw)
    except ValueError:
        return None
    expected = hmac.new(app.secret_key.encode("utf-8"), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if time.time() - float(data.get("last_seen", 0)) > ADMIN_IDLE_SECONDS:
        return None
    return data


def _set_admin_cookie(response, email, name, sid):
    token = _sign_admin_token({
        "email": email,
        "name": name,
        "sid": sid,
        "last_seen": int(time.time()),
    })
    response.set_cookie(
        ADMIN_COOKIE_NAME,
        token,
        max_age=ADMIN_IDLE_SECONDS,
        path="/admin",
        httponly=True,
        secure=not DEBUG,
        samesite="Strict",
    )


def _clear_admin_cookie(response):
    response.delete_cookie(ADMIN_COOKIE_NAME, path="/admin")


def _get_admin_session():
    token = request.cookies.get(ADMIN_COOKIE_NAME)
    data = _verify_admin_token(token)
    if not data:
        return None
    record = firestore_db.get_session(data.get("sid"))
    if not record or record.get("revoked") or record.get("user_email") != data.get("email"):
        return None
    user = firestore_db.get_user(data["email"])
    if not user or user.get("suspended") or not _email_is_admin(data["email"], user.get("role")):
        return None
    data["name"] = user.get("name") or data.get("name")
    return data


def _is_admin():
    return _get_admin_session() is not None


def _require_admin():
    if not _is_admin():
        return redirect(url_for("admin_login"))
    return None


@app.before_request
def _session_validity_gate():
    """Backs the main-site session cookie with a revocable Firestore record,
    and re-checks suspension/role against Firestore on every request."""
    if request.path.startswith(("/admin", "/static", "/images")):
        return None
    if not session.get("user_email"):
        return None

    next_path = _safe_next_url(request.path)

    record = firestore_db.get_session(session.get("sid"))
    if not record or record.get("revoked") or record.get("user_email") != session.get("user_email"):
        session.clear()
        flash("Your session has ended. Please log in again.", "error")
        if request.method == "GET" and not request.path.startswith("/api/"):
            return redirect(url_for("login", next=next_path))
        return None

    user = firestore_db.get_user(session["user_email"])
    if not user or user.get("suspended"):
        session.clear()
        flash("Your account access has changed. Please log in again.", "error")
        if request.method == "GET" and not request.path.startswith("/api/"):
            return redirect(url_for("login", next=next_path))
        return None
    session["user_role"] = _resolve_user_role(session["user_email"], user.get("role"))

    last_seen = record.get("last_seen_at")
    now = datetime.datetime.now(datetime.timezone.utc)

    if last_seen and (now - last_seen) > datetime.timedelta(seconds=USER_IDLE_SECONDS):
        firestore_db.revoke_session(session["sid"])
        session.clear()
        flash("You were signed out after a period of inactivity. Please log in again.", "error")
        if request.method == "GET" and not request.path.startswith("/api/"):
            return redirect(url_for("login", next=next_path))
        return None

    if not last_seen or (now - last_seen) > datetime.timedelta(seconds=60):
        firestore_db.touch_session(session["sid"])
    return None


@app.before_request
def _maintenance_gate():
    if request.path.startswith(("/admin", "/static", "/images", "/api/status")):
        return None
    if firestore_db.get_settings().get("maintenance_mode"):
        return render_template("maintenance.html"), 503
    return None


@app.route("/api/status")
def api_status():
    return jsonify({"maintenance": bool(firestore_db.get_settings().get("maintenance_mode"))})


def _get_csp_nonce():
    if "_csp_nonce" not in g.__dict__:
        g._csp_nonce = secrets.token_urlsafe(16)
    return g._csp_nonce


@app.after_request
def _set_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if not DEBUG:
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )

    if request.path.startswith("/admin") and request.endpoint != "admin_logout":
        admin_data = _get_admin_session()
        if admin_data:
            _set_admin_cookie(response, admin_data["email"], admin_data["name"], admin_data["sid"])

    if response.mimetype == "text/html":
        nonce = _get_csp_nonce()
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}' https://cdn.tailwindcss.com; "
            "script-src-attr 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
            "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
            "img-src 'self' data: https://images.unsplash.com https://res.cloudinary.com; "
            "connect-src 'self'; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'none'"
        )
    return response


def _filter_and_sort_products(items, q="", category="all", fulfillment="all", sort="newest"):
    q = (q or "").strip().lower()
    category = (category or "all").strip().lower()
    fulfillment = (fulfillment or "all").strip().lower()
    sort = (sort or "newest").strip().lower()

    filtered = []
    for p in items:
        p_cat = (getattr(p, "category", None) or (p.get("category") if isinstance(p, dict) else "") or "").lower()
        p_type = (getattr(p, "fulfillment_type", None) or (p.get("fulfillment_type") if isinstance(p, dict) else "") or "").lower()
        p_title = (getattr(p, "title", None) or (p.get("title") if isinstance(p, dict) else "") or "").lower()
        p_seller = (
            getattr(p, "seller_name", None)
            or getattr(p, "seller", None)
            or (p.get("seller_name") or p.get("seller") if isinstance(p, dict) else "")
            or ""
        ).lower()

        if category != "all" and p_cat != category:
            continue
        if fulfillment != "all" and p_type != fulfillment:
            continue
        if q and (q not in p_title and q not in p_seller and q not in p_cat):
            continue
        filtered.append(p)

    def get_price(item):
        val = getattr(item, "price", None) if not isinstance(item, dict) else item.get("price")
        try:
            return float(val or 0)
        except (TypeError, ValueError):
            return 0.0

    if sort == "price_asc":
        filtered.sort(key=get_price)
    elif sort == "price_desc":
        filtered.sort(key=get_price, reverse=True)

    return filtered


def _get_product_by_slug(slug):
    if not slug or not SLUG_RE.match(slug):
        return None
    return firestore_db.get_product_by_slug(slug)


def _slugify(text):
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug or "product"


def _unique_product_slug(title):
    base = _slugify(title)
    slug = base
    n = 2
    while firestore_db.get_product_by_slug(slug):
        slug = f"{base}-{n}"
        n += 1
    return slug


def _detect_file_format(url_or_name):
    if not url_or_name:
        return None
    path = urlparse(url_or_name).path if "://" in url_or_name else url_or_name
    ext = os.path.splitext(path)[1].lstrip(".").upper()
    return ext or None


def _is_http_url(url):
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _is_public_http_url(url):
    if not _is_http_url(url):
        return False
    hostname = urlparse(url).hostname
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return False
    return True


def _human_file_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return None


def _detect_file_size(url):
    if not url or not _is_public_http_url(url):
        return None
    try:
        resp = requests.head(url, allow_redirects=False, timeout=5)
        length = resp.headers.get("Content-Length")
        return _human_file_size(int(length)) if length else None
    except (requests.RequestException, ValueError):
        return None


def _save_private_asset(file_storage, slug):
    if not file_storage or not file_storage.filename:
        return None, None
    safe_name = secure_filename(file_storage.filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_ASSET_EXTS:
        return None, None
    private_dir = os.path.join(app.root_path, "private_downloads")
    os.makedirs(private_dir, exist_ok=True)
    stored_name = f"{slug}-{secrets.token_hex(6)}{ext}"
    full_path = os.path.join(private_dir, stored_name)
    file_storage.save(full_path)
    size_str = _human_file_size(os.path.getsize(full_path))
    return stored_name, size_str


def _save_kyb_document(file_storage, email):
    if not file_storage or not file_storage.filename:
        return None
    safe_name = secure_filename(file_storage.filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_KYB_EXTS:
        return None
    kyb_dir = os.path.join(app.root_path, "private_downloads", "kyb")
    os.makedirs(kyb_dir, exist_ok=True)
    stored_name = f"{secure_filename(email)}-{secrets.token_hex(6)}{ext}"
    file_storage.save(os.path.join(kyb_dir, stored_name))
    return stored_name


def _save_cover_image(file_storage, slug):
    if not file_storage or not file_storage.filename:
        return None
    safe_name = secure_filename(file_storage.filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        return None

    if CLOUDINARY_CONFIGURED:
        try:
            result = cloudinary.uploader.upload(
                file_storage,
                folder="neyzaj/covers",
                public_id=f"{slug}-{secrets.token_hex(6)}",
            )
            return result["secure_url"]
        except Exception as exc:
            app.logger.error("Cloudinary upload failed for %s: %s", slug, exc)
            return None

    upload_dir = os.path.join(app.root_path, "images", "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    stored_name = f"{slug}-{secrets.token_hex(6)}{ext}"
    file_storage.save(os.path.join(upload_dir, stored_name))
    return url_for("serve_image", filename=f"uploads/{stored_name}")


MIN_PRODUCT_IMAGES = 6
MIN_PRODUCT_IMAGES_DIGITAL = 2


def _min_product_images(fulfillment_type):
    return MIN_PRODUCT_IMAGES_DIGITAL if fulfillment_type == "digital" else MIN_PRODUCT_IMAGES


def _save_product_images(file_storages, slug):
    """Uploads each selected photo and returns the list of URLs that succeeded."""
    urls = []
    for file_storage in file_storages:
        if not file_storage or not file_storage.filename:
            continue
        url = _save_cover_image(file_storage, slug)
        if url:
            urls.append(url)
    return urls


def _cart_count():
    return sum(session.get("cart", {}).values())


def _wants_json():
    return request.headers.get("X-Requested-With") == "fetch"


def _notification_recipients():
    return [session["user_email"]] if session.get("user_email") else []


def _admin_notification_recipients(admin_data):
    return [admin_data["email"], "__admin__"] if admin_data else []


def _redirect_back(fallback_endpoint):
    target = None
    if request.referrer:
        parsed = urlparse(request.referrer)
        if parsed.netloc == request.host:
            target = _safe_next_url(parsed.path)
    return redirect(target or url_for(fallback_endpoint))


@app.context_processor
def _inject_globals():
    admin_data = _get_admin_session() if request.path.startswith("/admin") else None

    if admin_data:
        notifications = firestore_db.get_notifications_for_recipients(_admin_notification_recipients(admin_data))
    elif session.get("user_email"):
        notifications = firestore_db.get_notifications_for_recipients(_notification_recipients())
    else:
        notifications = []
    unread_notifications_count = sum(1 for n in notifications if not n.get("read"))

    return {
        "cart_count": _cart_count(),
        "csrf_token": _get_csrf_token,
        "csp_nonce": _get_csp_nonce,
        "currencies": CURRENCIES,
        "current_admin": admin_data,
        "notifications": notifications,
        "unread_notifications_count": unread_notifications_count,
    }


@app.route("/")
def index():
    return render_template("index.html", products=firestore_db.get_approved_products())


@app.route("/about")
def about():
    return render_template(
        "about.html",
        page_title="About | NEYZAJ GLOBAL",
        meta_desc="NEYZAJ GLOBAL is a hybrid marketplace for digital downloads and physical products—offering instant downloads for digital goods and tracked delivery for physical items.",
    )


@app.route("/marketplace")
def marketplace():
    products = _filter_and_sort_products(
        firestore_db.get_approved_products(),
        q=request.args.get("q", ""),
        category=request.args.get("category", "all"),
        fulfillment=request.args.get("type", "all"),
        sort=request.args.get("sort", "newest"),
    )
    return render_template(
        "marketplace.html",
        page_title="Marketplace | NEYZAJ GLOBAL",
        meta_desc="Browse reviewed digital and physical products on NEYZAJ GLOBAL.",
        products=products,
    )


@app.route("/product/<slug>")
def product(slug):
    item = _get_product_by_slug(slug)
    if not item:
        abort(404)

    item_slug = item.get("slug") if isinstance(item, dict) else getattr(item, "slug", None)
    related = [
        p for p in firestore_db.get_approved_products()
        if (p.get("slug") if isinstance(p, dict) else getattr(p, "slug", None)) != item_slug
    ][:4]

    title = item.get("title") if isinstance(item, dict) else getattr(item, "title", "Product")
    return render_template(
        "product.html",
        page_title=f"{title} | NEYZAJ GLOBAL",
        product=item,
        related_products=related,
    )


@app.post("/rfq/submit")
def submit_rfq():
    slug = (request.form.get("slug") or "").strip()
    if not session.get("user_email"):
        return redirect(url_for("login", next=url_for("product", slug=slug)))

    product_item = _get_product_by_slug(slug)
    if not product_item or (product_item.get("fulfillment_type") or "").lower() != "physical":
        abort(404)

    try:
        quantity = max(1, int(request.form.get("quantity") or 1))
    except (TypeError, ValueError):
        quantity = 1
    notes = (request.form.get("notes") or "").strip()[:1000]

    seller_email = product_item.get("seller_email")
    firestore_db.create_rfq(
        product_slug=slug,
        product_title=product_item.get("title"),
        seller_email=seller_email,
        buyer_email=session["user_email"],
        quantity=quantity,
        notes=notes,
    )
    if seller_email:
        firestore_db.create_notification(
            seller_email, "rfq_received",
            f"New bulk quote request for '{product_item.get('title')}' (qty {quantity}).",
            link=url_for("seller_dashboard"),
        )
    flash("Your bulk quote request has been sent to the seller.", "success")
    return redirect(url_for("product", slug=slug))


@app.post("/seller/rfq/<rfq_id>/respond")
def seller_respond_rfq(rfq_id):
    guard = _require_seller()
    if guard:
        return guard

    try:
        quoted_price = float(request.form.get("quoted_price") or "")
    except (TypeError, ValueError):
        quoted_price = None
    message = (request.form.get("message") or "").strip()[:1000]

    if quoted_price is None or quoted_price <= 0:
        flash("Please enter a valid quoted price greater than 0.", "error")
        return redirect(url_for("seller_dashboard"))
    if len(message) < 2:
        flash("Please include a short message with your quote.", "error")
        return redirect(url_for("seller_dashboard"))

    updated = firestore_db.respond_to_rfq(rfq_id, session["user_email"], quoted_price, message)
    if not updated:
        abort(404)

    seller = firestore_db.get_user(session["user_email"]) or {}
    currency = seller.get("currency") or DEFAULT_CURRENCY
    if currency not in CURRENCIES:
        currency = DEFAULT_CURRENCY
    symbol = CURRENCIES[currency]["symbol"]

    firestore_db.create_notification(
        updated["buyer_email"], "rfq_quoted",
        f"You received a quote for '{updated.get('product_title') or updated.get('product_slug')}': "
        f"{symbol}{quoted_price:,.2f} - {message}",
        link=url_for("product", slug=updated.get("product_slug")),
    )
    flash("Quote sent to the buyer.", "success")
    return redirect(url_for("seller_dashboard"))


@app.post("/seller/rfq/<rfq_id>/close")
def seller_close_rfq(rfq_id):
    guard = _require_seller()
    if guard:
        return guard

    updated = firestore_db.close_rfq(rfq_id, session["user_email"])
    if not updated:
        abort(404)
    flash("RFQ closed.", "success")
    return redirect(url_for("seller_dashboard"))


@app.post("/cart/add")
def add_to_cart():
    slug = (request.form.get("slug") or "").strip()
    item = _get_product_by_slug(slug)
    if not item:
        abort(404)

    fulfillment = ((item.get("fulfillment_type") if isinstance(item, dict) else getattr(item, "fulfillment_type", "digital")) or "digital").lower()
    if fulfillment == "digital":
        qty = 1
    else:
        try:
            qty = max(1, int(request.form.get("quantity", 1)))
        except (TypeError, ValueError):
            qty = 1

    cart = session.get("cart", {})
    cart[slug] = cart.get(slug, 0) + qty
    session["cart"] = cart
    session.modified = True

    if _wants_json():
        return jsonify(ok=True, cart_count=_cart_count())
    return redirect(request.referrer or url_for("product", slug=slug))


def _resolve_cart():
    cart_data = session.get("cart", {})
    items = []
    subtotal = 0.0
    valid_cart = {}
    currencies_seen = set()

    for slug, qty in cart_data.items():
        product_item = _get_product_by_slug(slug)
        if not product_item:
            continue
        valid_cart[slug] = qty
        price = product_item.get("price") if isinstance(product_item, dict) else getattr(product_item, "price", 0)
        try:
            price = float(price or 0)
        except (TypeError, ValueError):
            price = 0.0
        line_total = price * qty
        subtotal += line_total
        currencies_seen.add(product_item.get("currency") if isinstance(product_item, dict) else getattr(product_item, "currency", None) or DEFAULT_CURRENCY)
        items.append({"product": product_item, "qty": qty, "line_total": line_total})

    if valid_cart != cart_data:
        session["cart"] = valid_cart
        session.modified = True

    first_symbol = (items[0]["product"].get("currency_symbol") if items and isinstance(items[0]["product"], dict) else None) or "$"
    mixed_currencies = len(currencies_seen) > 1

    return items, subtotal, first_symbol, mixed_currencies


@app.route("/cart")
def cart():
    items, subtotal, currency_symbol, mixed_currencies = _resolve_cart()
    return render_template(
        "cart.html",
        page_title="Your Cart | NEYZAJ GLOBAL",
        items=items,
        subtotal=subtotal,
        currency_symbol=currency_symbol,
        mixed_currencies=mixed_currencies,
    )


@app.post("/cart/remove")
def remove_from_cart():
    slug = (request.form.get("slug") or "").strip()
    cart = session.get("cart", {})
    if slug in cart:
        del cart[slug]
        session["cart"] = cart
        session.modified = True

    if _wants_json():
        return jsonify(ok=True, cart_count=_cart_count())
    return redirect(url_for("cart"))


@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    if not session.get("user_email"):
        return redirect(url_for("login", next="/checkout"))

    items, subtotal, currency_symbol, mixed_currencies = _resolve_cart()
    if not items:
        flash("Your cart is empty.", "error")
        return redirect(url_for("cart"))

    def _fulfillment(p):
        return ((p.get("fulfillment_type") if isinstance(p, dict) else getattr(p, "fulfillment_type", "digital")) or "digital").lower()

    needs_shipping = any(_fulfillment(row["product"]) == "physical" for row in items)

    error = None
    shipping = {
        "full_name": "",
        "address": "",
        "city": "",
        "country": "",
        "postal_code": "",
    }
    payment_method = "mobile_money"
    phone_number = ""

    if request.method == "POST":
        payment_method = request.form.get("payment_method") or "mobile_money"
        phone_number = (request.form.get("phone_number") or "").strip()

        if needs_shipping:
            shipping = {
                "full_name": (request.form.get("full_name") or "").strip(),
                "address": (request.form.get("address") or "").strip(),
                "city": (request.form.get("city") or "").strip(),
                "country": (request.form.get("country") or "").strip(),
                "postal_code": (request.form.get("postal_code") or "").strip(),
            }
            if not all(shipping.values()):
                error = "Please fill in all shipping fields for physical items."

        if not error and clickpesa.is_configured() and payment_method == "mobile_money":
            if not re.match(r"^2\d{11}$", phone_number):
                error = "Please enter a valid mobile money number, e.g. 255712345678."

        if not error:
            buyer_email = session["user_email"].strip().lower()
            order_id = None
            try:
                if hasattr(firestore_db, "create_order_transactional"):
                    order_id = firestore_db.create_order_transactional(
                        user_email=buyer_email,
                        items=items,
                        shipping=shipping if needs_shipping else None,
                    )
                else:
                    for row in items:
                        p = row["product"]
                        seller_email = ((p.get("seller_email") if isinstance(p, dict) else getattr(p, "seller_email", "")) or "").strip().lower()
                        if seller_email and seller_email == buyer_email:
                            raise ValueError("Self-purchase is not allowed.")
                    firestore_db.create_order(
                        user_email=buyer_email,
                        items=items,
                        subtotal=subtotal,
                        shipping=shipping if needs_shipping else None,
                    )
            except ValueError as exc:
                msg = str(exc)
                if "Self-purchase" in msg:
                    flash("Hujaweza kununua bidhaa zako mwenyewe. Ondoa bidhaa zako kwenye cart ili kuendelea.", "error")
                else:
                    flash(msg or "Unable to complete checkout.", "error")
                return redirect(url_for("cart"))

            notified_sellers = set()
            for row in items:
                p = row["product"]
                seller_email = ((p.get("seller_email") if isinstance(p, dict) else getattr(p, "seller_email", "")) or "").strip().lower()
                if not seller_email or seller_email in notified_sellers:
                    continue
                notified_sellers.add(seller_email)
                title = (p.get("title") if isinstance(p, dict) else getattr(p, "title", "")) or "a product"
                firestore_db.create_notification(
                    seller_email, "new_order", f"New order received for '{title}'.", link=url_for("seller_dashboard")
                )

            session["cart"] = {}
            session.modified = True

            if not order_id:
                flash("Order created! Complete payment to unlock fulfillment.", "success")
                return redirect(url_for("my_orders"))

            if not clickpesa.is_configured():
                return redirect(url_for("mock_gateway_pay", order_id=order_id))

            order = firestore_db.get_order_by_id(order_id)
            decimals = firestore_db.CURRENCY_DECIMALS.get((order.get("currency") or "USD").upper(), 2)
            amount = order["total_minor"] if decimals == 0 else round(order["total_minor"] / 100, 2)

            try:
                if payment_method == "card":
                    link = clickpesa.create_checkout_link(
                        order_reference=order_id,
                        amount=amount,
                        currency=order["currency"],
                        customer_name=session.get("user_name") or buyer_email,
                        customer_email=buyer_email,
                        customer_phone=phone_number or "255700000000",
                        description=f"NEYZAJ GLOBAL order {order_id}",
                    )
                    return redirect(link)
                else:
                    clickpesa.initiate_ussd_push(
                        order_reference=order_id,
                        amount=amount,
                        currency=order["currency"],
                        phone_number=phone_number,
                    )
                    return redirect(url_for("order_pay", order_id=order_id))
            except clickpesa.ClickPesaError as exc:
                app.logger.error("ClickPesa payment initiation failed for order %s: %s", order_id, exc)
                flash("We couldn't start the payment. Your order was saved - you can retry payment from My Orders.", "error")
                return redirect(url_for("my_orders"))

    return render_template(
        "checkout.html",
        page_title="Checkout | NEYZAJ GLOBAL",
        items=items,
        subtotal=subtotal,
        currency_symbol=currency_symbol,
        mixed_currencies=mixed_currencies,
        needs_shipping=needs_shipping,
        shipping=shipping,
        error=error,
        payment_method=payment_method,
        phone_number=phone_number,
        clickpesa_configured=clickpesa.is_configured(),
    )


@app.route("/mock-gateway/pay/<order_id>")
def mock_gateway_pay(order_id):
    """Sandbox stand-in for a real payment gateway, used only while ClickPesa
    isn't configured (see checkout()) - lets the full order lifecycle be
    tested end-to-end without processing real money."""
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    order = firestore_db.get_order_by_id(order_id)
    if not order or order.get("user_email") != session["user_email"].strip().lower():
        abort(404)
    if (order.get("payment_status") or "pending_payment") == "paid":
        return redirect(url_for("my_orders"))

    return render_template(
        "mock_gateway.html",
        page_title="Sandbox Payment | NEYZAJ GLOBAL",
        order=order,
        order_id=order_id,
    )


@app.post("/mock-gateway/pay/<order_id>/confirm")
def mock_gateway_confirm(order_id):
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    order = firestore_db.get_order_by_id(order_id)
    if not order or order.get("user_email") != session["user_email"].strip().lower():
        abort(404)
    if (order.get("payment_status") or "pending_payment") == "paid":
        return redirect(url_for("my_orders"))

    outcome = (request.form.get("outcome") or "").strip().lower()
    if outcome not in ("success", "decline"):
        abort(400)

    if outcome == "success":
        updated = firestore_db.mark_order_paid(order_id)
        if updated:
            firestore_db.create_notification(
                order["user_email"], "order_paid", "Payment received - your order is on its way.", link=url_for("my_orders")
            )
            notified_sellers = set()
            for item in order.get("items", []):
                seller_email = item.get("seller_email")
                if seller_email and seller_email not in notified_sellers:
                    notified_sellers.add(seller_email)
                    firestore_db.create_notification(
                        seller_email, "order_paid", f"Order {order_id} is paid - please fulfill it.", link=url_for("seller_dashboard")
                    )
        flash("Payment successful (sandbox) - your order is confirmed.", "success")
    else:
        firestore_db.mark_order_payment_failed(order_id, reason="sandbox_decline")
        flash("Payment declined (sandbox). You can retry from My Orders.", "error")

    return redirect(url_for("my_orders"))


@app.route("/orders")
def my_orders():
    if not session.get("user_email"):
        return redirect(url_for("login", next="/orders"))

    orders = firestore_db.get_orders_by_buyer(session["user_email"])
    slugs = {item.get("slug") for order in orders for item in order.get("items", []) if item.get("slug")}
    products_by_slug = firestore_db.get_products_by_slugs(slugs)
    for order in orders:
        order["currency"] = order.get("currency") or "USD"
        is_paid = (order.get("payment_status") or "pending_payment") == "paid"
        for item in order.get("items", []):
            product = products_by_slug.get(item.get("slug")) or {}
            item["fulfillment_type"] = (product.get("fulfillment_type") or "digital").lower()
            item["currency"] = item.get("currency") or order["currency"]
            if "line_total_minor" in item:
                decimals = firestore_db.CURRENCY_DECIMALS.get(item["currency"].upper(), 2)
                item["line_total"] = (item.get("line_total_minor") or 0) / (10 ** decimals)
            if item["fulfillment_type"] == "digital" and is_paid:
                if product.get("storage_key"):
                    item["download_url"] = url_for("download_product", slug=item.get("slug"))
                    item["download_external"] = False
                elif product.get("file_url"):
                    item["download_url"] = product["file_url"]
                    item["download_external"] = True

    return render_template(
        "my_orders.html",
        page_title="My Orders | NEYZAJ GLOBAL",
        orders=orders,
        clickpesa_configured=clickpesa.is_configured(),
        mock_payments=not clickpesa.is_configured(),
    )


@app.route("/orders/<order_id>/pay")
def order_pay(order_id):
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    order = firestore_db.get_order_by_id(order_id)
    if not order or order.get("user_email") != session["user_email"].strip().lower():
        abort(404)

    return render_template(
        "order_pay.html",
        page_title="Complete Payment | NEYZAJ GLOBAL",
        order=order,
        order_id=order_id,
    )


@app.route("/orders/<order_id>/payment-status")
def order_payment_status(order_id):
    if not session.get("user_email"):
        abort(401)

    order = firestore_db.get_order_by_id(order_id)
    if not order or order.get("user_email") != session["user_email"].strip().lower():
        abort(404)

    return jsonify({"payment_status": order.get("payment_status") or "pending_payment"})


@app.route("/orders/<order_id>/retry-payment", methods=["POST"])
def order_retry_payment(order_id):
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    order = firestore_db.get_order_by_id(order_id)
    if not order or order.get("user_email") != session["user_email"].strip().lower():
        abort(404)
    if (order.get("payment_status") or "") == "paid":
        return redirect(url_for("my_orders"))

    phone_number = (request.form.get("phone_number") or "").strip()
    if not re.match(r"^2\d{11}$", phone_number):
        flash("Please enter a valid mobile money number, e.g. 255712345678.", "error")
        return redirect(url_for("order_pay", order_id=order_id))

    decimals = firestore_db.CURRENCY_DECIMALS.get((order.get("currency") or "USD").upper(), 2)
    amount = order["total_minor"] if decimals == 0 else round(order["total_minor"] / 100, 2)
    try:
        clickpesa.initiate_ussd_push(
            order_reference=order_id,
            amount=amount,
            currency=order["currency"],
            phone_number=phone_number,
        )
        flash("Payment request sent - check your phone for the PIN prompt.", "success")
    except clickpesa.ClickPesaError as exc:
        app.logger.error("ClickPesa payment retry failed for order %s: %s", order_id, exc)
        flash("We couldn't start the payment. Please try again in a moment.", "error")
    return redirect(url_for("order_pay", order_id=order_id))


@app.route("/webhooks/clickpesa", methods=["POST"])
def clickpesa_webhook():
    payload = request.get_json(silent=True) or {}
    event = payload.get("event") or ""
    data = payload.get("data") or {}
    order_reference = data.get("orderReference")

    if not order_reference:
        return jsonify({"ignored": True}), 200

    # Never trust the webhook body alone - reconcile with ClickPesa directly
    # before mutating any order. A forged POST here can at most trigger an
    # extra read-only lookup against ClickPesa's API.
    try:
        confirmed_status = clickpesa.get_payment_status(order_reference)
    except clickpesa.ClickPesaError as exc:
        app.logger.error("ClickPesa webhook reconciliation failed for %s: %s", order_reference, exc)
        return jsonify({"error": "reconciliation_failed"}), 502

    order = firestore_db.get_order_by_id(order_reference)
    if not order:
        return jsonify({"ignored": True}), 200

    if confirmed_status in ("SUCCESS", "SETTLED"):
        updated = firestore_db.mark_order_paid(order_reference)
        if updated:
            firestore_db.create_notification(
                order["user_email"], "order_paid", "Payment received - your order is on its way.", link=url_for("my_orders")
            )
            for item in order.get("items", []):
                seller_email = item.get("seller_email")
                if seller_email:
                    firestore_db.create_notification(
                        seller_email, "order_paid", f"Order {order_reference} is paid - please fulfill it.", link=url_for("seller_dashboard")
                    )
    elif confirmed_status == "FAILED":
        firestore_db.mark_order_payment_failed(order_reference, reason=event or "payment_failed")

    return jsonify({"ok": True}), 200


def _post_login_redirect(next_url, role):
    if next_url:
        return redirect(next_url)
    if role == "seller":
        return redirect(url_for("seller_dashboard"))
    return redirect(url_for("marketplace"))


def _client_ip():
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or "unknown"


_redis_url = os.environ.get("REDIS_URL")
_limiter_storage_uri = "memory://"
if _redis_url:
    try:
        import redis as _redis_lib
        _redis_lib.from_url(_redis_url, socket_connect_timeout=2).ping()
        _limiter_storage_uri = _redis_url
    except Exception as exc:
        app.logger.warning(
            "REDIS_URL is set but unreachable (%s) - falling back to in-memory rate limiting. "
            "Limits will not be shared across worker processes.", exc
        )

limiter = Limiter(key_func=_client_ip, app=app, default_limits=[], storage_uri=_limiter_storage_uri)


def _parse_user_agent(ua):
    ua_l = (ua or "").lower()

    if "edg/" in ua_l:
        browser = "Edge"
    elif "opr/" in ua_l or "opera" in ua_l:
        browser = "Opera"
    elif "chrome" in ua_l and "chromium" not in ua_l:
        browser = "Chrome"
    elif "firefox" in ua_l:
        browser = "Firefox"
    elif "safari" in ua_l and "chrome" not in ua_l:
        browser = "Safari"
    else:
        browser = "Unknown"

    if "windows" in ua_l:
        os_name = "Windows"
    elif "android" in ua_l:
        os_name = "Android"
    elif "iphone" in ua_l or "ipad" in ua_l or "ios" in ua_l:
        os_name = "iOS"
    elif "mac os" in ua_l or "macintosh" in ua_l:
        os_name = "macOS"
    elif "linux" in ua_l:
        os_name = "Linux"
    else:
        os_name = "Unknown"

    return browser, os_name


def _start_user_session(email, name, role, remember=False):
    session.clear()
    sid = secrets.token_urlsafe(24)
    browser, os_name = _parse_user_agent(request.headers.get("User-Agent"))
    firestore_db.create_session(
        sid,
        user_email=email,
        user_name=name,
        role=role,
        ip_address=_client_ip(),
        user_agent=request.headers.get("User-Agent", ""),
        browser=browser,
        os_name=os_name,
    )
    session["user_email"] = email
    session["user_name"] = name
    session["user_role"] = role
    session["sid"] = sid
    session.permanent = bool(remember)


RESEND_API_URL = "https://api.resend.com/emails"


def _send_password_reset_email(to_email, name, reset_url):
    api_key = os.environ.get("RESEND_API_KEY")
    if not api_key:
        app.logger.warning("RESEND_API_KEY not configured - password reset link for %s: %s", to_email, reset_url)
        return

    subject = "Reset your NEYZAJ GLOBAL password"
    body = (
        f"Hi {name},\n\n"
        "We received a request to reset the password for your NEYZAJ GLOBAL account.\n"
        f"This link expires in {firestore_db.PASSWORD_RESET_TTL_MINUTES} minutes:\n\n"
        f"{reset_url}\n\n"
        "If you didn't request this, you can safely ignore this email - your password will stay the same.\n\n"
        "- NEYZAJ GLOBAL"
    )
    from_address = os.environ.get("RESEND_FROM_EMAIL") or "onboarding@resend.dev"

    try:
        resp = requests.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={"from": from_address, "to": [to_email], "subject": subject, "text": body},
            timeout=10,
        )
        if resp.status_code >= 400:
            app.logger.error("Resend API error sending to %s: %s %s", to_email, resp.status_code, resp.text)
    except requests.RequestException as exc:
        app.logger.error("Failed to send password reset email to %s: %s", to_email, exc)


def _send_contact_email(name, from_email, subject, message):
    api_key = os.environ.get("RESEND_API_KEY")
    support_email = firestore_db.get_settings().get("support_email") or "support@neyzajglobal.com"
    if not api_key:
        app.logger.warning("RESEND_API_KEY not configured - contact message from %s <%s>: %s", name, from_email, message)
        return

    from_address = os.environ.get("RESEND_FROM_EMAIL") or "onboarding@resend.dev"
    body = f"From: {name} <{from_email}>\n\n{message}"

    try:
        resp = requests.post(
            RESEND_API_URL,
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "from": from_address,
                "to": [support_email],
                "reply_to": from_email,
                "subject": f"[Contact] {subject}",
                "text": body,
            },
            timeout=10,
        )
        if resp.status_code >= 400:
            app.logger.error("Resend API error sending contact message: %s %s", resp.status_code, resp.text)
    except requests.RequestException as exc:
        app.logger.error("Failed to send contact message from %s: %s", from_email, exc)


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute; 50 per hour")
def login():
    next_url = _safe_next_url(request.values.get("next"))
    error = None

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        lockout_minutes = EMAIL_RE.match(email) and firestore_db.get_login_lockout_minutes_remaining(email)

        if not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif not password:
            error = "Please enter your password."
        elif lockout_minutes:
            error = f"Too many failed attempts. Try again in {lockout_minutes} minute(s)."
        else:
            user = firestore_db.get_user(email)
            if not user or not check_password_hash(user.get("password", ""), password):
                if firestore_db.record_failed_login(email):
                    firestore_db.create_notification(
                        "__admin__", "login_lockout",
                        f"Repeated failed login attempts for {email} - account temporarily locked.",
                        link=url_for("admin_users"),
                    )
                error = "Invalid email or password."
            elif user.get("suspended"):
                error = "This account has been suspended. Contact support for help."
            else:
                firestore_db.clear_login_attempts(email)
                role = _resolve_user_role(email, user.get("role"))
                _start_user_session(email, user.get("name", email), role, remember=request.form.get("remember"))
                flash(f"Welcome back, {user.get('name', email)}!", "success")
                return _post_login_redirect(next_url, role)

    return render_template(
        "auth.html",
        mode="login",
        error=error,
        page_title="Log in | NEYZAJ GLOBAL",
    )


@app.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute; 20 per hour")
def register():
    next_url = _safe_next_url(request.values.get("next"))
    requested_role = (request.values.get("role") or "").strip().lower()

    if session.get("user_email"):
        if requested_role == "seller" and session.get("user_role") != "seller":
            firestore_db.update_user_role(session["user_email"], "seller", default_currency=DEFAULT_CURRENCY)
            session["user_role"] = "seller"
            firestore_db.update_session_role(session.get("sid"), "seller")
            flash("You're all set up as a seller!", "success")
        return _post_login_redirect(next_url, session.get("user_role", "buyer"))

    error = None

    if request.method == "POST":
        role = (request.form.get("role") or "buyer").strip().lower()
        if role not in ("buyer", "seller"):
            role = "buyer"
        currency = (request.form.get("currency") or DEFAULT_CURRENCY).strip().upper()
        if currency not in CURRENCIES:
            currency = DEFAULT_CURRENCY
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        if len(name) < 2:
            error = "Please enter your name or store name."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(password) < 8:
            error = "Password must be at least 8 characters long."
        elif password != confirm:
            error = "Passwords do not match."
        elif firestore_db.get_user(email):
            error = "An account with that email already exists. Try logging in."
        else:
            firestore_db.create_user(email, name, role, generate_password_hash(password), currency=currency)
            _start_user_session(email, name, role)
            flash(f"Account created! Welcome, {name}.", "success")
            return _post_login_redirect(next_url, role)

    return render_template(
        "auth.html",
        mode="register",
        error=error,
        page_title="Create account | NEYZAJ GLOBAL",
    )


@app.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("5 per minute; 20 per hour")
def forgot_password():
    if session.get("user_email"):
        return redirect(url_for("index"))

    error = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        if not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        else:
            user = firestore_db.get_user(email)
            if user and not user.get("suspended"):
                token = firestore_db.create_password_reset(email)
                reset_url = url_for("reset_password", token=token, _external=True)
                _send_password_reset_email(email, user.get("name", email), reset_url)
            flash( "Success, Password reset link has been sent to your email")
            return redirect(url_for("login"))

    return render_template(
        "forgot_password.html",
        page_title="Forgot password | NEYZAJ GLOBAL",
        error=error,
    )


@app.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    reset_record = firestore_db.get_valid_password_reset(token)
    if not reset_record:
        return render_template(
            "reset_password.html",
            page_title="Reset password | NEYZAJ GLOBAL",
            invalid=True,
            error=None,
        )

    error = None
    if request.method == "POST":
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        if len(password) < 8:
            error = "Password must be at least 8 characters long."
        elif password != confirm:
            error = "Passwords do not match."
        else:
            email = reset_record["email"]
            firestore_db.update_user_password(email, generate_password_hash(password))
            firestore_db.consume_password_reset(token)
            firestore_db.revoke_sessions_for_user(email)
            flash("Password updated. Please log in with your new password.", "success")
            return redirect(url_for("login"))

    return render_template(
        "reset_password.html",
        page_title="Reset password | NEYZAJ GLOBAL",
        invalid=False,
        error=error,
    )


@app.route("/logout")
def logout():
    firestore_db.revoke_session(session.get("sid"))
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.post("/notifications/<notification_id>/read")
def notification_mark_read(notification_id):
    if not session.get("user_email"):
        abort(403)
    data = firestore_db.mark_notification_read(notification_id, _notification_recipients())
    if data and data.get("link"):
        return redirect(data["link"])
    return _redirect_back("index")


@app.post("/notifications/mark-all-read")
def notifications_mark_all_read():
    if not session.get("user_email"):
        abort(403)
    firestore_db.mark_all_notifications_read(_notification_recipients())
    return _redirect_back("index")


@app.route("/account", methods=["GET", "POST"])
def account_profile():
    if not session.get("user_email"):
        return redirect(url_for("login", next="/account"))

    user = firestore_db.get_user(session["user_email"])

    name_error = None
    password_error = None

    if request.method == "POST":
        form_type = request.form.get("form_type")

        if form_type == "profile":
            name = (request.form.get("name") or "").strip()
            if len(name) < 2:
                name_error = "Please enter your name or store name."
            else:
                firestore_db.update_user_name(session["user_email"], name)
                session["user_name"] = name
                flash("Profile updated.", "success")
                return redirect(url_for("account_profile"))

        elif form_type == "password":
            current_password = request.form.get("current_password") or ""
            new_password = request.form.get("new_password") or ""
            confirm_password = request.form.get("confirm_password") or ""
            if not check_password_hash(user.get("password", ""), current_password):
                password_error = "Current password is incorrect."
            elif len(new_password) < 8:
                password_error = "New password must be at least 8 characters long."
            elif new_password != confirm_password:
                password_error = "New passwords do not match."
            else:
                firestore_db.update_user_password(session["user_email"], generate_password_hash(new_password))
                firestore_db.revoke_sessions_for_user(session["user_email"], except_session_id=session.get("sid"))
                flash("Password updated. Your other devices have been logged out.", "success")
                return redirect(url_for("account_profile"))

    return render_template(
        "account_profile.html",
        page_title="My Profile | NEYZAJ GLOBAL",
        user=user,
        name_error=name_error,
        password_error=password_error,
    )


def _require_seller():
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    if session.get("user_role") != "seller":
        return redirect(url_for("register", role="seller", next=request.path))
    return None


@app.route("/seller/dashboard")
def seller_dashboard():
    guard = _require_seller()
    if guard:
        return guard

    seller_email = session["user_email"]
    products = firestore_db.get_products_by_seller(seller_email)

    live_count = 0
    pending_count = 0
    archived_count = 0
    rejected_count = 0
    for p in products:
        st = (p.get("status") or ("approved" if p.get("approved") else "pending")).lower()
        if st == "approved":
            live_count += 1
        elif st == "archived":
            archived_count += 1
        elif st == "rejected":
            rejected_count += 1
        else:
            pending_count += 1

    seller = firestore_db.get_user(seller_email) or {}
    currency = seller.get("currency") or DEFAULT_CURRENCY
    if currency not in CURRENCIES:
        currency = DEFAULT_CURRENCY
    tier = (seller.get("seller_tier") or "starter").lower()
    listing_limit = TIER_LISTING_LIMITS.get(tier, 25)

    sales = firestore_db.get_seller_sales(seller_email)
    sales_by_day = firestore_db.get_seller_sales_by_day(seller_email, days=14)
    sub_orders = firestore_db.get_sub_orders_by_seller(seller_email) if hasattr(firestore_db, "get_sub_orders_by_seller") else []
    ledger = firestore_db.get_seller_ledger_summary(seller_email, currency=currency) if hasattr(firestore_db, "get_seller_ledger_summary") else {}
    rfqs = firestore_db.get_rfqs_by_seller(seller_email) if hasattr(firestore_db, "get_rfqs_by_seller") else []

    return render_template(
        "seller_dashboard.html",
        page_title="Seller dashboard | NEYZAJ GLOBAL",
        seller=seller,
        products=products,
        live_count=live_count,
        pending_count=pending_count,
        archived_count=archived_count,
        rejected_count=rejected_count,
        listing_limit=listing_limit,
        current_currency=currency,
        currency_symbol=CURRENCIES[currency]["symbol"],
        sales=sales,
        sales_by_day=sales_by_day,
        sub_orders=sub_orders,
        ledger=ledger,
        rfqs=rfqs,
    )


@app.post("/seller/currency")
def update_seller_currency():
    guard = _require_seller()
    if guard:
        return guard

    currency = (request.form.get("currency") or "").strip().upper()
    if currency not in CURRENCIES:
        flash("Please choose a valid currency.", "error")
    else:
        firestore_db.update_user_currency(session["user_email"], currency)
        flash("Store currency updated. New listings will use this currency.", "success")
    return redirect(url_for("seller_dashboard"))


@app.route("/seller/kyb", methods=["GET", "POST"])
def seller_kyb():
    guard = _require_seller()
    if guard:
        return guard

    user = firestore_db.get_user(session["user_email"]) or {}
    error = None

    if request.method == "POST":
        business_name = (request.form.get("business_name") or "").strip()
        registration_number = (request.form.get("registration_number") or "").strip()
        country = (request.form.get("country") or "").strip()
        doc_file = request.files.get("kyb_document")

        if len(business_name) < 2:
            error = "Please enter your registered business name."
        elif not registration_number:
            error = "Please enter your business registration or tax ID number."
        elif not country:
            error = "Please enter your country."
        else:
            doc_key = user.get("kyb_doc_key")
            if doc_file and doc_file.filename:
                saved_key = _save_kyb_document(doc_file, session["user_email"])
                if not saved_key:
                    error = "Document must be a PDF, PNG, or JPG file."
                else:
                    doc_key = saved_key

        if not error:
            firestore_db.submit_kyb(
                session["user_email"], business_name, registration_number, country, doc_key=doc_key
            )
            firestore_db.create_notification(
                "__admin__", "kyb_submitted",
                f"{session['user_email']} submitted business verification details for review.",
                link=url_for("admin_users"),
            )
            flash("Business verification details submitted for review.", "success")
            return redirect(url_for("seller_kyb"))

        user = firestore_db.get_user(session["user_email"]) or {}

    return render_template(
        "seller_kyb.html",
        page_title="Business verification | NEYZAJ GLOBAL",
        user=user,
        error=error,
    )


@app.get("/admin/users/<path:email>/kyb-document")
def admin_download_kyb_document(email):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)

    user = firestore_db.get_user((email or "").strip().lower())
    doc_key = user.get("kyb_doc_key") if user else None
    if not doc_key:
        abort(404)

    kyb_dir = os.path.join(app.root_path, "private_downloads", "kyb")
    return send_from_directory(kyb_dir, doc_key, as_attachment=True)


@app.route("/seller/products/new", methods=["GET", "POST"])
def new_product():
    guard = _require_seller()
    if guard:
        return guard

    seller_email = session["user_email"]
    seller = firestore_db.get_user(seller_email) or {}
    currency = seller.get("currency") or DEFAULT_CURRENCY
    if currency not in CURRENCIES:
        currency = DEFAULT_CURRENCY
    tier = (seller.get("seller_tier") or "starter").lower()
    listing_limit = TIER_LISTING_LIMITS.get(tier, 25)

    categories = firestore_db.get_settings()["categories"]
    error = None
    form = {
        "title": "",
        "description": "",
        "category": categories[0] if categories else "ebooks",
        "fulfillment_type": "digital",
        "price": "",
        "sku": "",
        "file_url": "",
        "asset_version": "v1.0",
        "stock": "",
        "moq": "1",
        "dispatch_zone": "",
        "delivery_note": "",
    }

    if request.method == "POST":
        existing_products = firestore_db.get_products_by_seller(seller_email)
        active_listings = sum(1 for p in existing_products if (p.get("status") or "").lower() != "archived")

        form["title"] = (request.form.get("title") or "").strip()
        form["description"] = (request.form.get("description") or "").strip()
        form["category"] = (request.form.get("category") or "").strip().lower()
        form["fulfillment_type"] = (request.form.get("fulfillment_type") or "").strip().lower()
        form["price"] = (request.form.get("price") or "").strip()
        form["sku"] = (request.form.get("sku") or "").strip()
        form["file_url"] = (request.form.get("file_url") or "").strip()
        form["asset_version"] = (request.form.get("asset_version") or "v1.0").strip()
        form["stock"] = (request.form.get("stock") or "").strip()
        form["moq"] = (request.form.get("moq") or "1").strip()
        form["dispatch_zone"] = (request.form.get("dispatch_zone") or "").strip()
        form["delivery_note"] = form["dispatch_zone"]

        image_files = [f for f in request.files.getlist("product_images") if f and f.filename]
        asset_file = request.files.get("asset_file")

        try:
            price = float(form["price"])
        except (TypeError, ValueError):
            price = None

        if active_listings >= listing_limit:
            error = f"You have reached your {tier} tier listing limit ({listing_limit})."
        elif len(form["title"]) < 3:
            error = "Please enter a product title (at least 3 characters)."
        elif form["category"] not in categories:
            error = "Please choose a valid category."
        elif form["fulfillment_type"] not in ("digital", "physical"):
            error = "Please choose a fulfillment type."
        elif price is None or price <= 0:
            error = "Please enter a valid price greater than 0."
        elif len(image_files) < _min_product_images(form["fulfillment_type"]):
            error = f"Please upload at least {_min_product_images(form['fulfillment_type'])} product photos (you selected {len(image_files)})."
        elif form["fulfillment_type"] == "digital" and not (asset_file and asset_file.filename) and not form["file_url"]:
            error = "Please upload a private deliverable file or provide a valid file link."
        elif form["fulfillment_type"] == "digital" and form["file_url"] and not _is_http_url(form["file_url"]):
            error = "File link must be a valid http:// or https:// URL."
        else:
            slug = _unique_product_slug(form["title"])
            image_urls = _save_product_images(image_files, slug)
            min_images = _min_product_images(form["fulfillment_type"])
            if len(image_urls) < min_images:
                error = (
                    f"Only {len(image_urls)} of {len(image_files)} photos uploaded successfully "
                    f"(need at least {min_images}). Please check the file types (PNG/JPEG/WEBP) and try again."
                )
            else:
                product_data = {
                    "title": form["title"],
                    "description": form["description"],
                    "category": form["category"],
                    "fulfillment_type": form["fulfillment_type"],
                    "price": price,
                    "currency": currency,
                    "currency_symbol": CURRENCIES[currency]["symbol"],
                    "sku": form["sku"] or None,
                    "image_url": image_urls[0],
                    "images": image_urls,
                    "seller_email": seller_email,
                    "seller_name": session.get("user_name", seller_email),
                    "status": "pending",
                    "approved": False,
                }
                if form["fulfillment_type"] == "digital":
                    stored_asset, asset_size = _save_private_asset(asset_file, slug) if asset_file and asset_file.filename else (None, None)
                    if stored_asset:
                        product_data["storage_key"] = stored_asset
                        product_data["asset_version"] = form["asset_version"] or "v1.0"
                        product_data["file_format"] = _detect_file_format(stored_asset)
                        product_data["file_size"] = asset_size
                    else:
                        product_data["file_url"] = form["file_url"]
                        product_data["file_format"] = _detect_file_format(form["file_url"])
                        product_data["file_size"] = _detect_file_size(form["file_url"])
                else:
                    try:
                        product_data["stock"] = int(form["stock"]) if form["stock"] else None
                    except (TypeError, ValueError):
                        product_data["stock"] = None
                    try:
                        product_data["moq"] = max(1, int(form["moq"]))
                    except (TypeError, ValueError):
                        product_data["moq"] = 1
                    product_data["dispatch_zone"] = form["dispatch_zone"] or None
                    product_data["delivery_note"] = form["dispatch_zone"] or None

                firestore_db.create_product(slug, product_data)
                flash("Product submitted! It will appear in the marketplace once reviewed.", "success")
                return redirect(url_for("seller_dashboard"))

    return render_template(
        "seller_new_product.html",
        page_title="Add a product | NEYZAJ GLOBAL",
        current_currency=currency,
        error=error,
        form=form,
        categories=categories,
        min_images_digital=MIN_PRODUCT_IMAGES_DIGITAL,
        min_images_physical=MIN_PRODUCT_IMAGES,
    )


@app.post("/seller/products/<slug>/archive")
def archive_seller_product_route(slug):
    guard = _require_seller()
    if guard:
        return guard
    if not SLUG_RE.match(slug or ""):
        abort(404)

    result = firestore_db.archive_seller_product(slug, session["user_email"])
    if result.get("reason") == "not_found":
        abort(404)
    if result.get("reason") == "forbidden":
        abort(403)
    if result.get("reason") == "active_orders":
        flash("Hujaweza ku-archive bidhaa hii kwa sababu ina oda za physical zinazoendelea.", "error")
        return redirect(url_for("seller_dashboard"))

    flash(f"Product '{slug}' archived and removed from public marketplace.", "success")
    return redirect(url_for("seller_dashboard"))


@app.post("/seller/products/<slug>/restore")
def restore_seller_product_route(slug):
    guard = _require_seller()
    if guard:
        return guard
    if not SLUG_RE.match(slug or ""):
        abort(404)

    result = firestore_db.restore_seller_product(slug, session["user_email"])
    if result.get("reason") == "not_found":
        abort(404)
    if result.get("reason") == "forbidden":
        abort(403)

    flash(f"Product '{slug}' restored to pending review.", "success")
    return redirect(url_for("seller_dashboard"))


@app.route("/seller/products/<slug>/edit", methods=["GET", "POST"])
def edit_product(slug):
    guard = _require_seller()
    if guard:
        return guard
    if not SLUG_RE.match(slug or ""):
        abort(404)

    seller_email = session["user_email"]
    product = _get_product_by_slug(slug)
    if not product:
        abort(404)
    if (product.get("seller_email") or "").strip().lower() != seller_email.strip().lower():
        abort(403)

    current_status = (product.get("status") or ("approved" if product.get("approved") else "pending")).lower()
    if current_status == "archived":
        flash("Restore this product before editing it.", "error")
        return redirect(url_for("seller_dashboard"))

    fulfillment = (product.get("fulfillment_type") or "digital").lower()
    currency = product.get("currency") or DEFAULT_CURRENCY
    if currency not in CURRENCIES:
        currency = DEFAULT_CURRENCY

    categories = firestore_db.get_settings()["categories"]
    error = None
    form = {
        "title": product.get("title") or "",
        "description": product.get("description") or "",
        "category": product.get("category") or (categories[0] if categories else "ebooks"),
        "price": product.get("price"),
        "sku": product.get("sku") or "",
        "file_url": product.get("file_url") or "",
        "asset_version": product.get("asset_version") or "v1.0",
        "stock": product.get("stock"),
        "moq": product.get("moq") or 1,
        "dispatch_zone": product.get("dispatch_zone") or "",
    }

    if request.method == "POST":
        form["title"] = (request.form.get("title") or "").strip()
        form["description"] = (request.form.get("description") or "").strip()
        form["category"] = (request.form.get("category") or "").strip().lower()
        form["price"] = (request.form.get("price") or "").strip()
        form["sku"] = (request.form.get("sku") or "").strip()
        form["file_url"] = (request.form.get("file_url") or "").strip()
        form["asset_version"] = (request.form.get("asset_version") or "v1.0").strip()
        form["stock"] = (request.form.get("stock") or "").strip()
        form["moq"] = (request.form.get("moq") or "1").strip()
        form["dispatch_zone"] = (request.form.get("dispatch_zone") or "").strip()

        image_files = [f for f in request.files.getlist("product_images") if f and f.filename]
        asset_file = request.files.get("asset_file")

        try:
            price = float(form["price"])
        except (TypeError, ValueError):
            price = None

        if len(form["title"]) < 3:
            error = "Please enter a product title (at least 3 characters)."
        elif form["category"] not in categories:
            error = "Please choose a valid category."
        elif price is None or price <= 0:
            error = "Please enter a valid price greater than 0."
        elif fulfillment == "digital" and form["file_url"] and not _is_http_url(form["file_url"]):
            error = "File link must be a valid http:// or https:// URL."
        elif image_files and len(image_files) < _min_product_images(fulfillment):
            error = f"To replace the photos, upload at least {_min_product_images(fulfillment)} (you selected {len(image_files)}). Leave the field blank to keep your current photos."
        else:
            image_urls = _save_product_images(image_files, slug) if image_files else []
            min_images = _min_product_images(fulfillment)
            if image_files and len(image_urls) < min_images:
                error = (
                    f"Only {len(image_urls)} of {len(image_files)} photos uploaded successfully "
                    f"(need at least {min_images}). Please check the file types (PNG/JPEG/WEBP) and try again."
                )
            else:
                new_image_url = image_urls[0] if image_urls else None
                image_changed = bool(new_image_url) and new_image_url != (product.get("image_url") or None)
                file_changed = False

                update = {
                    "title": form["title"],
                    "description": form["description"],
                    "category": form["category"],
                    "price": price,
                    "sku": form["sku"] or None,
                }
                if new_image_url:
                    update["image_url"] = new_image_url
                    update["images"] = image_urls

                if fulfillment == "digital":
                    update["asset_version"] = form["asset_version"] or "v1.0"
                    stored_asset, asset_size = _save_private_asset(asset_file, slug) if asset_file and asset_file.filename else (None, None)
                    if stored_asset:
                        update["storage_key"] = stored_asset
                        update["file_url"] = firestore_db.DELETE_FIELD
                        update["file_format"] = _detect_file_format(stored_asset)
                        update["file_size"] = asset_size
                        file_changed = True
                    elif form["file_url"] and form["file_url"] != (product.get("file_url") or ""):
                        update["file_url"] = form["file_url"]
                        update["storage_key"] = firestore_db.DELETE_FIELD
                        update["file_format"] = _detect_file_format(form["file_url"])
                        update["file_size"] = _detect_file_size(form["file_url"])
                        file_changed = True
                else:
                    try:
                        update["stock"] = int(form["stock"]) if form["stock"] else None
                    except (TypeError, ValueError):
                        update["stock"] = None
                    try:
                        update["moq"] = max(1, int(form["moq"]))
                    except (TypeError, ValueError):
                        update["moq"] = 1
                    update["dispatch_zone"] = form["dispatch_zone"] or None
                    update["delivery_note"] = form["dispatch_zone"] or None

                substantive_changed = (
                    form["title"] != (product.get("title") or "")
                    or form["description"] != (product.get("description") or "")
                    or form["category"] != (product.get("category") or "")
                    or price != product.get("price")
                    or image_changed
                    or file_changed
                )
                reset_to_pending = (current_status == "approved" and substantive_changed) or current_status in ("pending", "rejected")

                result = firestore_db.update_seller_product(slug, seller_email, update, reset_to_pending=reset_to_pending)
                if result.get("reason") == "not_found":
                    abort(404)
                if result.get("reason") == "forbidden":
                    abort(403)
                if result.get("reason") == "archived":
                    flash("Restore this product before editing it.", "error")
                    return redirect(url_for("seller_dashboard"))

                if reset_to_pending and current_status == "approved":
                    flash("Product updated. It will need admin re-approval before going live again.", "success")
                else:
                    flash("Product updated.", "success")
                return redirect(url_for("seller_dashboard"))

    current_images = product.get("images") or ([product["image_url"]] if product.get("image_url") else [])
    return render_template(
        "seller_edit_product.html",
        page_title=f"Edit {product.get('title', 'product')} | NEYZAJ GLOBAL",
        current_currency=currency,
        error=error,
        form=form,
        categories=categories,
        fulfillment=fulfillment,
        slug=slug,
        current_status=current_status,
        current_images=current_images,
        min_product_images=_min_product_images(fulfillment),
    )


@app.post("/seller/sub-orders/<sub_order_id>/fulfill")
def seller_update_sub_order(sub_order_id):
    guard = _require_seller()
    if guard:
        return guard

    tracking = (request.form.get("tracking_number") or "").strip()[:80]
    status = (request.form.get("fulfillment_status") or "").strip().lower()
    if status not in ("processing", "shipped", "delivered"):
        flash("Invalid fulfillment status.", "error")
        return redirect(url_for("seller_dashboard"))

    updated = firestore_db.update_seller_sub_order(
        sub_order_id=sub_order_id,
        seller_email=session["user_email"],
        tracking_number=tracking,
        fulfillment_status=status,
    )
    if not updated:
        abort(404)

    buyer_email = updated.get("buyer_email")
    if buyer_email:
        message = f"Your order is now marked as {status}." + (f" Tracking: {tracking}" if tracking else "")
        firestore_db.create_notification(buyer_email, "order_status", message, link=url_for("my_orders"))

    flash(f"Sub-order {sub_order_id} updated to {status}.", "success")
    return redirect(url_for("seller_dashboard"))


@app.route("/api/chat", methods=["POST"])
@limiter.limit("20 per minute; 200 per day")
def api_chat():
    body = request.get_json(silent=True) or {}
    message = (body.get("message") or "").strip()
    history = body.get("history") or []

    if not message:
        return jsonify({"error": "Message is required."}), 400
    if len(message) > 2000:
        return jsonify({"error": "Message is too long."}), 400
    if not isinstance(history, list):
        history = []

    reply = chatbot.get_reply(message, history, user_email=session.get("user_email"))
    return jsonify({"reply": reply})


@app.route("/contact", methods=["GET", "POST"])
@limiter.limit("5 per minute; 20 per hour")
def contact():
    error = None
    sent = False

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        subject = (request.form.get("subject") or "").strip()
        message = (request.form.get("message") or "").strip()

        if len(name) < 2:
            error = "Please enter your name."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(subject) < 3:
            error = "Please enter a subject."
        elif len(message) < 10:
            error = "Please enter a message (at least 10 characters)."
        else:
            _send_contact_email(name, email, subject, message)
            sent = True

    return render_template(
        "contact.html",
        page_title="Contact | NEYZAJ GLOBAL",
        error=error,
        sent=sent,
        support_email=firestore_db.get_settings().get("support_email"),
    )


@app.route("/terms")
def terms():
    settings = firestore_db.get_settings()
    return render_template(
        "terms.html",
        page_title="Terms of Service | NEYZAJ GLOBAL",
        support_email=settings.get("support_email"),
        commission_pct=round(settings.get("commission_rate", firestore_db.COMMISSION_RATE) * 100),
        payout_hold_days=firestore_db.PAYOUT_HOLD_DAYS,
    )


@app.route("/privacy")
def privacy():
    return render_template(
        "privacy.html",
        page_title="Privacy Policy | NEYZAJ GLOBAL",
        support_email=firestore_db.get_settings().get("support_email"),
    )


@app.post("/api/newsletter")
@limiter.limit("5 per minute; 20 per hour")
def newsletter():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        return jsonify(ok=False, error="invalid_email"), 400
    app.logger.info("Newsletter signup: %s", email)
    return jsonify(ok=True)


@app.route("/images/<path:filename>")
def serve_image(filename):
    return send_from_directory("images", filename)


@app.route("/downloads/<slug>")
def download_product(slug):
    if not session.get("user_email"):
        return redirect(url_for("login", next=request.path))

    product = _get_product_by_slug(slug)
    if not product or (product.get("fulfillment_type") or "").lower() != "digital":
        abort(404)

    storage_key = product.get("storage_key")
    if not storage_key:
        abort(404)

    orders = firestore_db.get_orders_by_buyer(session["user_email"])
    owns_it = any(
        item.get("slug") == slug and (o.get("payment_status") or "pending_payment") == "paid"
        for o in orders for item in o.get("items", [])
    )
    if not owns_it:
        abort(403)

    private_dir = os.path.join(app.root_path, "private_downloads")
    return send_from_directory(private_dir, storage_key, as_attachment=True)


@app.route("/admin/login", methods=["GET", "POST"])
@limiter.limit("10 per minute; 30 per hour")
def admin_login():
    error = None

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        lockout_minutes = EMAIL_RE.match(email) and firestore_db.get_login_lockout_minutes_remaining(email)

        if not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif not password:
            error = "Please enter your password."
        elif lockout_minutes:
            error = f"Too many failed attempts. Try again in {lockout_minutes} minute(s)."
        else:
            user = firestore_db.get_user(email)
            if not user or not check_password_hash(user.get("password", ""), password):
                if firestore_db.record_failed_login(email):
                    firestore_db.create_notification(
                        "__admin__", "login_lockout",
                        f"Repeated failed ADMIN login attempts for {email} - account temporarily locked.",
                        link=url_for("admin_users"),
                    )
                error = "Invalid email or password."
            elif user.get("suspended"):
                error = "This account has been suspended."
            elif not _email_is_admin(email, user.get("role")):
                error = "This account does not have admin access."
            else:
                firestore_db.clear_login_attempts(email)
                sid = secrets.token_urlsafe(24)
                browser, os_name = _parse_user_agent(request.headers.get("User-Agent"))
                firestore_db.create_session(
                    sid,
                    user_email=email,
                    user_name=user.get("name", email),
                    role="admin",
                    ip_address=_client_ip(),
                    user_agent=request.headers.get("User-Agent", ""),
                    browser=browser,
                    os_name=os_name,
                )
                flash(f"Welcome back, {user.get('name', email)}!", "success")
                resp = redirect(url_for("admin_dashboard"))
                _set_admin_cookie(resp, email, user.get("name", email), sid)
                return resp

    return render_template(
        "admin_login.html",
        page_title="Admin Login | NEYZAJ GLOBAL",
        error=error,
    )


@app.post("/admin/logout")
def admin_logout():
    admin_data = _get_admin_session()
    if admin_data:
        firestore_db.revoke_session(admin_data.get("sid"))
    resp = redirect(url_for("admin_login"))
    _clear_admin_cookie(resp)
    flash("Admin session ended.", "success")
    return resp


@app.post("/admin/notifications/<notification_id>/read")
def admin_notification_mark_read(notification_id):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    data = firestore_db.mark_notification_read(notification_id, _admin_notification_recipients(admin_data))
    if data and data.get("link"):
        return redirect(data["link"])
    return _redirect_back("admin_dashboard")


@app.post("/admin/notifications/mark-all-read")
def admin_notifications_mark_all_read():
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    firestore_db.mark_all_notifications_read(_admin_notification_recipients(admin_data))
    return _redirect_back("admin_dashboard")


@app.route("/admin/setup", methods=["GET", "POST"])
@limiter.limit("5 per minute; 15 per hour")
def admin_setup():
    setup_key = os.environ.get("ADMIN_SETUP_KEY", "")
    if not setup_key:
        abort(503, description="Admin setup is not enabled.")

    error = None

    if request.method == "POST":
        submitted_key = request.form.get("setup_key") or ""
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""

        lockout_minutes = firestore_db.get_login_lockout_minutes_remaining("admin-setup-lockout")

        if lockout_minutes:
            error = f"Too many failed attempts. Try again in {lockout_minutes} minute(s)."
        elif not secrets.compare_digest(submitted_key, setup_key):
            if firestore_db.record_failed_login("admin-setup-lockout"):
                firestore_db.create_notification(
                    "__admin__", "login_lockout",
                    "Repeated failed attempts to create an admin account via /admin/setup - setup temporarily locked.",
                    link=url_for("admin_users"),
                )
            error = "Invalid setup key."
        elif len(name) < 2:
            error = "Please enter your name."
        elif not EMAIL_RE.match(email):
            error = "Please enter a valid email address."
        elif len(password) < 8:
            error = "Password must be at least 8 characters long."
        elif password != confirm:
            error = "Passwords do not match."
        elif firestore_db.get_user(email):
            error = "An account with that email already exists. Try logging in."
        else:
            firestore_db.clear_login_attempts("admin-setup-lockout")
            firestore_db.create_user(email, name, "admin", generate_password_hash(password), currency=DEFAULT_CURRENCY)
            sid = secrets.token_urlsafe(24)
            browser, os_name = _parse_user_agent(request.headers.get("User-Agent"))
            firestore_db.create_session(
                sid,
                user_email=email,
                user_name=name,
                role="admin",
                ip_address=_client_ip(),
                user_agent=request.headers.get("User-Agent", ""),
                browser=browser,
                os_name=os_name,
            )
            flash(f"Admin account created. Welcome, {name}.", "success")
            resp = redirect(url_for("admin_dashboard"))
            _set_admin_cookie(resp, email, name, sid)
            return resp

    return render_template(
        "admin_setup.html",
        page_title="Admin Setup | NEYZAJ GLOBAL",
        error=error,
    )


@app.route("/admin")
def admin_dashboard():
    guard = _require_admin()
    if guard:
        return guard

    settings = firestore_db.get_settings()
    data = firestore_db.get_admin_analytics(commission_rate=settings["commission_rate"])
    return render_template(
        "admin_dashboard.html",
        page_title="Admin Dashboard | NEYZAJ GLOBAL",
        active_tab="overview",
        metrics=data["metrics"],
        chart_series=data["chart_series"],
        status_counts=data["status_counts"],
    )


@app.route("/admin/products")
def admin_products():
    guard = _require_admin()
    if guard:
        return guard

    status_filter = (request.args.get("status") or "all").strip().lower()
    products = firestore_db.get_all_products()
    if status_filter in ("pending", "approved", "rejected", "archived"):
        products = [p for p in products if (p.get("status") or "pending").lower() == status_filter]

    return render_template(
        "admin_products.html",
        page_title="Products | NEYZAJ GLOBAL Admin",
        active_tab="products",
        products=products,
        status_filter=status_filter,
    )


@app.post("/admin/products/<slug>/moderate")
def moderate_product(slug):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    if not SLUG_RE.match(slug or ""):
        abort(404)

    action = (request.form.get("action") or "").strip().lower()
    new_status = "approved" if action == "approve" else "rejected" if action == "reject" else None
    if not new_status:
        abort(400)

    reason = (request.form.get("reason") or "").strip() if new_status == "rejected" else None
    product = firestore_db.set_product_status(slug, new_status, reason=reason)
    if not product:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], f"product_{new_status}", "product", slug, {"reason": reason})

    seller_email = product.get("seller_email")
    if seller_email:
        title = product.get("title") or slug
        if new_status == "approved":
            message = f"Your product '{title}' was approved and is now live."
        else:
            message = f"Your product '{title}' was rejected." + (f" Reason: {reason}" if reason else "")
        firestore_db.create_notification(seller_email, f"product_{new_status}", message, link=url_for("seller_dashboard"))

    flash(f"Product '{slug}' marked as {new_status}.", "success")
    return redirect(url_for("admin_products"))


@app.post("/admin/products/<slug>/feature")
def feature_product(slug):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    if not SLUG_RE.match(slug or ""):
        abort(404)

    featured = (request.form.get("featured") or "") == "1"
    updated = firestore_db.set_product_featured(slug, featured)
    if not updated:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "product_featured", "product", slug, {"featured": featured})
    flash(f"Product '{slug}' {'featured' if featured else 'unfeatured'}.", "success")
    return redirect(url_for("admin_products"))


@app.route("/admin/users")
def admin_users():
    guard = _require_admin()
    if guard:
        return guard

    users = firestore_db.get_all_users()
    product_counts = firestore_db.get_product_counts_by_seller()
    for u in users:
        u["product_count"] = product_counts.get(u["email"], 0) if u.get("role") == "seller" else None

    return render_template(
        "admin_users.html",
        page_title="Users | NEYZAJ GLOBAL Admin",
        active_tab="users",
        users=users,
    )


@app.post("/admin/users/<path:email>/role")
def set_user_role(email):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    email = (email or "").strip().lower()
    if email == admin_data["email"]:
        flash("You can't change your own role.", "error")
        return redirect(url_for("admin_users"))

    role = (request.form.get("role") or "").strip().lower()
    try:
        updated = firestore_db.admin_set_user_role(email, role)
    except ValueError:
        abort(400)
    if not updated:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "user_role_changed", "user", email, {"role": role})
    flash(f"{email} is now a {role}.", "success")
    return redirect(url_for("admin_users"))


@app.post("/admin/users/<path:email>/suspend")
def suspend_user(email):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    email = (email or "").strip().lower()
    if email == admin_data["email"]:
        flash("You can't suspend your own account.", "error")
        return redirect(url_for("admin_users"))

    suspended = (request.form.get("suspended") or "") == "1"
    updated = firestore_db.set_user_suspended(email, suspended)
    if not updated:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "user_suspended", "user", email, {"suspended": suspended})
    flash(f"{email} {'suspended' if suspended else 'unsuspended'}.", "success")
    return redirect(url_for("admin_users"))


@app.post("/admin/users/<path:email>/kyb")
def set_user_kyb(email):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    email = (email or "").strip().lower()

    status = (request.form.get("status") or "").strip().lower()
    reason = (request.form.get("reason") or "").strip() if status == "rejected" else None
    try:
        updated_user = firestore_db.set_user_kyb_status(email, status, reason=reason)
    except ValueError:
        abort(400)
    if not updated_user:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "user_kyb_updated", "user", email, {"status": status})

    if status == "verified":
        message = "Your business verification (KYB) was approved."
    elif status == "rejected":
        message = "Your business verification (KYB) was rejected." + (f" Reason: {reason}" if reason else " Please review and resubmit.")
    else:
        message = None
    if message:
        firestore_db.create_notification(email, "kyb_status", message, link=url_for("seller_kyb"))

    flash(f"{email} KYB status set to {status}.", "success")
    return redirect(url_for("admin_users"))


@app.post("/admin/users/<path:email>/tier")
def set_user_tier(email):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)
    email = (email or "").strip().lower()

    tier = (request.form.get("tier") or "").strip().lower()
    try:
        updated = firestore_db.set_user_seller_tier(email, tier)
    except ValueError:
        abort(400)
    if not updated:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "user_tier_updated", "user", email, {"tier": tier})
    flash(f"{email} seller tier set to {tier}.", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/orders")
def admin_orders():
    guard = _require_admin()
    if guard:
        return guard

    settings = firestore_db.get_settings()
    orders = firestore_db.get_all_orders()
    balances = firestore_db.get_seller_balances(commission_rate=settings["commission_rate"])

    return render_template(
        "admin_orders.html",
        page_title="Orders & Payouts | NEYZAJ GLOBAL Admin",
        active_tab="orders",
        orders=orders,
        balances=balances,
    )


@app.post("/admin/orders/<order_id>/payout")
def payout_order(order_id):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)

    seller_email = (request.form.get("seller_email") or "").strip().lower()
    paid = (request.form.get("paid") or "") == "1"
    updated = firestore_db.mark_order_seller_paid(order_id, seller_email, paid)
    if not updated:
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "order_payout_updated", "order", order_id, {"seller_email": seller_email, "paid": paid})
    flash(f"Marked {'paid' if paid else 'unpaid'} for {seller_email}.", "success")
    return redirect(url_for("admin_orders"))


@app.route("/admin/settings", methods=["GET", "POST"])
def admin_settings():
    guard = _require_admin()
    if guard:
        return guard
    admin_data = _get_admin_session()

    error = None
    if request.method == "POST":
        try:
            commission_pct = float(request.form.get("commission_rate") or "")
        except ValueError:
            commission_pct = None

        support_email = (request.form.get("support_email") or "").strip().lower()
        maintenance_mode = (request.form.get("maintenance_mode") or "") == "1"
        categories_raw = request.form.get("categories") or ""
        categories = [c.strip().lower() for c in categories_raw.split(",") if c.strip()]

        if commission_pct is None or not (0 <= commission_pct <= 100):
            error = "Commission rate must be a number between 0 and 100."
        elif not EMAIL_RE.match(support_email):
            error = "Please enter a valid support email."
        elif not categories:
            error = "Please list at least one category."
        else:
            firestore_db.update_settings({
                "commission_rate": round(commission_pct / 100, 4),
                "support_email": support_email,
                "maintenance_mode": maintenance_mode,
                "categories": categories,
            })
            if hasattr(firestore_db, "log_audit"):
                firestore_db.log_audit(admin_data["email"], "settings_updated", "settings", "platform", {"maintenance_mode": maintenance_mode})
            flash("Settings updated.", "success")
            return redirect(url_for("admin_settings"))

    settings = firestore_db.get_settings()
    return render_template(
        "admin_settings.html",
        page_title="Settings | NEYZAJ GLOBAL Admin",
        active_tab="settings",
        settings=settings,
        error=error,
    )


@app.route("/admin/system")
def admin_system():
    guard = _require_admin()
    if guard:
        return guard
    return render_template(
        "admin_system.html",
        page_title="System | NEYZAJ GLOBAL Admin",
        active_tab="system",
        wipe_enabled=bool(firestore_db.get_wipe_key_hash()),
    )


@app.post("/admin/system/generate-wipe-key")
@limiter.limit("5 per hour")
def admin_system_generate_wipe_key():
    guard = _require_admin()
    if guard:
        return guard
    admin_data = _get_admin_session()
    user = firestore_db.get_user(admin_data["email"])

    password = request.form.get("password") or ""
    if not user or not check_password_hash(user.get("password", ""), password):
        flash("Incorrect password.", "error")
        return redirect(url_for("admin_system"))

    new_key = secrets.token_urlsafe(24)
    firestore_db.set_wipe_key_hash(generate_password_hash(new_key))
    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "wipe_key_generated", "settings", "security", {})

    return render_template(
        "admin_system.html",
        page_title="System | NEYZAJ GLOBAL Admin",
        active_tab="system",
        wipe_enabled=True,
        new_wipe_key=new_key,
    )


@app.route("/admin/system/backup")
def admin_system_backup():
    guard = _require_admin()
    if guard:
        return guard

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, rows in firestore_db.get_backup_data().items():
            zf.writestr(f"{name}.json", json.dumps(rows, default=str, indent=2))
    buf.seek(0)

    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M%S")
    return send_file(
        buf,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"neyzaj-backup-{timestamp}.zip",
    )


@app.route("/admin/system/wipe", methods=["POST"])
@limiter.limit("3 per hour")
def admin_system_wipe():
    guard = _require_admin()
    if guard:
        return guard
    admin_data = _get_admin_session()

    wipe_key_hash = firestore_db.get_wipe_key_hash()
    if not wipe_key_hash:
        abort(503, description="No wipe key has been generated yet.")

    confirm_phrase = request.form.get("confirm_phrase") or ""
    submitted_key = request.form.get("wipe_key") or ""

    if confirm_phrase != "DELETE EVERYTHING":
        flash('You must type "DELETE EVERYTHING" exactly to confirm.', "error")
        return redirect(url_for("admin_system"))
    if not check_password_hash(wipe_key_hash, submitted_key):
        flash("Invalid wipe key.", "error")
        return redirect(url_for("admin_system"))

    app.logger.critical(
        "FULL DATABASE WIPE triggered by %s from %s at %s",
        admin_data["email"], _client_ip(), datetime.datetime.now(datetime.timezone.utc).isoformat(),
    )
    firestore_db.wipe_all_collections()

    resp = redirect(url_for("admin_login"))
    _clear_admin_cookie(resp)
    flash("Database wiped. All admin sessions were cleared - log in again.", "success")
    return resp


@app.route("/admin/sessions")
def admin_sessions():
    guard = _require_admin()
    if guard:
        return guard
    admin_data = _get_admin_session()

    return render_template(
        "admin_sessions.html",
        page_title="Sessions | NEYZAJ GLOBAL Admin",
        active_tab="sessions",
        sessions=firestore_db.get_all_sessions(),
        current_sid=admin_data.get("sid"),
    )


@app.post("/admin/sessions/<session_id>/revoke")
def admin_revoke_session(session_id):
    admin_data = _get_admin_session()
    if not admin_data:
        abort(403)

    if session_id == admin_data.get("sid"):
        flash("Use Log out to end your own current session.", "error")
        return redirect(url_for("admin_sessions"))

    if not firestore_db.revoke_session(session_id):
        abort(404)

    if hasattr(firestore_db, "log_audit"):
        firestore_db.log_audit(admin_data["email"], "session_revoked", "session", session_id, {})
    flash("Session revoked. That device has been logged out.", "success")
    return redirect(url_for("admin_sessions"))


@app.route("/admin/audit-logs")
def admin_audit_logs():
    guard = _require_admin()
    if guard:
        return guard

    return render_template(
        "admin_audit_logs.html",
        page_title="Audit Log | NEYZAJ GLOBAL Admin",
        active_tab="audit",
        logs=firestore_db.get_recent_audit_logs(),
    )


@app.route("/admin/profile", methods=["GET", "POST"])
def admin_profile():
    guard = _require_admin()
    if guard:
        return guard
    admin_data = _get_admin_session()

    user = firestore_db.get_user(admin_data["email"])
    if not user:
        abort(404)

    name_error = None
    password_error = None

    if request.method == "POST":
        form_type = request.form.get("form_type")

        if form_type == "profile":
            name = (request.form.get("name") or "").strip()
            if len(name) < 2:
                name_error = "Please enter your name."
            else:
                firestore_db.update_user_name(admin_data["email"], name)
                flash("Profile updated.", "success")
                return redirect(url_for("admin_profile"))

        elif form_type == "password":
            current_password = request.form.get("current_password") or ""
            new_password = request.form.get("new_password") or ""
            confirm_password = request.form.get("confirm_password") or ""
            if not check_password_hash(user.get("password", ""), current_password):
                password_error = "Current password is incorrect."
            elif len(new_password) < 8:
                password_error = "New password must be at least 8 characters long."
            elif new_password != confirm_password:
                password_error = "New passwords do not match."
            else:
                firestore_db.update_user_password(admin_data["email"], generate_password_hash(new_password))
                firestore_db.revoke_sessions_for_user(admin_data["email"], except_session_id=admin_data.get("sid"))
                flash("Password updated. Your other devices have been logged out.", "success")
                return redirect(url_for("admin_profile"))

    return render_template(
        "admin_profile.html",
        page_title="My Profile | NEYZAJ GLOBAL Admin",
        active_tab="profile",
        user=user,
        name_error=name_error,
        password_error=password_error,
    )


if __name__ == "__main__":
    app.run(debug=DEBUG)