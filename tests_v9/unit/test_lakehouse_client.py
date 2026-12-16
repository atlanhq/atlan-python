# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""
The v9 client reuses pyatlan's LakehouseClient on purpose: its results are plain
column/row data with no asset models to translate, so v9 users get the same
pydantic result types as v8 users.
"""

import json

import httpx

from pyatlan.client.lakehouse import LakehouseClient
from pyatlan.model.lakehouse import LakehouseQueryResult
from pyatlan_v9.client.atlan import AtlanClient

BASE = "https://name.atlan.com"


def test_v9_client_exposes_the_lakehouse_client():
    client = AtlanClient(base_url=BASE, api_key="abkj")
    assert isinstance(client.lakehouse, LakehouseClient)
    assert client.lakehouse is client.lakehouse


def test_v9_client_runs_a_query():
    client = AtlanClient(base_url=BASE, api_key="abkj")
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200, json={"columns": ["n"], "rows": [{"n": 1}], "row_count": 1}
        )

    client._session = httpx.Client(transport=httpx.MockTransport(handler))
    result = client.lakehouse.query("SELECT 1 AS n", namespace="gold")
    assert isinstance(result, LakehouseQueryResult)
    assert result.rows == [{"n": 1}]
    assert str(calls[0].url) == f"{BASE}/api/sql/compute/v1/sql-queries"
    assert json.loads(calls[0].content)["namespace"] == "gold"
    assert calls[0].headers["authorization"] == "Bearer abkj"
