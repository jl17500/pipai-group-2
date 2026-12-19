"""Production HTTP policy and account lifecycle."""
from hashlib import sha256
from ipaddress import ip_address
from math import ceil
import os

import psycopg
from flask import current_app, jsonify, request
from werkzeug.middleware.proxy_fix import ProxyFix

from backend.database import database_url


def connect():
    return psycopg.connect(database_url(), connect_timeout=5,
                           options="-c statement_timeout=10000 -c lock_timeout=3000 -c idle_in_transaction_session_timeout=20000")


def digest(value):
    return sha256(value.encode()).hexdigest()


def hit(db, key, maximum, seconds):
    row = db.execute("""insert into request_limits values (%s,1,now()+%s * interval '1 second')
        on conflict (bucket) do update set
          hits=case when request_limits.expires<=now() then 1 else request_limits.hits+1 end,
          expires=case when request_limits.expires<=now() then excluded.expires else request_limits.expires end
        returning hits, extract(epoch from expires-now())""", (digest(key), seconds)).fetchone()
    return ceil(row[1]) if row[0] > maximum else 0


def install(app):
    production = os.getenv("SCENTBOOK_PRODUCTION") == "1" or bool(os.getenv("RAILWAY_ENVIRONMENT"))
    app.config.update(PRODUCTION=production, RATE_LIMITS=production)
    if production and os.getenv("TRUST_PROXY") == "1":
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

    @app.before_request
    def protect():
        if current_app.config["PRODUCTION"] and not request.is_secure:
            return jsonify(error="HTTPS required."), 403
        if not current_app.config["RATE_LIMITS"] or not request.path.startswith("/api/"):
            return
        try:
            address = str(ip_address(request.remote_addr))
            action = request.endpoint or ""
            with connect() as db:
                limited = hit(db, "api:"+address, 120, 60)
                if not limited and action in {"library.login", "library.register", "library.add_email",
                        "library.delete_account"}:
                    limited = hit(db, action+":"+address, 10, 900)
                    if not limited and action == "library.login":
                        data = request.get_json(silent=True)
                        if isinstance(data, dict):
                            value = data.get("email") or data.get("username")
                            if isinstance(value, str):
                                limited = hit(db, action+":user:"+value.strip().lower(), 10, 900)
            if limited:
                return jsonify(error="Too many requests. Try again later."), 429, {"Retry-After": str(limited)}
        except (ValueError, psycopg.Error, SystemExit):
            return jsonify(error="Service unavailable."), 503

    @app.after_request
    def headers(response):
        response.headers.update({
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline'",
            "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=(), microphone=(), geolocation=()"})
        if current_app.config["PRODUCTION"] and request.is_secure:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.path.startswith("/api/") and request.endpoint != "library.catalog":
            response.headers["Cache-Control"] = "no-store"
        return response


def erase(db, uid):
    db.execute("delete from follows where follower=%s or followed=%s", (uid, uid))
    db.execute("delete from profile_sessions where profile_id=%s", (uid,))
    db.execute("delete from shelf where profile_id=%s", (uid,))
    db.execute("delete from profiles where id=%s", (uid,))
    db.execute("delete from suggestions where response_id in (select id from survey_responses where visitor_id=%s)", (uid,))
    db.execute("delete from product_ratings where response_id in (select id from survey_responses where visitor_id=%s)", (uid,))
    db.execute("delete from survey_responses where visitor_id=%s", (uid,))
