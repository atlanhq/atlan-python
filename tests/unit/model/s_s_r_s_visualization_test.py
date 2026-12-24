import pytest

from pyatlan.model.assets import SSRSVisualization
from tests.unit.model.constants import (
    SSRS_CONNECTION_QUALIFIED_NAME,
    SSRS_CONNECTOR_TYPE,
    SSRS_REPORT_NAME,
    SSRS_REPORT_PARENT_FOLDER_QUALIFIED_NAME,
    SSRS_REPORT_QUALIFIED_NAME,
    SSRS_REPORT_QUALIFIED_NAME_NO_FOLDER,
    SSRS_VISUALIZATION_NAME,
    SSRS_VISUALIZATION_QUALIFIED_NAME,
)


@pytest.mark.parametrize(
    "name, ssrs_report_qualified_name, message",
    [
        (None, SSRS_REPORT_QUALIFIED_NAME, "name is required"),
        (SSRS_VISUALIZATION_NAME, None, "ssrs_report_qualified_name is required"),
    ],
)
def test_creator_with_missing_parameters_raises_value_error(
    name, ssrs_report_qualified_name, message
):
    """Creator rejects a missing name or report qualifiedName."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualization.creator(
            name=name, ssrs_report_qualified_name=ssrs_report_qualified_name
        )


def test_creator_with_invalid_report_qualified_name_raises_value_error():
    """Creator rejects a report qualifiedName that is not inside a connection."""
    with pytest.raises(ValueError, match="Invalid ssrs_report_qualified_name"):
        SSRSVisualization.creator(
            name=SSRS_VISUALIZATION_NAME,
            ssrs_report_qualified_name=SSRS_CONNECTION_QUALIFIED_NAME,
        )


def test_creator():
    """Creator builds a visualization inside a foldered report."""
    sut = SSRSVisualization.creator(
        name=SSRS_VISUALIZATION_NAME,
        ssrs_report_qualified_name=SSRS_REPORT_QUALIFIED_NAME,
    )
    assert sut.name == SSRS_VISUALIZATION_NAME
    assert sut.qualified_name == SSRS_VISUALIZATION_QUALIFIED_NAME
    assert sut.connection_qualified_name == SSRS_CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == SSRS_CONNECTOR_TYPE
    assert sut.ssrs_report_qualified_name == SSRS_REPORT_QUALIFIED_NAME
    assert sut.ssrs_report_name == SSRS_REPORT_NAME
    assert (
        sut.ssrs_parent_folder_qualified_name
        == SSRS_REPORT_PARENT_FOLDER_QUALIFIED_NAME
    )
    assert sut.ssrs_report.unique_attributes == {
        "qualifiedName": SSRS_REPORT_QUALIFIED_NAME
    }


def test_creator_in_root_report():
    """A visualization directly under a report has no parent folder."""
    sut = SSRSVisualization.creator(
        name=SSRS_VISUALIZATION_NAME,
        ssrs_report_qualified_name=SSRS_REPORT_QUALIFIED_NAME_NO_FOLDER,
    )
    assert (
        sut.qualified_name == f"{SSRS_REPORT_QUALIFIED_NAME_NO_FOLDER}/MyVisualization"
    )
    assert sut.ssrs_parent_folder_qualified_name is None


def test_overload_creator():
    """Creator accepts an explicit connection qualifiedName."""
    sut = SSRSVisualization.creator(
        name=SSRS_VISUALIZATION_NAME,
        ssrs_report_qualified_name=SSRS_REPORT_QUALIFIED_NAME,
        connection_qualified_name=SSRS_CONNECTION_QUALIFIED_NAME,
    )
    assert sut.qualified_name == SSRS_VISUALIZATION_QUALIFIED_NAME
    assert sut.connection_qualified_name == SSRS_CONNECTION_QUALIFIED_NAME
    assert sut.connector_name == SSRS_CONNECTOR_TYPE


@pytest.mark.parametrize(
    "qualified_name, name, message",
    [
        (None, SSRS_VISUALIZATION_NAME, "qualified_name is required"),
        (SSRS_VISUALIZATION_QUALIFIED_NAME, None, "name is required"),
    ],
)
def test_create_for_modification_with_invalid_parameter_raises_value_error(
    qualified_name, name, message
):
    """Updater rejects a missing qualifiedName or name."""
    with pytest.raises(ValueError, match=message):
        SSRSVisualization.create_for_modification(
            qualified_name=qualified_name, name=name
        )


def test_trim_to_required():
    """trim_to_required keeps only the identifying fields."""
    sut = SSRSVisualization.create_for_modification(
        qualified_name=SSRS_VISUALIZATION_QUALIFIED_NAME, name=SSRS_VISUALIZATION_NAME
    ).trim_to_required()
    assert sut.qualified_name == SSRS_VISUALIZATION_QUALIFIED_NAME
    assert sut.name == SSRS_VISUALIZATION_NAME
