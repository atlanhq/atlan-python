# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.


from __future__ import annotations

from typing import ClassVar, List, Optional, overload

from pydantic.v1 import Field, validator

from pyatlan.model.enums import AtlanConnectorType
from pyatlan.model.fields.atlan_fields import KeywordField, NumericField, RelationField
from pyatlan.utils import init_guid, validate_required_fields

from .s_s_r_s import SSRS


class SSRSVisualizationField(SSRS):
    """Description"""

    @overload
    @classmethod
    def creator(
        cls,
        *,
        name: str,
        ssrs_visualization_qualified_name: str,
    ) -> SSRSVisualizationField: ...

    @overload
    @classmethod
    def creator(
        cls,
        *,
        name: str,
        ssrs_visualization_qualified_name: str,
        connection_qualified_name: str,
    ) -> SSRSVisualizationField: ...

    @classmethod
    @init_guid
    def creator(
        cls,
        *,
        name: str,
        ssrs_visualization_qualified_name: str,
        connection_qualified_name: Optional[str] = None,
    ) -> SSRSVisualizationField:
        validate_required_fields(
            ["name", "ssrs_visualization_qualified_name"],
            [name, ssrs_visualization_qualified_name],
        )
        attributes = SSRSVisualizationField.Attributes.create(
            name=name,
            ssrs_visualization_qualified_name=ssrs_visualization_qualified_name,
            connection_qualified_name=connection_qualified_name,
        )
        return cls(attributes=attributes)

    type_name: str = Field(default="SSRSVisualizationField", allow_mutation=False)

    @validator("type_name")
    def validate_type_name(cls, v):
        if v != "SSRSVisualizationField":
            raise ValueError("must be SSRSVisualizationField")
        return v

    def __setattr__(self, name, value):
        if name in SSRSVisualizationField._convenience_properties:
            return object.__setattr__(self, name, value)
        super().__setattr__(name, value)

    SSRS_VISUALIZATION_FIELD_EXPRESSION: ClassVar[KeywordField] = KeywordField(
        "ssrsVisualizationFieldExpression", "ssrsVisualizationFieldExpression"
    )
    """
    Expression that produces the value of the field, exactly as written in the report.
    """
    SSRS_VISUALIZATION_FIELD_ORDINAL_POSITION: ClassVar[NumericField] = NumericField(
        "ssrsVisualizationFieldOrdinalPosition", "ssrsVisualizationFieldOrdinalPosition"
    )
    """
    Position, starting from 1, of the field within its visualization.
    """

    SSRS_VISUALIZATION: ClassVar[RelationField] = RelationField("ssrsVisualization")
    """
    TBC
    """

    _convenience_properties: ClassVar[List[str]] = [
        "ssrs_visualization_field_expression",
        "ssrs_visualization_field_ordinal_position",
        "ssrs_visualization",
    ]

    @property
    def ssrs_visualization_field_expression(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.ssrs_visualization_field_expression
        )

    @ssrs_visualization_field_expression.setter
    def ssrs_visualization_field_expression(
        self, ssrs_visualization_field_expression: Optional[str]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization_field_expression = (
            ssrs_visualization_field_expression
        )

    @property
    def ssrs_visualization_field_ordinal_position(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.ssrs_visualization_field_ordinal_position
        )

    @ssrs_visualization_field_ordinal_position.setter
    def ssrs_visualization_field_ordinal_position(
        self, ssrs_visualization_field_ordinal_position: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization_field_ordinal_position = (
            ssrs_visualization_field_ordinal_position
        )

    @property
    def ssrs_visualization(self) -> Optional[SSRSVisualization]:
        return None if self.attributes is None else self.attributes.ssrs_visualization

    @ssrs_visualization.setter
    def ssrs_visualization(self, ssrs_visualization: Optional[SSRSVisualization]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization = ssrs_visualization

    class Attributes(SSRS.Attributes):
        ssrs_visualization_field_expression: Optional[str] = Field(
            default=None, description=""
        )
        ssrs_visualization_field_ordinal_position: Optional[int] = Field(
            default=None, description=""
        )
        ssrs_visualization: Optional[SSRSVisualization] = Field(
            default=None, description=""
        )  # relationship

        @classmethod
        @init_guid
        def create(
            cls,
            *,
            name: str,
            ssrs_visualization_qualified_name: str,
            connection_qualified_name: Optional[str] = None,
        ) -> SSRSVisualizationField.Attributes:
            validate_required_fields(
                ["name", "ssrs_visualization_qualified_name"],
                [name, ssrs_visualization_qualified_name],
            )
            # A visualization qualifiedName is
            # {connection}[/{folder}...]/{report}/{visualization}.
            parts = ssrs_visualization_qualified_name.split("/")
            if not connection_qualified_name:
                connection_qualified_name = "/".join(parts[:3])
            connection_depth = len(connection_qualified_name.split("/"))
            if (
                len(parts) <= connection_depth + 1
                or not ssrs_visualization_qualified_name.startswith(
                    f"{connection_qualified_name}/"
                )
            ):
                raise ValueError("Invalid ssrs_visualization_qualified_name")
            connector_name = AtlanConnectorType.get_connector_name(
                connection_qualified_name
            )
            # atlan-ssrs-app strips spaces from each qualifiedName segment.
            report_parts = parts[:-1]
            folder_parts = parts[:-2]
            return SSRSVisualizationField.Attributes(
                name=name,
                qualified_name=f"{ssrs_visualization_qualified_name}/{name.replace(' ', '')}",
                connection_qualified_name=connection_qualified_name,
                connector_name=connector_name,
                ssrs_visualization_qualified_name=ssrs_visualization_qualified_name,
                ssrs_visualization_name=parts[-1],
                ssrs_report_qualified_name="/".join(report_parts),
                ssrs_report_name=report_parts[-1],
                ssrs_parent_folder_qualified_name="/".join(folder_parts)
                if len(folder_parts) > connection_depth
                else None,
                ssrs_visualization=SSRSVisualization.ref_by_qualified_name(
                    ssrs_visualization_qualified_name
                ),
            )

    attributes: SSRSVisualizationField.Attributes = Field(
        default_factory=lambda: SSRSVisualizationField.Attributes(),
        description=(
            "Map of attributes in the instance and their values. "
            "The specific keys of this map will vary by type, "
            "so are described in the sub-types of this schema."
        ),
    )


from .s_s_r_s_visualization import SSRSVisualization  # noqa: E402, F401

SSRSVisualizationField.Attributes.update_forward_refs()
