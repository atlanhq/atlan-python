import json

from pyatlan_v9.model.assets import GeneralNotification, WorkflowNotification

NESTED = {
    "typeName": "GeneralNotification",
    "attributes": {
        "qualifiedName": "default/notification/example-source/item-1/1700000000000",
        "name": "Accept the connection",
        "notificationRecipientUsers": ["example-user"],
        "notificationSource": "example-source",
        "notificationEvent": "WAITING_FOR_ACCEPTANCE",
        "notificationKind": "ACTION_REQUIRED",
        "notificationSeverity": "WARNING",
        "notificationCtaUrl": "/admin/example/item-1",
        "notificationCtaLabel": "Open",
    },
}


def test_round_trips_the_new_attributes():
    n = GeneralNotification.from_json(json.dumps(NESTED))
    assert n.notification_source == "example-source"
    assert n.notification_kind == "ACTION_REQUIRED"
    assert n.notification_cta_label == "Open"
    out = json.loads(n.to_json())
    assert out["typeName"] == "GeneralNotification"
    for key, value in NESTED["attributes"].items():
        assert out["attributes"][key] == value


def test_workflow_notification_inherits_the_new_attributes():
    w = WorkflowNotification(notification_severity="CRITICAL")
    assert json.loads(w.to_json())["attributes"]["notificationSeverity"] == "CRITICAL"
