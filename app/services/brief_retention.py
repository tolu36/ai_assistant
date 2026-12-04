from datetime import datetime, timedelta, timezone

BRIEF_RETENTION = timedelta(days=7)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_current_brief(created_at: str, cutoff: datetime) -> bool:
    try:
        created = datetime.fromisoformat(created_at)
    except (TypeError, ValueError):
        return False
    return created.tzinfo is not None and created > cutoff


def dynamodb_brief_creation_time(brief_id: str) -> datetime | None:
    for timestamp_format in ("%Y-%m-%dT%H%M%S-%f+0000", "%Y-%m-%dT%H%M%S+0000"):
        try:
            created = datetime.strptime(brief_id, timestamp_format).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if created.isoformat().replace(":", "").replace(".", "-") == brief_id:
            return created
    return None
