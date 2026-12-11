# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
import json

import httpx
import pytest

from pyatlan.client.aio.client import AsyncAtlanClient
from pyatlan.client.aio.lakehouse import AsyncLakehouseClient
from pyatlan.errors import InvalidRequestError, PermissionError

BASE = "https://test.atlan.com"


def _use(calls, handler):
    client = AsyncAtlanClient(base_url=BASE, api_key="test-api-key")

    def recording(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return handler(request)

    client._async_session = httpx.AsyncClient(transport=httpx.MockTransport(recording))
    return client.lakehouse


def test_lakehouse_property_is_cached():
    client = AsyncAtlanClient(base_url=BASE, api_key="test-api-key")
    assert isinstance(client.lakehouse, AsyncLakehouseClient)
    assert client.lakehouse is client.lakehouse


async def test_status():
    calls = []
    lakehouse = _use(
        calls, lambda r: httpx.Response(200, json={"available": True, "allowed": True})
    )
    status = await lakehouse.status()
    assert status.allowed and status.available
    assert str(calls[0].url) == f"{BASE}/api/sql/compute/v1/status"


async def test_query():
    calls = []
    lakehouse = _use(
        calls,
        lambda r: httpx.Response(
            200, json={"columns": ["n"], "rows": [{"n": 1}], "row_count": 1}
        ),
    )
    result = await lakehouse.query("SELECT 1 AS n", namespace="gold")
    assert result.rows == [{"n": 1}]
    assert json.loads(calls[0].content) == {
        "sql": "SELECT 1 AS n",
        "format": "json",
        "namespace": "gold",
    }


async def test_query_error():
    calls = []
    lakehouse = _use(
        calls,
        lambda r: httpx.Response(
            403,
            json={
                "detail": {"error": "CG_FORBIDDEN", "message": "no", "request_id": "r"}
            },
        ),
    )
    with pytest.raises(PermissionError) as err:
        await lakehouse.query("SELECT 1")
    assert "CG_FORBIDDEN" in str(err.value)


async def test_query_needs_sql():
    calls = []
    lakehouse = _use(calls, lambda r: httpx.Response(200, json={}))
    with pytest.raises(InvalidRequestError):
        await lakehouse.query(" ")
    assert calls == []


async def test_download_arrow(tmp_path):
    calls = []
    lakehouse = _use(calls, lambda r: httpx.Response(200, content=b"ARROW-BYTES"))
    target = tmp_path / "out.arrows"
    assert await lakehouse.download_arrow("SELECT 1", str(target)) == str(target)
    assert target.read_bytes() == b"ARROW-BYTES"
    assert json.loads(calls[0].content)["format"] == "arrow_stream"


async def test_download_arrow_empty(tmp_path):
    lakehouse = _use([], lambda r: httpx.Response(204))
    target = tmp_path / "out.arrows"
    assert await lakehouse.download_arrow("SELECT 1", str(target)) is None
    assert not target.exists()


async def test_query_arrow_returns_a_table():
    pa = pytest.importorskip("pyarrow")
    table = pa.table({"n": [1, 2, 3]})
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    lakehouse = _use(
        [], lambda r: httpx.Response(200, content=sink.getvalue().to_pybytes())
    )
    result = await lakehouse.query_arrow("SELECT 1")
    assert result.num_rows == 3
