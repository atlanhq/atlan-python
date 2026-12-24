import pytest

from pyatlan.model.assets import SSRSVisualizationField
from tests.unit.model.constants import (
    SSRS_CONNECTION_QUALIFIED_NAME,
    SSRS_CONNECTOR_TYPE,
    SSRS_REPORT_NAME,
    SSRS_REPORT_PARENT_FOLDER_QUALIFIED_NAME,
    SSRS_REPORT_QUALIFIED_NAME,
    SSRS_VISUALIZATION_FIELD_NAME,
    SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME,
    SSRS_VISUALIZATION_QUALIFIED_NAME,
)


@pytest.mark.parametrize(
    "name, ssrs_visualization_qualified_name, message",
    [
        (None, SSRS_VISUALIZATION_QUALIFIED_NAME, "name is required"),
        (
            SSRS_VISUALIZATION_FIELD_NAME,
            None,
            "ssrs_visualization_qualified_name is required",
        ),
    ],
)
def test_creator_with_missing_parameters_raises_value_error(
    name, ssrs_visualization_qualified_name, message
):
    """Creator rejects a missing name or visualization qualifiedName."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualizationField.creator(
            name=name,
            ssrs_visualization_qualified_name=ssrs_visualization_qualified_name,
        )


def test_creator_with_invalid_visualization_qualified_name_raises_value_error():
    """Creator rejects a visualization qualifiedName that is too shallow."""
    with pytest.raises(ValueError, match="Invalid ssrs_visualization_qualified_name"):
        SSRSVisualizationField.creator(
            name=SSRS_VISUALIZATION_FIELD_NAME,
            ssrs_visualization_qualified_name=SSRS_CONNECTION_QUALIFIED_NAME,
        )


def test_creator():
    """Creator builds a field inside a visualization and derives its ancestry."""
    sut = SSRSVisualizationField.creator(
        name=SSRS_VISUALIZATION_FIELD_NAME,
        ssrs_visualization_qualified_name=SSRS_VISUALIZATION_QUALIFIED_NAME,
    )
    assert sut.name == SSRS_VISUALIZATION_FIELD_NAME
    assert sut.qualified_name == SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME
    assert sut.connection_qualified_name == SSRS_CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == SSRS_CONNECTOR_TYPE
    assert sut.ssrs_visualization_qualified_name == SSRS_VISUALIZATION_QUALIFIED_NAME
    assert sut.ssrs_visualization_name == "MyVisualization"
    assert sut.ssrs_report_qualified_name == SSRS_REPORT_QUALIFIED_NAME
    assert sut.ssrs_report_name == SSRS_REPORT_NAME
    assert (
        sut.ssrs_parent_folder_qualified_name
        == SSRS_REPORT_PARENT_FOLDER_QUALIFIED_NAME
    )
    assert sut.ssrs_visualization.unique_attributes == {
        "qualifiedName": SSRS_VISUALIZATION_QUALIFIED_NAME
    }


def test_overload_creator():
    """Creator accepts an explicit connection qualifiedName."""
    sut = SSRSVisualizationField.creator(
        name=SSRS_VISUALIZATION_FIELD_NAME,
        ssrs_visualization_qualified_name=SSRS_VISUALIZATION_QUALIFIED_NAME,
        connection_qualified_name=SSRS_CONNECTION_QUALIFIED_NAME,
    )
    assert sut.qualified_name == SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME
    assert sut.connection_qualified_name == SSRS_CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == SSRS_CONNECTOR_TYPE


@pytest.mark.parametrize(
    "qualified_name, name, message",
    [
        (None, SSRS_VISUALIZATION_FIELD_NAME, "qualified_name is required"),
        (SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME, None, "name is required"),
    ],
)
def test_create_for_modification_with_invalid_parameter_raises_value_error(
    qualified_name, name, message
):
    """Updater rejects a missing qualifiedName or name."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualizationField.create_for_modification(
            qualified_name=qualified_name, name=name
        )


def test_trim_to_required():
    """trim_to_required keeps only the identifying fields."""
    sut = SSRSVisualizationField.create_for_modification(
        qualified_name=SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME,
        name=SSRS_VISUALIZATION_FIELD_NAME,
    ).trim_to_required()
    assert sut.qualified_name == SSRS_VISUALIZATION_FIELD_QUALIFIED_NAME
    assert sut.name == SSRS_VISUALIZATION_FIELD_NAME
