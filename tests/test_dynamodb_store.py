from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

from boto3.dynamodb.conditions import ConditionExpressionBuilder

from app.services import brief_history, dynamodb_store, preferences, push_notifications


class FakeTable:
    def __init__(self):
        self.items = {}

    def get_item(self, Key, ConsistentRead=False):
        item = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": item} if item else {}

    def put_item(self, Item):
        self.items[(Item["pk"], Item["sk"])] = Item
        return {}


def test_preferences_use_dynamodb_when_enabled(monkeypatch):
    table = FakeTable()
    monkeypatch.setenv("STORAGE_PROVIDER", "dynamodb")
    monkeypatch.setenv("DYNAMODB_USER_ID", "test-user")
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)

    saved = preferences.save_preferences(
        {
            "sports_interests": ["NBA"],
            "sports_teams": ["OKC Thunder"],
            "finance_topics": ["Bank of Canada"],
            "finance_watchlist": ["AAPL"],
        }
    )
    loaded = preferences.load_preferences()

    assert saved["sports_teams"] == ["OKC Thunder"]
    assert loaded == saved
    assert ("USER#test-user", "PREFERENCES") in table.items


def test_brief_history_uses_dynamodb_when_enabled(monkeypatch):
    table = FakeTable()
    monkeypatch.setenv("STORAGE_PROVIDER", "dynamodb")
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)
    brief = {
        "date": "2026-05-08",
        "news": [],
        "sports": [],
        "finance": [],
    }

    saved = brief_history.save_morning_brief(brief)
    loaded = brief_history.get_morning_brief(saved["id"])

    assert saved["brief"] == brief
    assert loaded["id"] == saved["id"]
    assert loaded["brief"] == brief


def test_dynamodb_proposal_restores_parsed_datetimes(monkeypatch):
    table = FakeTable()
    monkeypatch.setenv("STORAGE_PROVIDER", "dynamodb")
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)

    slot = {"start": datetime(2099, 1, 5, 18, 0), "end": datetime(2099, 1, 5, 20, 0)}
    created = dynamodb_store.create_proposal(
        "Study for 2 hours",
        {
            "title": "Study",
            "duration_minutes": 120,
            "start_datetime": slot["start"],
            "end_datetime": slot["end"],
        },
        [slot],
    )
    loaded = dynamodb_store.get_proposal(created["id"])

    assert loaded["parsed"]["start_datetime"] == slot["start"]
    assert loaded["parsed"]["end_datetime"] == slot["end"]


def test_daily_delivery_receipts_are_scoped_by_day_and_recipient(monkeypatch):
    table = FakeTable()
    monkeypatch.setenv("STORAGE_PROVIDER", "dynamodb")
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)
    day = "2026-05-08"
    assert not push_notifications.has_delivery_receipt(day, "device")
    push_notifications.record_delivery(day, "device")
    assert push_notifications.has_delivery_receipt(day, "device")
    assert not push_notifications.has_delivery_receipt(day, "email")
    assert not push_notifications.has_delivery_receipt("2026-05-09", "device")


def test_brief_ttl_boundary_keeps_permanent_state(monkeypatch):
    table = FakeTable()
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)
    created = datetime(2026, 3, 7, 15, 30, 0, 123456, tzinfo=timezone.utc)
    monkeypatch.setattr(dynamodb_store, "utc_now", lambda: created)
    saved = dynamodb_store.save_morning_brief({"date": "2026-03-07"})
    brief_key = (dynamodb_store._pk(), f"BRIEF#{saved['id']}")
    brief_item = table.items[brief_key]
    expires = created + timedelta(hours=168)
    assert type(brief_item["brief_expires_at"]) is int
    assert brief_item["brief_expires_at"] == int(expires.timestamp()) + 1

    dynamodb_store.save_preferences({"sports_teams": ["synthetic"]})
    dynamodb_store.save_push_subscription({"endpoint": "https://example.invalid/push"})
    dynamodb_store.create_proposal("synthetic", {}, [])
    dynamodb_store.add_constraint("synthetic", "synthetic")
    dynamodb_store.record_delivery(saved["brief_date"], "synthetic-device")
    permanent = {sk.split("#")[0]: item for (_, sk), item in table.items.items() if sk != brief_key[1]}
    assert set(permanent) == {"PREFERENCES", "PUSH_SUBSCRIPTION", "PROPOSAL", "CONSTRAINT", "DELIVERY"}
    assert all("brief_expires_at" not in item for item in permanent.values())

    monkeypatch.setattr(dynamodb_store, "utc_now", lambda: expires - timedelta(microseconds=1))
    assert dynamodb_store.get_morning_brief(saved["id"]) == saved
    monkeypatch.setattr(dynamodb_store, "utc_now", lambda: expires)
    assert dynamodb_store.get_morning_brief(saved["id"]) is None
    del brief_item["brief_expires_at"]
    assert dynamodb_store.get_morning_brief(saved["id"]) is None
    assert dynamodb_store.has_delivery_receipt(saved["brief_date"], "synthetic-device")
    assert len(table.items) == 6


def test_history_query_paginates_and_excludes_expired_boundary(monkeypatch):
    now = datetime(2026, 3, 14, 15, 30, 0, 500000, tzinfo=timezone.utc)
    cutoff = now - timedelta(hours=168)
    monkeypatch.setattr(dynamodb_store, "utc_now", lambda: now)
    table = Mock()
    monkeypatch.setattr(dynamodb_store, "_table", lambda: table)
    cursor = {"pk": dynamodb_store._pk(), "sk": "BRIEF#2026-03-07T153000-500000+0000"}
    newer = {"sk": "BRIEF#newer", "created_at": now.isoformat()}
    recent = {"sk": "BRIEF#recent", "created_at": (cutoff + timedelta(microseconds=1)).isoformat()}
    table.query.side_effect = [
        {"Items": [newer], "LastEvaluatedKey": cursor},
        {"Items": [recent]},
    ]
    assert [item["id"] for item in dynamodb_store.list_morning_briefs(2)] == ["newer", "recent"]
    first, second = (call.kwargs for call in table.query.call_args_list)
    assert first["Limit"] == 2
    assert second["Limit"] == 1
    assert second["ExclusiveStartKey"] == cursor
    expression = ConditionExpressionBuilder().build_expression(
        first["KeyConditionExpression"], is_key_condition=True
    )
    assert "BRIEF#2026-03-07T153000" in expression.attribute_value_placeholders.values()

    table.query.reset_mock()
    table.query.side_effect = [
        {"Items": [{**recent, "created_at": cutoff.isoformat()}], "LastEvaluatedKey": cursor},
        {"Items": []},
    ]
    assert dynamodb_store.list_morning_briefs(1) == []
    assert table.query.call_count == 2
