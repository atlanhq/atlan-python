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


class LakehouseClient:
    """
    Runs read-only SQL on the tenant's metadata lakehouse (the ``context_store``
    catalog), through Atlan's Lakehouse SQL API.

    The caller must hold the tenant's **Lakehouse Query** persona; for an API
    token, attach the persona to the token.

    Calls use their own retry policy: only rate limits (429) and failed
    connections are retried, because any other failure would run the query again
    for nothing.
    """

    def __init__(self, client: Any):
        for attr in ("_session", "_create_path", "_create_params"):
            if not hasattr(client, attr):
                raise ErrorCode.INVALID_PARAMETER_TYPE.exception_with_parameters(
                    "client", "AtlanClient"
                )
        self._client = client

    def status(self) -> LakehouseStatus:
        """
        Whether you may query the lakehouse (``allowed``) and whether lakehouse
        compute is reachable for this tenant (``available``).

        :returns: the lakehouse status for the caller
        :raises AtlanError: on any API communication issue
        """
        return LakehouseQuery.parse_status(self._send(LAKEHOUSE_STATUS, None).json())

    def query(
        self,
        sql: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> LakehouseQueryResult:
        """
        Runs one read-only statement (SELECT, WITH or DESCRIBE) and returns its
        rows as JSON. The server returns at most 1,000 rows as JSON: a larger
        ``max_rows`` is capped there and the result says ``truncated=True``. Use
        :meth:`query_arrow` or :meth:`download_arrow` for more.

        :param sql: the statement to run, in DuckDB SQL
        :param namespace: default schema for unqualified table names, e.g. ``gold``
        :param max_rows: return at most this many rows (1 to 10,000,000)
        :returns: the columns, rows and request id of the result
        :raises AtlanError: on any API communication issue, including SQL errors
        """
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_JSON)
        return LakehouseQuery.parse_result(self._send(LAKEHOUSE_SQL_QUERY, body).json())

    def query_arrow(
        self,
        sql: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> "pyarrow.Table":
        """
        Runs one read-only statement and returns the result as a ``pyarrow.Table``,
        streamed as Apache Arrow IPC (up to 10,000,000 rows). A query with no rows
        returns a table with its columns and no rows. Requires ``pyarrow``.

        :param sql: the statement to run, in DuckDB SQL
        :param namespace: default schema for unqualified table names
        :param max_rows: return at most this many rows (1 to 10,000,000)
        :returns: the result table
        :raises AtlanError: on any API communication issue, including SQL errors,
            and when the stream ends before its end-of-stream marker
        """
        try:
            import pyarrow.ipc  # type: ignore[import-not-found, import-untyped, unused-ignore]
        except ImportError as err:
            raise ImportError(
                "query_arrow needs pyarrow: pip install pyarrow, "
                "or use download_arrow to save the stream to a file."
            ) from err
        buffer = io.BytesIO()
        self._stream_arrow(sql, namespace, max_rows, buffer)
        buffer.seek(0)
        return pyarrow.ipc.open_stream(buffer).read_all()

    def download_arrow(
        self,
        sql: str,
        file_path: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> str:
        """
        Runs one read-only statement and writes the Arrow IPC stream to a file as
        it arrives, without holding the result in memory. Read the file with
        pyarrow, DuckDB or Polars.

        The stream is written to a temporary file next to ``file_path`` and moved
        into place only once it is complete, so a failed query never leaves a
        partial file or changes an existing one.

        :param sql: the statement to run, in DuckDB SQL
        :param file_path: where to write the stream
        :param namespace: default schema for unqualified table names
        :param max_rows: return at most this many rows (1 to 10,000,000)
        :returns: ``file_path``
        :raises AtlanError: on any API communication issue, including SQL errors,
            and when the stream ends before its end-of-stream marker
        """
        sink, temp_path = LakehouseQuery.temp_file_for(file_path)
        try:
            with sink:
                self._stream_arrow(sql, namespace, max_rows, sink)
            os.replace(temp_path, file_path)
        except BaseException:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise
        return file_path

    def _stream_arrow(
        self,
        sql: str,
        namespace: Optional[str],
        max_rows: Optional[int],
        sink: Any,
    ) -> None:
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_ARROW_STREAM)
        path, kwargs = self._prepare(LAKEHOUSE_SQL_QUERY, body)
        kwargs["headers"]["Accept"] = f"{ARROW_STREAM_CONTENT_TYPE}, application/json"
        with self._client._session.stream(
            LAKEHOUSE_SQL_QUERY.method.value, path, **kwargs
        ) as response:
            LOGGER.debug("HTTP Status: %s", response.status_code)
            if response.status_code != LAKEHOUSE_SQL_QUERY.expected_status:
                response.read()
                LakehouseQuery.raise_for_error(
                    response.status_code, response.text, response.headers
                )
            tail = b""
            for chunk in response.iter_bytes():
                if chunk:
                    sink.write(chunk)
                    tail = (tail + chunk)[-8:]
            LakehouseQuery.check_complete(tail, response.headers)

    def _send(self, api, body: Optional[Dict[str, Any]]):
        path, kwargs = self._prepare(api, body)
        response = self._client._session.request(api.method.value, path, **kwargs)
        LOGGER.debug("HTTP Status: %s", response.status_code)
        if response.status_code != api.expected_status:
            LakehouseQuery.raise_for_error(
                response.status_code, response.text, response.headers
            )
        return response

    def _prepare(self, api, body: Optional[Dict[str, Any]]):
        path = self._client._create_path(api)
        params = self._client._create_params(api, None, body)
        if LOGGER.isEnabledFor(logging.DEBUG):
            LOGGER.debug("Call         : %s %s", api.method, path)
        return path, LakehouseQuery.request_kwargs(
            params, self._client.connect_timeout, self._client.read_timeout
        )
