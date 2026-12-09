import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.alerts import (ProviderError, Zoko, decrypt, encrypt, get_settings, kuwait_now, normalize_phone,
                        recipients, send_alert, summary_text)
from app.auth import owner
from app.db import get_db
from app.models import AlertLog, Company, User
from app.serial import iso

router = APIRouter(prefix="/api/alerts", tags=["whatsapp alerts"])


class AlertSettingsIn(BaseModel):
    enabled: bool | None = None
    api_key: str | None = None
    summary_template_id: str | None = None
    summary_template_lang: str | None = None
    request_template_id: str | None = None
    request_template_lang: str | None = None
    daily_time: str | None = None
    notify_requests: bool | None = None


class TestIn(BaseModel):
    kind: str = "summary"


def settings_out(db, s):
    return {
        "enabled": s.enabled, "has_api_key": bool(decrypt(s.api_key_enc)),
        "summary_template_id": s.summary_template_id, "summary_template_lang": s.summary_template_lang,
        "request_template_id": s.request_template_id, "request_template_lang": s.request_template_lang,
        "daily_time": s.daily_time, "notify_requests": s.notify_requests, "last_summary_date": s.last_summary_date,
        "recipients": [{"name": u.name, "phone": normalize_phone(u.phone)} for u in recipients(db, s.company_id)],
    }


@router.get("/settings")
def read_settings(user: User = Depends(owner), db: Session = Depends(get_db)):
    s = get_settings(db, user.company_id)
    db.commit()
    return settings_out(db, s)


@router.put("/settings")
def update_settings(body: AlertSettingsIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    s = get_settings(db, user.company_id)
    if body.daily_time is not None:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", body.daily_time):
            raise HTTPException(400, "Time must be HH:MM")
        s.daily_time = body.daily_time
    if body.api_key is not None and body.api_key.strip():
        try:
            s.api_key_enc = encrypt(body.api_key.strip())
        except ProviderError as e:
            raise HTTPException(400, str(e))
    for field in ("summary_template_id", "summary_template_lang", "request_template_id", "request_template_lang"):
        if field in body.model_fields_set:
            setattr(s, field, (getattr(body, field) or "").strip() or None)
    for field in ("enabled", "notify_requests"):
        value = getattr(body, field)
        if value is not None:
            setattr(s, field, value)
    db.commit()
    return settings_out(db, s)


@router.get("/templates")
def templates(user: User = Depends(owner), db: Session = Depends(get_db)):
    key = decrypt(get_settings(db, user.company_id).api_key_enc)
    if not key:
        raise HTTPException(400, "WhatsApp API key is not set")
    try:
        rows = Zoko(key).templates()
    except ProviderError as e:
        raise HTTPException(502, str(e))
    return [{"id": t.get("templateId"), "name": t.get("templateName") or t.get("templateId"),
             "language": t.get("templateLanguage"), "status": t.get("templateStatus") or t.get("status"),
             "body": t.get("templateDesc") or t.get("body")} for t in rows if isinstance(t, dict)]


@router.post("/test")
def send_test(body: TestIn, user: User = Depends(owner), db: Session = Depends(get_db)):
    s = get_settings(db, user.company_id)
    if not recipients(db, user.company_id):
        raise HTTPException(400, "No alert recipients. Tick 'WhatsApp alerts' on a manager with a phone number.")
    company = db.get(Company, user.company_id)
    if body.kind == "request":
        text, tpl, lang = (f"Test: new stock request alert from {company.name} inventory.",
                           s.request_template_id, s.request_template_lang)
    else:
        today = kuwait_now().strftime("%Y-%m-%d")
        text = summary_text(db, company, today) or f"{company.name} inventory {today}: all items are above minimum."
        tpl, lang = s.summary_template_id, s.summary_template_lang
    logs = send_alert(db, s, "test", text, tpl, lang)
    return {"sent": sum(1 for x in logs if x.status == "sent"), "failed": [x.error for x in logs if x.error]}


@router.get("/log")
def alert_log(user: User = Depends(owner), db: Session = Depends(get_db)):
    rows = (db.query(AlertLog).filter(AlertLog.company_id == user.company_id)
            .order_by(AlertLog.id.desc()).limit(50).all())
    return [{"id": r.id, "kind": r.kind, "recipient": r.recipient, "phone": r.phone, "text": r.text,
             "status": r.status, "error": r.error, "created_at": iso(r.created_at)} for r in rows]
