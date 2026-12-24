# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.


from __future__ import annotations

from typing import ClassVar, List, Optional, overload

from pydantic.v1 import Field, validator

from pyatlan.model.enums import AtlanConnectorType
from pyatlan.model.fields.atlan_fields import KeywordField, NumericField, RelationField
from pyatlan.utils import init_guid, validate_required_fields

from .s_s_r_s import SSRS


class SSRSVisualization(SSRS):
    """Description"""

    @overload
    @classmethod
    def creator(
        cls,
        *,
        name: str,
        ssrs_report_qualified_name: str,
    ) -> SSRSVisualization: ...

    @overload
    @classmethod
    def creator(
        cls,
        *,
        name: str,
        ssrs_report_qualified_name: str,
        connection_qualified_name: str,
    ) -> SSRSVisualization: ...

    @classmethod
    @init_guid
    def creator(
        cls,
        *,
        name: str,
        ssrs_report_qualified_name: str,
        connection_qualified_name: Optional[str] = None,
    ) -> SSRSVisualization:
        validate_required_fields(
            ["name", "ssrs_report_qualified_name"],
            [name, ssrs_report_qualified_name],
        )
        attributes = SSRSVisualization.Attributes.create(
            name=name,
            ssrs_report_qualified_name=ssrs_report_qualified_name,
            connection_qualified_name=connection_qualified_name,
        )
        return cls(attributes=attributes)

    type_name: str = Field(default="SSRSVisualization", allow_mutation=False)

    @validator("type_name")
    def validate_type_name(cls, v):
        if v != "SSRSVisualization":
            raise ValueError("must be SSRSVisualization")
        return v

    def __setattr__(self, name, value):
        if name in SSRSVisualization._convenience_properties:
            return object.__setattr__(self, name, value)
        super().__setattr__(name, value)

    SSRS_VISUALIZATION_PAGE_NAME: ClassVar[KeywordField] = KeywordField(
        "ssrsVisualizationPageName", "ssrsVisualizationPageName"
    )
    """
    Name of the page the visualization starts, which is the sheet name when the report is exported to Excel.
    """
    SSRS_VISUALIZATION_SECTION_INDEX: ClassVar[NumericField] = NumericField(
        "ssrsVisualizationSectionIndex", "ssrsVisualizationSectionIndex"
    )
    """
    Position, starting from 1, of the report section that holds the visualization.
    """

    SSRS_REPORT: ClassVar[RelationField] = RelationField("ssrsReport")
    """
    TBC
    """
    SSRS_VISUALIZATION_FIELDS: ClassVar[RelationField] = RelationField(
        "ssrsVisualizationFields"
    )
    """
    TBC
    """

    _convenience_properties: ClassVar[List[str]] = [
        "ssrs_visualization_page_name",
        "ssrs_visualization_section_index",
        "ssrs_report",
        "ssrs_visualization_fields",
    ]

    @property
    def ssrs_visualization_page_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.ssrs_visualization_page_name
        )

    @ssrs_visualization_page_name.setter
    def ssrs_visualization_page_name(self, ssrs_visualization_page_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization_page_name = ssrs_visualization_page_name

    @property
    def ssrs_visualization_section_index(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.ssrs_visualization_section_index
        )

    @ssrs_visualization_section_index.setter
    def ssrs_visualization_section_index(
        self, ssrs_visualization_section_index: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization_section_index = (
            ssrs_visualization_section_index
        )

    @property
    def ssrs_report(self) -> Optional[SSRSReport]:
        return None if self.attributes is None else self.attributes.ssrs_report

    @ssrs_report.setter
    def ssrs_report(self, ssrs_report: Optional[SSRSReport]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_report = ssrs_report

    @property
    def ssrs_visualization_fields(self) -> Optional[List[SSRSVisualizationField]]:
        return (
            None
            if self.attributes is None
            else self.attributes.ssrs_visualization_fields
        )

    @ssrs_visualization_fields.setter
    def ssrs_visualization_fields(
        self, ssrs_visualization_fields: Optional[List[SSRSVisualizationField]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.ssrs_visualization_fields = ssrs_visualization_fields

    class Attributes(SSRS.Attributes):
        ssrs_visualization_page_name: Optional[str] = Field(
            default=None, description=""
        )
        ssrs_visualization_section_index: Optional[int] = Field(
            default=None, description=""
        )
        ssrs_report: Optional[SSRSReport] = Field(
            default=None, description=""
        )  # relationship
        ssrs_visualization_fields: Optional[List[SSRSVisualizationField]] = Field(
            default=None, description=""
        )  # relationship

        @classmethod
        @init_guid
        def create(
            cls,
            *,
            name: str,
            ssrs_report_qualified_name: str,
            connection_qualified_name: Optional[str] = None,
        ) -> SSRSVisualization.Attributes:
            validate_required_fields(
                ["name", "ssrs_report_qualified_name"],
                [name, ssrs_report_qualified_name],
            )
            # A report qualifiedName is {connection}[/{folder}...]/{report}.
            parts = ssrs_report_qualified_name.split("/")
            if not connection_qualified_name:
                connection_qualified_name = "/".join(parts[:3])
            connection_depth = len(connection_qualified_name.split("/"))
            if len(
                parts
            ) <= connection_depth or not ssrs_report_qualified_name.startswith(
                f"{connection_qualified_name}/"
            ):
                raise ValueError("Invalid ssrs_report_qualified_name")
            connector_name = AtlanConnectorType.get_connector_name(
                connection_qualified_name
            )
            # atlan-ssrs-app strips spaces from each qualifiedName segment.
            folder_parts = parts[:-1]
            return SSRSVisualization.Attributes(
                name=name,
                qualified_name=f"{ssrs_report_qualified_name}/{name.replace(' ', '')}",
                connection_qualified_name=connection_qualified_name,
                connector_name=connector_name,
                ssrs_report_qualified_name=ssrs_report_qualified_name,
                ssrs_report_name=parts[-1],
                ssrs_parent_folder_qualified_name="/".join(folder_parts)
                if len(folder_parts) > connection_depth
                else None,
                ssrs_report=SSRSReport.ref_by_qualified_name(
                    ssrs_report_qualified_name
                ),
            )

    attributes: SSRSVisualization.Attributes = Field(
        default_factory=lambda: SSRSVisualization.Attributes(),
        description=(
            "Map of attributes in the instance and their values. "
            "The specific keys of this map will vary by type, "
            "so are described in the sub-types of this schema."
        ),
    )


from .s_s_r_s_report import SSRSReport  # noqa: E402, F401
from .s_s_r_s_visualization_field import SSRSVisualizationField  # noqa: E402, F401

SSRSVisualization.Attributes.update_forward_refs()
