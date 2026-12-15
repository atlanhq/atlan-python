# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
import json
import sys

import httpx
import pytest

from pyatlan.client.atlan import AtlanClient
from pyatlan.client.common.lakehouse import (
    ARROW_END_OF_STREAM,
    LAKEHOUSE_RETRY,
    MIN_READ_TIMEOUT_SECONDS,
)
from pyatlan.client.lakehouse import LakehouseClient
from pyatlan.client.transport import RETRY_EXTENSION
from pyatlan.errors import (
    ApiError,
    InvalidRequestError,
    PermissionError,
    RateLimitError,
)
from pyatlan.model.lakehouse import LakehouseQueryResult

BASE = "https://name.atlan.com"
QUERY_URL = f"{BASE}/api/sql/compute/v1/sql-queries"
STATUS_URL = f"{BASE}/api/sql/compute/v1/status"
ARROW_BYTES = b"ARROW" * 1000 + ARROW_END_OF_STREAM


def _error(status, code, message, headers=None):
    return httpx.Response(
        status,
        json={"detail": {"error": code, "message": message, "request_id": "req-9"}},
        headers=headers or {},
    )


def _arrow_stream(table):
    pa = pytest.importorskip("pyarrow")
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return sink.getvalue().to_pybytes()


@pytest.fixture()
def calls():
    return []


@pytest.fixture()
def client(calls):
    """A lakehouse client whose session is a plain httpx client over a fake server."""
    atlan = AtlanClient(base_url=BASE, api_key="abkj")

    def use(handler):
        def recording(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        atlan._session = httpx.Client(transport=httpx.MockTransport(recording))
        return atlan.lakehouse

    return use


@pytest.fixture()
def real_transport_client(calls):
    """A lakehouse client that keeps the SDK's retrying transport, over a fake server."""
    atlan = AtlanClient(base_url=BASE, api_key="abkj")

    def use(handler):
        def recording(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            return handler(request)

        atlan._session._transport._transport = httpx.MockTransport(recording)
        return atlan.lakehouse

    return use


def test_lakehouse_property_is_cached():
    atlan = AtlanClient(base_url=BASE, api_key="abkj")
    assert isinstance(atlan.lakehouse, LakehouseClient)
    assert atlan.lakehouse is atlan.lakehouse


def test_rejects_a_client_without_a_session():
    with pytest.raises(InvalidRequestError):
        LakehouseClient(client=object())


def test_status(client, calls):
    lakehouse = client(
        lambda r: httpx.Response(
            200,
            json={
                "available": True,
                "allowed": True,
                "catalog": "context_store",
                "catalogAlias": "alias",
            },
        )
    )
    status = lakehouse.status()
    assert status.allowed and status.available
    assert status.catalog == "context_store"
    assert status.catalog_alias == "alias"
    assert calls[0].method == "GET"
    assert str(calls[0].url) == STATUS_URL
    assert calls[0].headers["authorization"] == "Bearer abkj"


def test_every_call_sends_a_request_id_and_its_own_retry_policy(client, calls):
    lakehouse = client(lambda r: httpx.Response(200, json={}))
    lakehouse.query("SELECT 1")
    lakehouse.query("SELECT 2")
    ids = [c.headers["X-Atlan-Request-Id"] for c in calls]
    assert all(ids) and ids[0] != ids[1]
    assert calls[0].extensions[RETRY_EXTENSION] is LAKEHOUSE_RETRY


def test_query_sends_the_body_and_parses_rows(client, calls):
    lakehouse = client(
        lambda r: httpx.Response(
            200,
            json={
                "columns": ["asset_type", "n"],
                "rows": [{"asset_type": "Table", "n": 3}],
                "row_count": 1,
                "truncated": False,
                "request_id": "req-1",
                "exec_ms": 12,
                "gateway_ms": 20,
            },
        )
    )
    result = lakehouse.query("SELECT 1", namespace="gold", max_rows=10)
    assert isinstance(result, LakehouseQueryResult)
    assert result.rows == [{"asset_type": "Table", "n": 3}]
    assert result.row_count == 1 and result.request_id == "req-1"
    assert calls[0].method == "POST"
    assert str(calls[0].url) == QUERY_URL
    assert json.loads(calls[0].content) == {
        "sql": "SELECT 1",
        "format": "json",
        "namespace": "gold",
        "max_rows": 10,
    }


def test_query_omits_optional_fields(client, calls):
    lakehouse = client(lambda r: httpx.Response(200, json={}))
    lakehouse.query("SELECT 1")
    assert json.loads(calls[0].content) == {"sql": "SELECT 1", "format": "json"}


@pytest.mark.parametrize("sql", ["", "   ", None])
def test_query_needs_sql(client, calls, sql):
    lakehouse = client(lambda r: httpx.Response(200, json={}))
    with pytest.raises(InvalidRequestError):
        lakehouse.query(sql)
    assert calls == []


@pytest.mark.parametrize("max_rows", [0, -1, 10_000_001, True, 1.5])
def test_query_rejects_max_rows_out_of_range(client, calls, max_rows):
    lakehouse = client(lambda r: httpx.Response(200, json={}))
    with pytest.raises(InvalidRequestError, match="integer from 1 to 10,000,000"):
        lakehouse.query("SELECT 1", max_rows=max_rows)
    assert calls == []


def test_query_waits_for_slow_queries(client, calls):
    lakehouse = client(lambda r: httpx.Response(200, json={}))
    lakehouse._client.read_timeout = 5
    lakehouse.query("SELECT 1")
    assert calls[0].extensions["timeout"]["read"] == MIN_READ_TIMEOUT_SECONDS


def test_sql_error_carries_the_server_message(client):
    lakehouse = client(lambda r: _error(400, "CG_SQL_INVALID", 'column "x" not found'))
    with pytest.raises(InvalidRequestError) as err:
        lakehouse.query("SELECT x")
    text = str(err.value)
    assert "CG_SQL_INVALID" in text
    assert 'column "x" not found' in text
    assert "request_id=req-9" in text


def test_missing_persona_is_a_permission_error(client):
    lakehouse = client(lambda r: _error(403, "CG_FORBIDDEN", "no access"))
    with pytest.raises(PermissionError):
        lakehouse.query("SELECT 1")


def test_rate_limit_reports_retry_after(client):
    lakehouse = client(
        lambda r: _error(429, "CG_RATE_LIMITED", "slow down", {"Retry-After": "7"})
    )
    with pytest.raises(RateLimitError) as err:
        lakehouse.query("SELECT 1")
    assert "retry_after=7s" in str(err.value)


def test_unavailable_raises_instead_of_returning_nothing(client):
    lakehouse = client(lambda r: _error(503, "CG_AT_CAPACITY", "busy"))
    with pytest.raises(ApiError) as err:
        lakehouse.query("SELECT 1")
    assert "CG_AT_CAPACITY" in str(err.value)
    assert "http_status=503" in str(err.value)


def test_non_json_error_body_is_kept(client):
    lakehouse = client(lambda r: httpx.Response(502, text="bad gateway"))
    with pytest.raises(ApiError) as err:
        lakehouse.query("SELECT 1")
    assert "bad gateway" in str(err.value)


def test_an_html_error_page_is_cut_to_one_line(client):
    page = (
        "<!DOCTYPE html>\n<html><head><script>" + "x" * 5000 + "</script></head></html>"
    )
    lakehouse = client(
        lambda r: httpx.Response(
            404, text=page, headers={"Content-Type": "text/html; charset=UTF-8"}
        )
    )
    with pytest.raises(Exception) as err:
        lakehouse.query("SELECT 1")
    text = str(err.value)
    assert "non-JSON response (text/html; charset=UTF-8): <!DOCTYPE html>" in text
    assert "<script>" not in text and len(text) < 1000


def test_api_key_never_appears_in_errors(client):
    lakehouse = client(lambda r: _error(401, "CG_UNAUTHORIZED", "Sign in"))
    with pytest.raises(Exception) as err:
        lakehouse.query("SELECT 1")
    assert "abkj" not in str(err.value)


# --- retries, through the SDK's real retrying transport ---------------------


@pytest.mark.parametrize(
    "status, code, error_type",
    [
        (504, "CG_QUERY_TIMEOUT", ApiError),
        (403, "CG_FORBIDDEN", PermissionError),
        (500, "CG_INTERNAL_ERROR", ApiError),
        (502, "CG_SQL_EXECUTION_FAILED", ApiError),
        (503, "CG_AT_CAPACITY", ApiError),
    ],
)
def test_failures_after_the_query_ran_are_not_retried(
    real_transport_client, calls, status, code, error_type
):
    lakehouse = real_transport_client(lambda r: _error(status, code, "no"))
    with pytest.raises(error_type):
        lakehouse.query("SELECT 1")
    assert len(calls) == 1


def test_a_rate_limit_is_retried_after_retry_after(real_transport_client, calls):
    responses = iter(
        [
            _error(429, "CG_RATE_LIMITED", "slow down", {"Retry-After": "0"}),
            httpx.Response(200, json={"rows": [{"n": 1}], "row_count": 1}),
        ]
    )
    lakehouse = real_transport_client(lambda r: next(responses))
    assert lakehouse.query("SELECT 1").rows == [{"n": 1}]
    assert len(calls) == 2


def test_a_refused_connection_is_retried(real_transport_client, calls):
    attempts = []

    def flaky(request):
        attempts.append(1)
        if len(attempts) == 1:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, json={"row_count": 0})

    lakehouse = real_transport_client(flaky)
    assert lakehouse.query("SELECT 1").row_count == 0
    assert len(calls) == 2


def test_a_read_timeout_is_not_retried(real_transport_client, calls):
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)

    lakehouse = real_transport_client(slow)
    with pytest.raises(httpx.ReadTimeout):
        lakehouse.query("SELECT 1")
    assert len(calls) == 1


def test_other_calls_keep_the_client_retry_policy():
    atlan = AtlanClient(base_url=BASE, api_key="abkj")
    attempts = []

    def flaky(request):
        attempts.append(1)
        status = 503 if len(attempts) == 1 else 200
        return httpx.Response(status, json={}, headers={"Retry-After": "0"})

    atlan._session._transport._transport = httpx.MockTransport(flaky)
    atlan._session.get(f"{BASE}/api/meta/types/typedefs")
    assert len(attempts) == 2


# --- Arrow -------------------------------------------------------------------


def test_download_arrow_writes_the_stream(client, calls, tmp_path):
    lakehouse = client(
        lambda r: httpx.Response(
            200,
            content=ARROW_BYTES,
            headers={"Content-Type": "application/vnd.apache.arrow.stream"},
        )
    )
    target = tmp_path / "out.arrows"
    assert lakehouse.download_arrow("SELECT 1", str(target), max_rows=5) == str(target)
    assert target.read_bytes() == ARROW_BYTES
    assert list(tmp_path.iterdir()) == [target]
    body = json.loads(calls[0].content)
    assert body["format"] == "arrow_stream" and body["max_rows"] == 5
    assert "application/vnd.apache.arrow.stream" in calls[0].headers["Accept"]


@pytest.mark.parametrize(
    "response",
    [
        _error(400, "CG_SQL_INVALID", "bad"),
        _error(403, "CG_FORBIDDEN", "no"),
        _error(504, "CG_QUERY_TIMEOUT", "slow"),
    ],
)
def test_download_arrow_error_keeps_an_existing_file(client, tmp_path, response):
    lakehouse = client(lambda r: response)
    target = tmp_path / "out.arrows"
    target.write_bytes(b"previous result")
    with pytest.raises(Exception):
        lakehouse.download_arrow("SELECT 1", str(target))
    assert target.read_bytes() == b"previous result"
    assert list(tmp_path.iterdir()) == [target]


def test_download_arrow_error_creates_no_file(client, tmp_path):
    lakehouse = client(lambda r: _error(400, "CG_SQL_INVALID", "bad"))
    with pytest.raises(InvalidRequestError):
        lakehouse.download_arrow("SELEC 1", str(tmp_path / "out.arrows"))
    assert list(tmp_path.iterdir()) == []


def test_download_arrow_truncated_stream_raises_and_keeps_the_file(client, tmp_path):
    lakehouse = client(
        lambda r: httpx.Response(
            200, content=b"ARROW" * 100, headers={"X-Lakehouse-Request-Id": "req-7"}
        )
    )
    target = tmp_path / "out.arrows"
    target.write_bytes(b"previous result")
    with pytest.raises(ApiError, match="CG_STREAM_INCOMPLETE") as err:
        lakehouse.download_arrow("SELECT 1", str(target))
    assert "request_id=req-7" in str(err.value)
    assert target.read_bytes() == b"previous result"
    assert list(tmp_path.iterdir()) == [target]


def test_query_arrow_without_pyarrow_explains(client, monkeypatch):
    lakehouse = client(lambda r: httpx.Response(200, content=ARROW_BYTES))
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    monkeypatch.setitem(sys.modules, "pyarrow.ipc", None)
    with pytest.raises(ImportError, match="pip install pyarrow"):
        lakehouse.query_arrow("SELECT 1")


def test_query_arrow_returns_a_table(client):
    pa = pytest.importorskip("pyarrow")
    stream = _arrow_stream(pa.table({"asset_type": ["Table", "View"], "n": [3, 2]}))
    lakehouse = client(lambda r: httpx.Response(200, content=stream))
    result = lakehouse.query_arrow("SELECT 1")
    assert result.num_rows == 2
    assert result.column("asset_type").to_pylist() == ["Table", "View"]


def test_query_arrow_with_no_rows_is_an_empty_table(client):
    pa = pytest.importorskip("pyarrow")
    schema = pa.schema([("guid", pa.string())])
    stream = _arrow_stream(schema.empty_table())
    lakehouse = client(lambda r: httpx.Response(200, content=stream))
    result = lakehouse.query_arrow("SELECT 1")
    assert result.num_rows == 0
    assert result.column_names == ["guid"]


def test_query_arrow_truncated_stream_raises(client):
    pa = pytest.importorskip("pyarrow")
    stream = _arrow_stream(pa.table({"n": list(range(100))}))
    lakehouse = client(lambda r: httpx.Response(200, content=stream[:-8]))
    with pytest.raises(ApiError, match="CG_STREAM_INCOMPLETE"):
        lakehouse.query_arrow("SELECT 1")
