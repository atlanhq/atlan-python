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


class LakehouseClient:
    """
    Runs read-only SQL on the tenant's metadata lakehouse (the ``context_store``
    catalog), through Atlan's Lakehouse SQL API.

    The caller must hold the tenant's **Lakehouse Query** persona; for an API
    token, attach the persona to the token.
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
        rows as JSON. Results are capped at 1,000 rows; use :meth:`query_arrow`
        or :meth:`download_arrow` for more.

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
    ) -> Optional["pyarrow.Table"]:
        """
        Runs one read-only statement and returns the result as a ``pyarrow.Table``,
        streamed as Apache Arrow IPC (up to 10,000,000 rows). Requires ``pyarrow``.

        :param sql: the statement to run, in DuckDB SQL
        :param namespace: default schema for unqualified table names
        :param max_rows: return at most this many rows (1 to 10,000,000)
        :returns: the result table, or ``None`` when the query returned no rows
        :raises AtlanError: on any API communication issue, including SQL errors
        """
        try:
            import pyarrow.ipc  # type: ignore[import-not-found, import-untyped, unused-ignore]
        except ImportError as err:
            raise ImportError(
                "query_arrow needs pyarrow: pip install pyarrow, "
                "or use download_arrow to save the stream to a file."
            ) from err
        buffer = io.BytesIO()
        if not self._stream_arrow(sql, namespace, max_rows, buffer):
            return None
        buffer.seek(0)
        return pyarrow.ipc.open_stream(buffer).read_all()

    def download_arrow(
        self,
        sql: str,
        file_path: str,
        namespace: Optional[str] = None,
        max_rows: Optional[int] = None,
    ) -> Optional[str]:
        """
        Runs one read-only statement and writes the Arrow IPC stream to a file as
        it arrives, without holding the result in memory. Read the file with
        pyarrow, DuckDB or Polars.

        :param sql: the statement to run, in DuckDB SQL
        :param file_path: where to write the stream
        :param namespace: default schema for unqualified table names
        :param max_rows: return at most this many rows (1 to 10,000,000)
        :returns: ``file_path``, or ``None`` (and no file) when the query returned no rows
        :raises AtlanError: on any API communication issue, including SQL errors
        """
        with open(file_path, "wb") as sink:
            wrote = self._stream_arrow(sql, namespace, max_rows, sink)
        if not wrote:
            os.remove(file_path)
            return None
        return file_path

    def _stream_arrow(
        self,
        sql: str,
        namespace: Optional[str],
        max_rows: Optional[int],
        sink: Any,
    ) -> bool:
        body = LakehouseQuery.build_body(sql, namespace, max_rows, FORMAT_ARROW_STREAM)
        path, params = self._prepare(LAKEHOUSE_SQL_QUERY, body)
        params["headers"]["Accept"] = f"{ARROW_STREAM_CONTENT_TYPE}, application/json"
        with self._client._session.stream(
            LAKEHOUSE_SQL_QUERY.method.value,
            path,
            **params,
            timeout=self._timeout(),
        ) as response:
            if response.status_code == 204:
                return False
            if response.status_code != LAKEHOUSE_SQL_QUERY.expected_status:
                response.read()
                LakehouseQuery.raise_for_error(
                    response.status_code, response.text, response.headers
                )
            wrote = False
            for chunk in response.iter_bytes():
                if chunk:
                    sink.write(chunk)
                    wrote = True
            return wrote

    def _send(self, api, body: Optional[Dict[str, Any]]):
        path, params = self._prepare(api, body)
        response = self._client._session.request(
            api.method.value, path, **params, timeout=self._timeout()
        )
        if response.status_code != api.expected_status:
            LakehouseQuery.raise_for_error(
                response.status_code, response.text, response.headers
            )
        return response

    def _prepare(self, api, body: Optional[Dict[str, Any]]):
        path = self._client._create_path(api)
        params = self._client._create_params(api, None, body)
        return path, params

    def _timeout(self):
        return LakehouseQuery.timeout(
            self._client.connect_timeout, self._client.read_timeout
        )
