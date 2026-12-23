# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.

"""Unit tests for SSRSVisualization model in pyatlan_v9.

The parity test uses the qualifiedName atlan-ssrs-app builds
(``{reportQN}/{name without spaces}``), so a creator change that would
re-key existing assets fails here.
"""

import json

import pytest

from pyatlan_v9.model import SSRSVisualization
from pyatlan_v9.model.serde import Serde

CONNECTION_QUALIFIED_NAME = "default/ssrs/1000000001"
FOLDER_QUALIFIED_NAME = f"{CONNECTION_QUALIFIED_NAME}/Atlan"
REPORT_QUALIFIED_NAME = f"{FOLDER_QUALIFIED_NAME}/SalesReport"
VISUALIZATION_NAME = "Sales Table"
VISUALIZATION_QUALIFIED_NAME = f"{REPORT_QUALIFIED_NAME}/SalesTable"


def test_creator_matches_app_qualified_name():
    """Mirror atlan-ssrs-app's map_visualization inputs and output."""
    sut = SSRSVisualization.creator(
        name="OrderTable",
        ssrs_report_qualified_name="default/ssrs/1000000001/Atlan/OrderDetailsbyCategory",
    )

    assert (
        sut.qualified_name
        == "default/ssrs/1000000001/Atlan/OrderDetailsbyCategory/OrderTable"
    )
    assert (
        sut.ssrs_report_qualified_name
        == "default/ssrs/1000000001/Atlan/OrderDetailsbyCategory"
    )
    assert sut.ssrs_report_name == "OrderDetailsbyCategory"
    assert sut.ssrs_parent_folder_qualified_name == "default/ssrs/1000000001/Atlan"
    sut.validate(for_creation=True)


@pytest.mark.parametrize(
    "name, report_qualified_name, message",
    [
        (None, REPORT_QUALIFIED_NAME, "name is required"),
        (" ", REPORT_QUALIFIED_NAME, "name cannot be blank"),
        (VISUALIZATION_NAME, None, "ssrs_report_qualified_name is required"),
        (VISUALIZATION_NAME, " ", "ssrs_report_qualified_name cannot be blank"),
        (
            VISUALIZATION_NAME,
            CONNECTION_QUALIFIED_NAME,
            "ssrs_report_qualified_name is invalid",
        ),
    ],
)
def test_creator_with_missing_parameters_raise_value_error(
    name: str, report_qualified_name: str, message: str
):
    """Test creator validates required parameters."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualization.creator(
            name=name, ssrs_report_qualified_name=report_qualified_name
        )


def test_creator_with_report_outside_connection_raises_value_error():
    """Test creator rejects a report that is not under the given connection."""
    with pytest.raises(ValueError, match="ssrs_report_qualified_name is invalid"):
        SSRSVisualization.creator(
            name=VISUALIZATION_NAME,
            ssrs_report_qualified_name=REPORT_QUALIFIED_NAME,
            connection_qualified_name="default/ssrs/999",
        )


def test_creator():
    """Test creator derives the connection and report from the report qn."""
    sut = SSRSVisualization.creator(
        name=VISUALIZATION_NAME, ssrs_report_qualified_name=REPORT_QUALIFIED_NAME
    )

    assert sut.name == VISUALIZATION_NAME
    assert sut.qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert sut.connection_qualified_name == CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == "ssrs"
    assert sut.ssrs_report_qualified_name == REPORT_QUALIFIED_NAME
    assert sut.ssrs_report_name == "SalesReport"
    assert sut.ssrs_parent_folder_qualified_name == FOLDER_QUALIFIED_NAME
    assert sut.ssrs_report.unique_attributes == {"qualifiedName": REPORT_QUALIFIED_NAME}
    sut.validate(for_creation=True)


def test_creator_in_root_report():
    """Test creator leaves the folder unset when the report is at the root."""
    sut = SSRSVisualization.creator(
        name=VISUALIZATION_NAME,
        ssrs_report_qualified_name=f"{CONNECTION_QUALIFIED_NAME}/SalesReport",
    )

    assert sut.qualified_name == f"{CONNECTION_QUALIFIED_NAME}/SalesReport/SalesTable"
    assert not sut.ssrs_parent_folder_qualified_name
    sut.validate(for_creation=True)


def test_overload_creator():
    """Test creator accepts an explicit connection qualified name."""
    sut = SSRSVisualization.creator(
        name=VISUALIZATION_NAME,
        ssrs_report_qualified_name=REPORT_QUALIFIED_NAME,
        connection_qualified_name=CONNECTION_QUALIFIED_NAME,
    )

    assert sut.qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert sut.connection_qualified_name == CONNECTION_QUALIFIED_NAME


@pytest.mark.parametrize(
    "qualified_name, name, message",
    [
        (None, VISUALIZATION_NAME, "qualified_name is required"),
        (VISUALIZATION_QUALIFIED_NAME, None, "name is required"),
    ],
)
def test_updater_with_invalid_parameter_raises_value_error(
    qualified_name: str, name: str, message: str
):
    """Test updater validates required parameters."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualization.updater(qualified_name=qualified_name, name=name)


def test_updater():
    """Test updater creates an SSRSVisualization for modification."""
    sut = SSRSVisualization.updater(
        qualified_name=VISUALIZATION_QUALIFIED_NAME, name=VISUALIZATION_NAME
    )

    assert sut.qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert sut.name == VISUALIZATION_NAME


def test_trim_to_required():
    """Test trim_to_required keeps only updater-required fields."""
    sut = SSRSVisualization.updater(
        qualified_name=VISUALIZATION_QUALIFIED_NAME, name=VISUALIZATION_NAME
    ).trim_to_required()

    assert sut.qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert sut.name == VISUALIZATION_NAME


def test_json_round_trip(serde: Serde):
    """Test the visualization attributes survive a nested JSON round trip."""
    sut = SSRSVisualization.creator(
        name=VISUALIZATION_NAME, ssrs_report_qualified_name=REPORT_QUALIFIED_NAME
    )
    sut.ssrs_visualization_page_name = "Summary"
    sut.ssrs_visualization_section_index = 2
    sut.ssrs_data_set_qualified_name = f"{REPORT_QUALIFIED_NAME}/SalesData"
    sut.ssrs_data_set_name = "SalesData"

    json_str = sut.to_json(nested=True, serde=serde)
    data = json.loads(json_str)
    restored = SSRSVisualization.from_json(json_str, serde=serde)

    assert data["typeName"] == "SSRSVisualization"
    assert data["attributes"]["ssrsVisualizationPageName"] == "Summary"
    assert data["attributes"]["ssrsVisualizationSectionIndex"] == 2
    assert restored.qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert restored.ssrs_visualization_page_name == "Summary"
    assert restored.ssrs_visualization_section_index == 2
    assert restored.ssrs_data_set_qualified_name == f"{REPORT_QUALIFIED_NAME}/SalesData"
    assert restored.ssrs_data_set_name == "SalesData"
    assert restored.ssrs_report_qualified_name == REPORT_QUALIFIED_NAME
    assert restored.ssrs_report.unique_attributes == {
        "qualifiedName": REPORT_QUALIFIED_NAME
    }
