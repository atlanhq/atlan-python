# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.

import random
from typing import Generator

import pytest

from pyatlan.client.atlan import AtlanClient
from pyatlan.model.assets import (
    Connection,
    SSRSReport,
    SSRSVisualization,
    SSRSVisualizationField,
)
from pyatlan.model.enums import AtlanConnectorType
from tests.integration.client import TestId, delete_asset
from tests.integration.connection_test import create_connection

MODULE_NAME = TestId.make_unique("SSRS")

CONNECTOR_TYPE = AtlanConnectorType.SSRS
# The report name has no space; the visualization and field names do, so the
# creators are exercised on stripping the space from each qualifiedName segment.
REPORT_NAME = f"report-{MODULE_NAME}"
VISUALIZATION_NAME = f"visualization {MODULE_NAME}"
VISUALIZATION_FIELD_NAME = f"field {MODULE_NAME}"


def _segment(name: str) -> str:
    return name.replace(" ", "")


@pytest.fixture(scope="module")
def connection(client: AtlanClient) -> Generator[Connection, None, None]:
    result = create_connection(
        client=client, name=MODULE_NAME, connector_type=CONNECTOR_TYPE
    )
    yield result
    delete_asset(client, guid=result.guid, asset_type=Connection)


@pytest.fixture(scope="module")
def report(
    client: AtlanClient, connection: Connection
) -> Generator[SSRSReport, None, None]:
    # SSRSReport has no creator in the v1 SDK, so build the parent directly.
    to_create = SSRSReport()
    to_create.name = REPORT_NAME
    to_create.qualified_name = f"{connection.qualified_name}/{_segment(REPORT_NAME)}"
    to_create.connection_qualified_name = connection.qualified_name
    to_create.connector_name = CONNECTOR_TYPE
    to_create.guid = str(-int(random.random() * 10000000000000000))  # noqa: S311
    result = client.asset.save(to_create).assets_created(asset_type=SSRSReport)[0]
    yield result
    delete_asset(client, guid=result.guid, asset_type=SSRSReport)


@pytest.fixture(scope="module")
def visualization(
    client: AtlanClient, report: SSRSReport
) -> Generator[SSRSVisualization, None, None]:
    assert report.qualified_name
    to_create = SSRSVisualization.creator(
        name=VISUALIZATION_NAME, ssrs_report_qualified_name=report.qualified_name
    )
    result = client.asset.save(to_create).assets_created(asset_type=SSRSVisualization)[
        0
    ]
    yield result
    delete_asset(client, guid=result.guid, asset_type=SSRSVisualization)


@pytest.fixture(scope="module")
def visualization_field(
    client: AtlanClient, visualization: SSRSVisualization
) -> Generator[SSRSVisualizationField, None, None]:
    assert visualization.qualified_name
    to_create = SSRSVisualizationField.creator(
        name=VISUALIZATION_FIELD_NAME,
        ssrs_visualization_qualified_name=visualization.qualified_name,
    )
    result = client.asset.save(to_create).assets_created(
        asset_type=SSRSVisualizationField
    )[0]
    yield result
    delete_asset(client, guid=result.guid, asset_type=SSRSVisualizationField)


def _retrieve(client, asset, asset_type, connection):
    retrieved = client.asset.get_by_guid(
        asset.guid, asset_type=asset_type, ignore_relationships=False
    )
    assert retrieved.qualified_name == asset.qualified_name
    assert retrieved.name == asset.name
    assert retrieved.connector_name == CONNECTOR_TYPE
    assert retrieved.connection_qualified_name == connection.qualified_name
    return retrieved


def test_report(client: AtlanClient, connection: Connection, report: SSRSReport):
    assert report.guid
    assert report.qualified_name == (
        f"{connection.qualified_name}/{_segment(REPORT_NAME)}"
    )
    _retrieve(client, report, SSRSReport, connection)


def test_visualization(
    client: AtlanClient,
    connection: Connection,
    report: SSRSReport,
    visualization: SSRSVisualization,
):
    assert visualization.qualified_name == (
        f"{report.qualified_name}/{_segment(VISUALIZATION_NAME)}"
    )
    assert visualization.ssrs_report_qualified_name == report.qualified_name
    assert visualization.ssrs_report_name == REPORT_NAME
    retrieved = _retrieve(client, visualization, SSRSVisualization, connection)
    assert retrieved.ssrs_report.guid == report.guid


def test_visualization_field(
    client: AtlanClient,
    connection: Connection,
    visualization: SSRSVisualization,
    visualization_field: SSRSVisualizationField,
):
    assert visualization_field.qualified_name == (
        f"{visualization.qualified_name}/{_segment(VISUALIZATION_FIELD_NAME)}"
    )
    assert (
        visualization_field.ssrs_visualization_qualified_name
        == visualization.qualified_name
    )
    assert visualization_field.ssrs_visualization_name == _segment(VISUALIZATION_NAME)
    retrieved = _retrieve(
        client, visualization_field, SSRSVisualizationField, connection
    )
    assert retrieved.ssrs_visualization.guid == visualization.guid
