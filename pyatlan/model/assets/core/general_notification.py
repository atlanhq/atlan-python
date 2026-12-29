# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.


from __future__ import annotations

from datetime import datetime  # noqa: F401
from typing import ClassVar, List, Optional, Set  # noqa: F401

from pydantic.v1 import Field, validator

from pyatlan.model.enums import (  # noqa: F401
    NotificationKind,
    NotificationSeverity,
    NotificationState,
)
from pyatlan.model.structs import NotificationExternalReference  # noqa: F401

from .notification import Notification

# The names above resolve the annotations GeneralNotification.Attributes
# inherits from Notification.Attributes when its forward refs are updated.


class GeneralNotification(Notification):
    """
    Notification from any Atlan service or app that needs nothing beyond what every notification has: a headline, a body, a severity and an optional call to action.
    """  # noqa: E501

    type_name: str = Field(default="GeneralNotification", allow_mutation=False)

    @validator("type_name")
    def validate_type_name(cls, v):
        if v != "GeneralNotification":
            raise ValueError("must be GeneralNotification")
        return v

    def __setattr__(self, name, value):
        if name in GeneralNotification._convenience_properties:
            return object.__setattr__(self, name, value)
        super().__setattr__(name, value)

    _convenience_properties: ClassVar[List[str]] = []

    class Attributes(Notification.Attributes):
        pass

    attributes: GeneralNotification.Attributes = Field(
        default_factory=lambda: GeneralNotification.Attributes(),
        description=(
            "Map of attributes in the instance and their values. "
            "The specific keys of this map will vary by type, "
            "so are described in the sub-types of this schema."
        ),
    )
