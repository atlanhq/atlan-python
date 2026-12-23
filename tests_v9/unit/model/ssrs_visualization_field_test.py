# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.

"""Unit tests for SSRSVisualizationField model in pyatlan_v9.

The parity test uses the qualifiedName atlan-ssrs-app builds
(``{visualizationQN}/{name without spaces}``), so a creator change that would
re-key existing assets fails here.
"""

import json

import pytest

from pyatlan_v9.model import SSRSVisualizationField
from pyatlan_v9.model.serde import Serde

CONNECTION_QUALIFIED_NAME = "default/ssrs/1000000001"
FOLDER_QUALIFIED_NAME = f"{CONNECTION_QUALIFIED_NAME}/Atlan"
REPORT_QUALIFIED_NAME = f"{FOLDER_QUALIFIED_NAME}/SalesReport"
VISUALIZATION_QUALIFIED_NAME = f"{REPORT_QUALIFIED_NAME}/SalesTable"
FIELD_NAME = "Line Total"
FIELD_QUALIFIED_NAME = f"{VISUALIZATION_QUALIFIED_NAME}/LineTotal"


def test_creator_matches_app_qualified_name():
    """Mirror atlan-ssrs-app's map_visualization_field inputs and output."""
    sut = SSRSVisualizationField.creator(
        name="CustomerId",
        ssrs_visualization_qualified_name="default/ssrs/1000000001/Atlan/OrderDetailsbyCategory/OrderTable",
    )

    assert (
        sut.qualified_name
        == "default/ssrs/1000000001/Atlan/OrderDetailsbyCategory/OrderTable/CustomerId"
    )
    assert sut.ssrs_visualization_name == "OrderTable"
    assert (
        sut.ssrs_report_qualified_name
        == "default/ssrs/1000000001/Atlan/OrderDetailsbyCategory"
    )
    assert sut.ssrs_report_name == "OrderDetailsbyCategory"
    assert sut.ssrs_parent_folder_qualified_name == "default/ssrs/1000000001/Atlan"
    sut.validate(for_creation=True)


@pytest.mark.parametrize(
    "name, visualization_qualified_name, message",
    [
        (None, VISUALIZATION_QUALIFIED_NAME, "name is required"),
        (" ", VISUALIZATION_QUALIFIED_NAME, "name cannot be blank"),
        (FIELD_NAME, None, "ssrs_visualization_qualified_name is required"),
        (FIELD_NAME, " ", "ssrs_visualization_qualified_name cannot be blank"),
        (
            FIELD_NAME,
            f"{CONNECTION_QUALIFIED_NAME}/SalesReport",
            "ssrs_visualization_qualified_name is invalid",
        ),
    ],
)
def test_creator_with_missing_parameters_raise_value_error(
    name: str, visualization_qualified_name: str, message: str
):
    """Test creator validates required parameters."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualizationField.creator(
            name=name, ssrs_visualization_qualified_name=visualization_qualified_name
        )


def test_creator_with_visualization_outside_connection_raises_value_error():
    """Test creator rejects a visualization that is not under the given connection."""
    with pytest.raises(
        ValueError, match="ssrs_visualization_qualified_name is invalid"
    ):
        SSRSVisualizationField.creator(
            name=FIELD_NAME,
            ssrs_visualization_qualified_name=VISUALIZATION_QUALIFIED_NAME,
            connection_qualified_name="default/ssrs/999",
        )


def test_creator():
    """Test creator derives the connection, report and visualization from the visualization qn."""
    sut = SSRSVisualizationField.creator(
        name=FIELD_NAME, ssrs_visualization_qualified_name=VISUALIZATION_QUALIFIED_NAME
    )

    assert sut.name == FIELD_NAME
    assert sut.qualified_name == FIELD_QUALIFIED_NAME
    assert sut.connection_qualified_name == CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == "ssrs"
    assert sut.ssrs_visualization_qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert sut.ssrs_visualization_name == "SalesTable"
    assert sut.ssrs_report_qualified_name == REPORT_QUALIFIED_NAME
    assert sut.ssrs_report_name == "SalesReport"
    assert sut.ssrs_parent_folder_qualified_name == FOLDER_QUALIFIED_NAME
    assert sut.ssrs_visualization.unique_attributes == {
        "qualifiedName": VISUALIZATION_QUALIFIED_NAME
    }
    sut.validate(for_creation=True)


def test_creator_in_root_report():
    """Test creator leaves the folder unset when the report is at the root."""
    sut = SSRSVisualizationField.creator(
        name=FIELD_NAME,
        ssrs_visualization_qualified_name=f"{CONNECTION_QUALIFIED_NAME}/SalesReport/SalesTable",
    )

    assert sut.ssrs_report_qualified_name == f"{CONNECTION_QUALIFIED_NAME}/SalesReport"
    assert not sut.ssrs_parent_folder_qualified_name
    sut.validate(for_creation=True)


def test_overload_creator():
    """Test creator accepts an explicit connection qualified name."""
    sut = SSRSVisualizationField.creator(
        name=FIELD_NAME,
        ssrs_visualization_qualified_name=VISUALIZATION_QUALIFIED_NAME,
        connection_qualified_name=CONNECTION_QUALIFIED_NAME,
    )

    assert sut.qualified_name == FIELD_QUALIFIED_NAME
    assert sut.connection_qualified_name == CONNECTION_QUALIFIED_NAME


@pytest.mark.parametrize(
    "qualified_name, name, message",
    [
        (None, FIELD_NAME, "qualified_name is required"),
        (FIELD_QUALIFIED_NAME, None, "name is required"),
    ],
)
def test_updater_with_invalid_parameter_raises_value_error(
    qualified_name: str, name: str, message: str
):
    """Test updater validates required parameters."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualizationField.updater(qualified_name=qualified_name, name=name)


def test_updater():
    """Test updater creates an SSRSVisualizationField for modification."""
    sut = SSRSVisualizationField.updater(
        qualified_name=FIELD_QUALIFIED_NAME, name=FIELD_NAME
    )

    assert sut.qualified_name == FIELD_QUALIFIED_NAME
    assert sut.name == FIELD_NAME


def test_trim_to_required():
    """Test trim_to_required keeps only updater-required fields."""
    sut = SSRSVisualizationField.updater(
        qualified_name=FIELD_QUALIFIED_NAME, name=FIELD_NAME
    ).trim_to_required()

    assert sut.qualified_name == FIELD_QUALIFIED_NAME
    assert sut.name == FIELD_NAME


def test_json_round_trip(serde: Serde):
    """Test the visualization field attributes survive a nested JSON round trip."""
    expression = "=Sum(Fields!LineTotal.Value)"
    sut = SSRSVisualizationField.creator(
        name=FIELD_NAME, ssrs_visualization_qualified_name=VISUALIZATION_QUALIFIED_NAME
    )
    sut.ssrs_visualization_field_expression = expression
    sut.ssrs_visualization_field_ordinal_position = 3

    json_str = sut.to_json(nested=True, serde=serde)
    data = json.loads(json_str)
    restored = SSRSVisualizationField.from_json(json_str, serde=serde)

    assert data["typeName"] == "SSRSVisualizationField"
    assert data["attributes"]["ssrsVisualizationFieldExpression"] == expression
    assert data["attributes"]["ssrsVisualizationFieldOrdinalPosition"] == 3
    assert (
        data["attributes"]["ssrsVisualizationQualifiedName"]
        == VISUALIZATION_QUALIFIED_NAME
    )
    assert data["attributes"]["ssrsVisualizationName"] == "SalesTable"
    assert restored.qualified_name == FIELD_QUALIFIED_NAME
    assert restored.ssrs_visualization_field_expression == expression
    assert restored.ssrs_visualization_field_ordinal_position == 3
    assert restored.ssrs_visualization_qualified_name == VISUALIZATION_QUALIFIED_NAME
    assert restored.ssrs_visualization_name == "SalesTable"
    assert restored.ssrs_visualization.unique_attributes == {
        "qualifiedName": VISUALIZATION_QUALIFIED_NAME
    }
