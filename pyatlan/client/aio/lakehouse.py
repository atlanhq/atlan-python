# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
from __future__ import annotations

import io
import logging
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

LOGGER = logging.getLogger(__name__)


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
        Runs one read-only statement and returns its rows as JSON. The server
        returns at most 1,000 rows as JSON: a larger ``max_rows`` is capped there
        and the result says ``truncated=True``.
        """
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_JSON)
        response = await self._send(LAKEHOUSE_SQL_QUERY, body)
        return LakehouseQuery.parse_result(response.json())

    async def query_arrow(
        self,
        sql: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> "pyarrow.Table":
        """
        Runs one read-only statement and returns the result as a ``pyarrow.Table``
        (up to 10,000,000 rows; no rows gives a table with its columns and no
        rows). Requires ``pyarrow``.
        """
        try:
            import pyarrow.ipc  # type: ignore[import-not-found, import-untyped, unused-ignore]
        except ImportError as err:
            raise ImportError(
                "query_arrow needs pyarrow: pip install pyarrow, "
                "or use download_arrow to save the stream to a file."
            ) from err
        buffer = io.BytesIO()
        await self._stream_arrow(sql, namespace, max_rows, buffer)
        buffer.seek(0)
        return pyarrow.ipc.open_stream(buffer).read_all()

    async def download_arrow(
        self,
        sql: str,
        file_path: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> str:
        """
        Runs one read-only statement and writes the Arrow IPC stream to a file as
        it arrives. The stream goes to a temporary file that is moved into place
        only once complete, so a failed query never leaves a partial file or
        changes an existing one. Returns ``file_path``.
        """
        sink, temp_path = LakehouseQuery.temp_file_for(file_path)
        try:
            with sink:
                await self._stream_arrow(sql, namespace, max_rows, sink)
            os.replace(temp_path, file_path)
        except BaseException:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise
        return file_path

    async def _stream_arrow(
        self,
        sql: str,
        namespace: Optional[str],
        max_rows: Optional[int],
        sink: Any,
    ) -> None:
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_ARROW_STREAM)
        path, kwargs = await self._prepare(LAKEHOUSE_SQL_QUERY, body)
        kwargs["headers"]["Accept"] = f"{ARROW_STREAM_CONTENT_TYPE}, application/json"
        async with self._client._async_session.stream(
            LAKEHOUSE_SQL_QUERY.method.value, path, **kwargs
        ) as response:
            LOGGER.debug("HTTP Status: %s", response.status_code)
            if response.status_code != LAKEHOUSE_SQL_QUERY.expected_status:
                await response.aread()
                LakehouseQuery.raise_for_error(
                    response.status_code, response.text, response.headers
                )
            tail = b""
            async for chunk in response.aiter_bytes():
                if chunk:
                    sink.write(chunk)
                    tail = (tail + chunk)[-8:]
            LakehouseQuery.check_complete(tail, response.headers)

    async def _send(self, api, body: Optional[Dict[str, Any]]):
        path, kwargs = await self._prepare(api, body)
        response = await self._client._async_session.request(
            api.method.value, path, **kwargs
        )
        LOGGER.debug("HTTP Status: %s", response.status_code)
        if response.status_code != api.expected_status:
            LakehouseQuery.raise_for_error(
                response.status_code, response.text, response.headers
            )
        return response

    async def _prepare(self, api, body: Optional[Dict[str, Any]]):
        path = self._client._create_path(api)
        params = await self._client._create_params(api, None, body)
        if LOGGER.isEnabledFor(logging.DEBUG):
            LOGGER.debug("Call         : %s %s", api.method, path)
        return path, LakehouseQuery.request_kwargs(
            params, self._client.connect_timeout, self._client.read_timeout
        )
