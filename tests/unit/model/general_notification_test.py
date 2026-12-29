import json

import pytest

import pyatlan.model.assets as assets
from pyatlan.model.assets import GeneralNotification, Notification
from pyatlan.model.enums import (
    NotificationKind,
    NotificationSeverity,
    NotificationState,
)

# One line as a producer stages it for the notification app's bulk workflow.
LINE = {
    "typeName": "GeneralNotification",
    "attributes": {
        "qualifiedName": "default/notification/example-source/item-1/1700000000000",
        "name": "Accept the connection",
        "description": "Accept the endpoint connection in AWS.",
        "notificationRecipientUsers": ["example-user"],
        "notificationSource": "example-source",
        "notificationEvent": "WAITING_FOR_ACCEPTANCE",
        "notificationKind": "ACTION_REQUIRED",
        "notificationSeverity": "WARNING",
        "notificationCtaUrl": "/admin/example/item-1",
        "notificationCtaLabel": "Open",
        "notificationState": "RESOLVED",
    },
}


def test_resolves_by_type_name_as_a_notification():
    cls = getattr(assets, "GeneralNotification")
    assert cls is GeneralNotification
    assert issubclass(cls, Notification) and cls is not Notification


def test_parses_a_staged_line():
    n = GeneralNotification.parse_obj(LINE)
    assert n.type_name == "GeneralNotification"
    assert n.name == "Accept the connection"
    assert n.notification_recipient_users == {"example-user"}
    assert n.notification_source == "example-source"
    assert n.notification_event == "WAITING_FOR_ACCEPTANCE"
    assert n.notification_kind == NotificationKind.ACTION_REQUIRED
    assert n.notification_severity == NotificationSeverity.WARNING
    assert n.notification_cta_url == "/admin/example/item-1"
    assert n.notification_cta_label == "Open"
    assert n.notification_state == NotificationState.RESOLVED


def test_round_trips_the_new_attributes():
    n = GeneralNotification.parse_obj(LINE)
    out = json.loads(n.json(by_alias=True, exclude_unset=True))
    for key, value in LINE["attributes"].items():
        assert out["attributes"][key] == value


def test_rejects_an_unknown_kind():
    bad = {**LINE, "attributes": {**LINE["attributes"], "notificationKind": "NOPE"}}
    with pytest.raises(ValueError):
        GeneralNotification.parse_obj(bad)


def test_rejects_another_type_name():
    with pytest.raises(ValueError):
        GeneralNotification(type_name="WorkflowNotification")
