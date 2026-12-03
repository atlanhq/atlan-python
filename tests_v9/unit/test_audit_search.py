# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.

"""
Unit tests for audit search using v9 (msgspec) request models.

Ported from tests/unit/test_audit_search.py — uses v9 AuditSearchRequest/DSL/Bool/Term
while keeping legacy AuditClient and AuditSearchResults (returned by client).
"""

from datetime import datetime, timezone
from json import load
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from pyatlan.client.common import ApiCaller
from pyatlan.client.common.audit import LOGGER
from pyatlan_v9.client.audit import V9AuditClient as AuditClient
from pyatlan_v9.errors import InvalidRequestError

# V9 result model — client returns this; needed for patching thresholds
# v9 request models (msgspec)
from pyatlan_v9.model.audit import AuditSearchRequest, AuditSearchResults
from pyatlan_v9.model.enums import SortOrder
from pyatlan_v9.model.search import DSL, Bool, SortItem, Term

SEARCH_RESPONSES_DIR = (
    Path(__file__).parent.parent.parent / "tests" / "unit" / "data" / "search_responses"
)
AUDIT_SEARCH_PAGING_JSON = "audit_search_paging.json"


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv("ATLAN_BASE_URL", "https://name.atlan.com")
    monkeypatch.setenv("ATLAN_API_KEY", "abkj")


@pytest.fixture(scope="module")
def mock_api_caller():
    return Mock(spec=ApiCaller)


@pytest.fixture()
def audit_search_paging_json():
    def load_json(filename):
        with (SEARCH_RESPONSES_DIR / filename).open() as input_file:
            return load(input_file)

    return load_json(AUDIT_SEARCH_PAGING_JSON)


def _assert_audit_search_results(
    results: AuditSearchResults, response_json, sorts, bulk=False
):
    first = response_json["entityAudits"][0]
    for audit in results:
        assert audit.entity_id == first["entityId"]
        assert audit.entity_qualified_name == first["entityQualifiedName"]
        assert audit.type_name == first["typeName"]
        expected_timestamp = datetime.fromtimestamp(
            first["timestamp"] / 1000, tz=timezone.utc
        )
        assert audit.timestamp == expected_timestamp
        expected_created = datetime.fromtimestamp(
            first["created"] / 1000, tz=timezone.utc
        )
        assert audit.created == expected_created
        assert audit.user == first["user"]
        assert audit.action == first["action"]

    assert results.total_count == response_json["totalCount"]
    assert results._bulk == bulk
    assert results._criteria.dsl.sort == sorts


@patch.object(LOGGER, "debug")
def test_audit_search_pagination(
    mock_logger, mock_api_caller, audit_search_paging_json
):
    client = AuditClient(mock_api_caller)
    mock_api_caller._call_api.side_effect = [
        audit_search_paging_json,
        audit_search_paging_json,
        {},
    ]

    # Test default pagination
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value="some-guid")]),
        sort=[],
        size=1,
        from_=0,
    )
    audit_search_request = AuditSearchRequest(dsl=dsl)
    response = client.search(criteria=audit_search_request, bulk=False)

    assert response and response.aggregations
    assert audit_search_paging_json["aggregations"] == response.aggregations
    expected_sorts = [SortItem(field="entityId", order=SortOrder.ASCENDING)]

    _assert_audit_search_results(response, audit_search_paging_json, expected_sorts)
    assert mock_api_caller._call_api.call_count == 3
    assert mock_logger.call_count == 0
    mock_api_caller.reset_mock()

    # Test bulk pagination
    mock_api_caller._call_api.side_effect = [
        audit_search_paging_json,
        audit_search_paging_json,
        {},
    ]
    audit_search_request = AuditSearchRequest(dsl=dsl)
    response = client.search(criteria=audit_search_request, bulk=True)
    expected_sorts = [
        SortItem(field="created", order=SortOrder.ASCENDING),
        SortItem(field="entityId", order=SortOrder.ASCENDING),
    ]

    _assert_audit_search_results(
        response, audit_search_paging_json, expected_sorts, bulk=True
    )
    # The call count will be 2 because
    # audit search entries are processed in the first API call.
    # In the second API call, self._entity_audits
    # becomes 0, which breaks the pagination.
    # This differs from offset-based pagination
    # where an additional API call is needed
    # to verify if the results are empty
    assert mock_api_caller._call_api.call_count == 2
    assert mock_logger.call_count == 1
    assert "Audit bulk search option is enabled." in mock_logger.call_args_list[0][0][0]
    mock_logger.reset_mock()
    mock_api_caller.reset_mock()

    # Test automatic bulk search conversion when exceeding threshold
    with patch.object(AuditSearchResults, "_MASS_EXTRACT_THRESHOLD", -1):
        mock_api_caller._call_api.side_effect = [
            # Extra call to re-fetch the first page
            # results with updated timestamp sorting
            audit_search_paging_json,
            audit_search_paging_json,
            audit_search_paging_json,
            {},
        ]
        audit_search_request = AuditSearchRequest(dsl=dsl)
        response = client.search(criteria=audit_search_request)
        _assert_audit_search_results(
            response, audit_search_paging_json, expected_sorts, bulk=False
        )
        assert mock_logger.call_count == 1
        assert mock_api_caller._call_api.call_count == 3
        assert (
            "Result size (%s) exceeds threshold (%s)"
            in mock_logger.call_args_list[0][0][0]
        )

        # Test exception for bulk=False with user-defined sorting and results exceeds the predefined threshold
        dsl.sort = dsl.sort + [SortItem(field="some-sort1", order=SortOrder.ASCENDING)]
        audit_search_request = AuditSearchRequest(dsl=dsl)
        with pytest.raises(
            InvalidRequestError,
            match=(
                "ATLAN-PYTHON-400-066 Unable to execute "
                "audit bulk search with user-defined sorting options. "
                "Suggestion: Please ensure that no sorting options are "
                "included in your audit search request when performing a bulk search."
            ),
        ):
            client.search(criteria=audit_search_request, bulk=False)

        # Test exception for bulk=True with user-defined sorting
        dsl.sort = dsl.sort + [SortItem(field="some-sort2", order=SortOrder.ASCENDING)]
        audit_search_request = AuditSearchRequest(dsl=dsl)
        with pytest.raises(
            InvalidRequestError,
            match=(
                "ATLAN-PYTHON-400-066 Unable to execute "
                "audit bulk search with user-defined sorting options. "
                "Suggestion: Please ensure that no sorting options are "
                "included in your audit search request when performing a bulk search."
            ),
        ):
            client.search(criteria=audit_search_request, bulk=True)

    mock_logger.reset_mock()
    mock_api_caller.reset_mock()


@pytest.mark.parametrize("bulk", [False, True])
@pytest.mark.parametrize("null_on_page", [1, 2])
def test_audit_search_reads_a_record_with_a_null_entity_qualified_name(
    mock_api_caller, audit_search_paging_json, bulk, null_on_page
):
    """Atlas can write an audit record with a null entityQualifiedName.
    That one record must not fail the page it is on, on the first page or a later one."""
    named = audit_search_paging_json["entityAudits"][0]
    unnamed = {
        **named,
        "entityId": "unnamed-guid",
        "eventKey": "unnamed-guid:1",
        "entityQualifiedName": None,
        "created": named["created"] + 1,
    }
    pages = [[named], [unnamed]] if null_on_page == 2 else [[unnamed], [named]]
    mock_api_caller._call_api.side_effect = [
        {"totalCount": 2, "entityAudits": records} for records in pages
    ] + [{}]
    client = AuditClient(mock_api_caller)
    dsl = DSL(
        query=Bool(filter=[Term(field="entityId", value="some-guid")]),
        sort=[],
        size=1,
        from_=0,
    )

    results = client.search(criteria=AuditSearchRequest(dsl=dsl), bulk=bulk)

    read = {audit.entity_id: audit.entity_qualified_name for audit in results}
    assert read == {
        named["entityId"]: named["entityQualifiedName"],
        "unnamed-guid": None,
    }
