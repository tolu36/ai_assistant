import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from mangum import Mangum

from config import MORNING_BRIEF_EMAIL_ENABLED, TIMEZONE
from app.main import app
from app.services.brief_audio import brief_audio_status, ensure_brief_audio
from app.services.brief_generator import generate_morning_brief, generate_recovery_brief
from app.services.brief_history import (
    get_morning_brief,
    list_morning_briefs,
    save_morning_brief,
)
from app.services.email_delivery import send_morning_brief_email
from app.services.push_notifications import (
    has_delivery_receipt,
    notify_morning_brief_ready,
    record_delivery,
)

LOGGER = logging.getLogger(__name__)

api_handler = Mangum(app, lifespan="off")


def _is_scheduled_event(event: dict) -> bool:
    return event.get("source") in ("aws.events", "aws.scheduler") or event.get(
        "detail-type"
    ) in ("Scheduled Event", "Scheduler Event")


def _scheduled_action(event: dict) -> str:
    detail = event.get("detail") if isinstance(event.get("detail"), dict) else {}
    return detail.get("action") or event.get("action") or "send_morning_brief"


def _latest_prepared_morning_brief() -> dict | None:
    today = datetime.now(ZoneInfo(TIMEZONE)).date().isoformat()
    for summary in list_morning_briefs(limit=10):
        if summary.get("brief_date") != today:
            continue
        saved = get_morning_brief(summary["id"])
        if saved:
            return saved
    return None


def _prepare_morning_brief() -> dict:
    saved = _latest_prepared_morning_brief()
    if not saved:
        brief = generate_morning_brief()
        saved = save_morning_brief(brief)

    brief = saved["brief"]
    brief["history_id"] = saved["id"]
    brief["audio_status"] = ensure_brief_audio(brief, saved["id"])
    return {
        "status": "prepared",
        "history_id": saved["id"],
        "audio_status": brief["audio_status"],
    }


def _send_scheduled_email(brief: dict) -> dict:
    if not MORNING_BRIEF_EMAIL_ENABLED:
        return {"status": "disabled"}
    day = brief["date"]
    stage = "receipt read"
    try:
        if has_delivery_receipt(day, "email"):
            return {"status": "already_sent"}
        stage = "SMTP"
        email = send_morning_brief_email(brief)
        if email["status"] == "sent":
            stage = "receipt write after SMTP acceptance"
            record_delivery(day, "email")
        return {"status": email["status"]}
    except Exception as exc:
        return {"status": "failed", "detail": f"{stage}, {type(exc).__name__}"}


def _send_morning_brief() -> dict:
    saved = _latest_prepared_morning_brief()
    if not saved:
        saved = save_morning_brief(generate_recovery_brief())

    brief = dict(saved["brief"], history_id=saved["id"])
    failures = []
    try:
        notification = notify_morning_brief_ready(brief, saved["id"])
        if notification.get("failed", 0) > notification.get("stale_deleted", 0):
            failures.append("push failed for outstanding subscriptions")
    except Exception as exc:
        # A channel-level failure (e.g. reading receipts) still permits email.
        failures.append(f"push failed ({type(exc).__name__})")

    email = _send_scheduled_email(brief)
    if email["status"] == "failed":
        failures.append(f"email failed ({email.get('detail', 'SMTP')})")
    if failures:
        raise RuntimeError("Morning brief delivery needs retry: " + ", ".join(failures))

    # Even a stalled cache read must happen after delivery and its receipts.
    try:
        audio = brief_audio_status(saved["id"])
    except Exception as exc:
        LOGGER.warning("Could not read cached morning brief audio (%s)", type(exc).__name__)
        audio = {"available": False, "status": "error"}

    if notification.get("sent") or email["status"] == "sent":
        status = "sent"
    elif "already_sent" in (notification["status"], email["status"]):
        status = "already_sent"
    elif notification.get("failed"):
        status = "failed"
    else:
        status = "skipped"
    return {
        "status": status,
        "history_id": saved["id"],
        "audio_status": audio,
        "email": email,
        "notification": notification,
    }


def handler(event, context):
    if isinstance(event, dict) and _is_scheduled_event(event):
        action = _scheduled_action(event)
        if action == "prepare_morning_brief":
            body = _prepare_morning_brief()
        else:
            body = _send_morning_brief()
        return {
            "statusCode": 200,
            "body": body,
        }

    return api_handler(event, context)
