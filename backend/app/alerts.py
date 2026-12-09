"""WhatsApp alerts through Zoko: daily low-stock summary and new usage-request notices."""
import base64
import hashlib
import logging
import os
import re
import threading
from datetime import datetime, timedelta, timezone

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.db import SessionLocal
from app.models import MANAGE_ROLES, AlertLog, AlertSettings, Company, Item, UsageRequest, User
from app.stock import available, from_units

log = logging.getLogger("inventory.alerts")
KUWAIT = timedelta(hours=3)
ZOKO_BASE = os.environ.get("ZOKO_API_BASE", "https://chat.zoko.io/v2")
ARG_MAX = 900


class ProviderError(Exception):
    pass


def _fernet() -> Fernet:
    secret = os.environ.get("ALERTS_ENCRYPTION_KEY") or os.environ.get("JWT_SECRET")
    if not secret:
        raise ProviderError("Server has no JWT_SECRET; cannot store the WhatsApp key")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(("wa:" + secret).encode()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ProviderError):
        return None


def normalize_phone(phone: str | None) -> str | None:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 8:
        digits = "965" + digits
    return digits if len(digits) >= 10 else None


class Zoko:
    def __init__(self, api_key: str):
        self.headers = {"apikey": api_key, "accept": "application/json", "content-type": "application/json"}

    def _call(self, method: str, path: str, payload=None):
        try:
            r = httpx.request(method, ZOKO_BASE.rstrip("/") + path, headers=self.headers, json=payload, timeout=20)
        except httpx.HTTPError as e:
            raise ProviderError(f"Network error: {e.__class__.__name__}")
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            msg = (data.get("message") if isinstance(data, dict) else None) or r.text[:300]
            raise ProviderError(f"Zoko {r.status_code}: {msg}")
        return data

    def templates(self) -> list:
        data = self._call("GET", "/account/templates")
        return data if isinstance(data, list) else []

    def send(self, phone: str, text: str, template_id: str | None, lang: str | None):
        if template_id:
            arg = re.sub(r"\s+", " ", text).strip()[:ARG_MAX]
            return self._call("POST", "/message", {"channel": "whatsapp", "recipient": phone, "type": "template",
                                                   "templateId": template_id, "templateLanguage": lang or "en",
                                                   "templateArgs": [arg]})
        return self._call("POST", "/message", {"channel": "whatsapp", "recipient": phone, "type": "text",
                                               "message": text[:4096]})


def get_settings(db, company_id: int) -> AlertSettings:
    s = db.query(AlertSettings).filter(AlertSettings.company_id == company_id).first()
    if not s:
        s = AlertSettings(company_id=company_id)
        db.add(s)
        db.flush()
    return s


def recipients(db, company_id: int) -> list[User]:
    return [u for u in db.query(User).filter(User.company_id == company_id, User.is_active.is_(True),
                                             User.whatsapp_alerts.is_(True), User.role.in_(MANAGE_ROLES)).all()
            if normalize_phone(u.phone)]


def send_alert(db, settings: AlertSettings, kind: str, text: str, template_id: str | None,
               template_lang: str | None) -> list[AlertLog]:
    """Sends `text` to every alert recipient and logs each attempt.

    Commits before calling Zoko so no database lock is held during network calls, and again after logging.
    """
    key = decrypt(settings.api_key_enc)
    company_id = settings.company_id
    targets = [(u.name, normalize_phone(u.phone)) for u in recipients(db, company_id)]
    db.commit()
    logs = []
    for name, phone in targets:
        entry = AlertLog(company_id=company_id, kind=kind, recipient=name, phone=phone, text=text, status="sent")
        try:
            if not key:
                raise ProviderError("WhatsApp API key is not set")
            Zoko(key).send(phone, text, template_id, template_lang)
        except ProviderError as e:
            entry.status, entry.error = "failed", str(e)[:1000]
        logs.append(entry)
    db.add_all(logs)
    db.commit()
    return logs


def summary_text(db, company: Company, today: str) -> str | None:
    items = db.query(Item).filter(Item.company_id == company.id, Item.status == "active").all()
    out = sorted((i for i in items if available(i) <= 0), key=lambda i: i.code)
    low = sorted((i for i in items if 0 < available(i) <= (i.min_stock or 0)), key=lambda i: i.code)
    pending = db.query(UsageRequest).filter(UsageRequest.company_id == company.id,
                                            UsageRequest.status == "pending").count()
    if not out and not low and not pending:
        return None

    def names(rows):
        shown = ", ".join(f"{i.code} {i.name} ({from_units(available(i))} {i.unit})" for i in rows[:15])
        return shown + (f" and {len(rows) - 15} more" if len(rows) > 15 else "")
    parts = [f"{company.name} inventory {today}:"]
    if out:
        parts.append(f"Out of stock ({len(out)}): {names(out)}.")
    if low:
        parts.append(f"Low stock ({len(low)}): {names(low)}.")
    if pending:
        parts.append(f"{pending} usage request(s) waiting for approval.")
    return " ".join(parts)


def request_text(r: UsageRequest) -> str:
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    text = (f"New stock request from {r.requester.name}: {from_units(r.qty)} {r.item.unit} of "
            f"{r.item.code} {r.item.name}")
    if r.order_ref:
        text += f" for order {r.order_ref}"
    text += "."
    if base:
        text += f" Approve: {base}/requests"
    return text


def notify_request(request_id: int):
    db = SessionLocal()
    try:
        r = db.get(UsageRequest, request_id)
        if not r:
            return
        s = db.query(AlertSettings).filter(AlertSettings.company_id == r.company_id).first()
        if not s or not s.enabled or not s.notify_requests:
            return
        send_alert(db, s, "request", request_text(r), s.request_template_id, s.request_template_lang)
    except Exception:
        log.exception("Request alert failed")
    finally:
        db.close()


def kuwait_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None) + KUWAIT


def run_daily(now: datetime | None = None):
    """Sends each enabled company's summary once per day after its configured Kuwait time."""
    now = now or kuwait_now()
    today = now.strftime("%Y-%m-%d")
    db = SessionLocal()
    try:
        for s in db.query(AlertSettings).filter(AlertSettings.enabled.is_(True)).all():
            if s.last_summary_date == today or now.strftime("%H:%M") < (s.daily_time or "09:00"):
                continue
            claimed = (db.query(AlertSettings)
                       .filter(AlertSettings.id == s.id,
                               (AlertSettings.last_summary_date.is_(None)) | (AlertSettings.last_summary_date != today))
                       .update({AlertSettings.last_summary_date: today}, synchronize_session=False))
            db.commit()
            if not claimed:
                continue
            text = summary_text(db, db.get(Company, s.company_id), today)
            if text:
                send_alert(db, s, "summary", text, s.summary_template_id, s.summary_template_lang)
    except Exception:
        log.exception("Daily alert run failed")
    finally:
        db.close()


_stop = threading.Event()


def start_worker():
    if os.environ.get("ALERTS_WORKER", "1") == "0":
        return

    def loop():
        while not _stop.wait(60):
            run_daily()
    threading.Thread(target=loop, name="alerts", daemon=True).start()


def stop_worker():
    _stop.set()
