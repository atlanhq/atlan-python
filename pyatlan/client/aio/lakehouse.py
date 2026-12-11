# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
from __future__ import annotations

import io
import os
from typing import TYPE_CHECKING, Any, Dict, Optional

from pyatlan.client.common.lakehouse import (
    ARROW_STREAM_CONTENT_TYPE,
    FORMAT_ARROW_STREAM,
    FORMAT_JSON,
    LakehouseQuery,
)
from pyatlan.client.constants import LAKEHOUSE_SQL_QUERY, LAKEHOUSE_STATUS
from pyatlan.errors import ErrorCode
from pyatlan.model.lakehouse import LakehouseQueryResult, LakehouseStatus

if TYPE_CHECKING:
    import pyarrow  # type: ignore[import-not-found, import-untyped, unused-ignore]


class AsyncLakehouseClient:
    """
    Async client for running read-only SQL on the tenant's metadata lakehouse,
    with the same API as :class:`pyatlan.client.lakehouse.LakehouseClient`.
    """

    def __init__(self, client: Any):
        for attr in ("_async_session", "_create_path", "_create_params"):
            if not hasattr(client, attr):
                raise ErrorCode.INVALID_PARAMETER_TYPE.exception_with_parameters(
                    "client", "AsyncAtlanClient"
                )
        self._client = client

    async def status(self) -> LakehouseStatus:
        """
        Whether you may query the lakehouse (``allowed``) and whether lakehouse
        compute is reachable for this tenant (``available``).
        """
        response = await self._send(LAKEHOUSE_STATUS, None)
        return LakehouseQuery.parse_status(response.json())

    async def query(
        self,
        sql: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> LakehouseQueryResult:
        """
        Runs one read-only statement and returns its rows as JSON (at most 1,000).
        """
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_JSON)
        response = await self._send(LAKEHOUSE_SQL_QUERY, body)
        return LakehouseQuery.parse_result(response.json())

    async def query_arrow(
        self,
        sql: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> Optional["pyarrow.Table"]:
        """
        Runs one read-only statement and returns the result as a ``pyarrow.Table``
        (up to 10,000,000 rows), or ``None`` when it returned no rows. Requires ``pyarrow``.
        """
        try:
            import pyarrow.ipc  # type: ignore[import-not-found, import-untyped, unused-ignore]
        except ImportError as err:
            raise ImportError(
                "query_arrow needs pyarrow: pip install pyarrow, "
                "or use download_arrow to save the stream to a file."
            ) from err
        buffer = io.BytesIO()
        if not await self._stream_arrow(sql, namespace, max_rows, buffer):
            return None
        buffer.seek(0)
        return pyarrow.ipc.open_stream(buffer).read_all()

    async def download_arrow(
        self,
        sql: str,
        file_path: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> Optional[str]:
        """
        Runs one read-only statement and writes the Arrow IPC stream to a file as
        it arrives. Returns ``file_path``, or ``None`` (and no file) when the query
        returned no rows.
        """
        with open(file_path, "wb") as sink:
            wrote = await self._stream_arrow(sql, namespace, max_rows, sink)
        if not wrote:
            os.remove(file_path)
            return None
        return file_path

    async def _stream_arrow(
        self,
        sql: str,
        namespace: Optional[str],
        max_rows: Optional[int],
        sink: Any,
    ) -> bool:
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_ARROW_STREAM)
        path, params = await self._prepare(LAKEHOUSE_SQL_QUERY, body)
        params["headers"]["Accept"] = f"{ARROW_STREAM_CONTENT_TYPE}, application/json"
        async with self._client._async_session.stream(
            LAKEHOUSE_SQL_QUERY.method.value,
            path,
            **params,
            timeout=self._timeout(),
        ) as response:
            if response.status_code == 204:
                return False
            if response.status_code != LAKEHOUSE_SQL_QUERY.expected_status:
                await response.aread()
                LakehouseQuery.raise_for_error(
                    response.status_code, response.text, response.headers
                )
            wrote = False
            async for chunk in response.aiter_bytes():
                if chunk:
                    sink.write(chunk)
                    wrote = True
            return wrote

    async def _send(self, api, body: Optional[Dict[str, Any]]):
        path, params = await self._prepare(api, body)
        response = await self._client._async_session.request(
            api.method.value, path, **params, timeout=self._timeout()
        )
        if response.status_code != api.expected_status:
            LakehouseQuery.raise_for_error(
                response.status_code, response.text, response.headers
            )
        return response

    async def _prepare(self, api, body: Optional[Dict[str, Any]]):
        path = self._client._create_path(api)
        params = await self._client._create_params(api, None, body)
        return path, params

    def _timeout(self):
        return LakehouseQuery.timeout(
            self._client.connect_timeout, self._client.read_timeout
        )
