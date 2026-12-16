# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
from __future__ import annotations

import json
import os
import tempfile
import uuid
from typing import Any, Dict, Mapping, Optional, Tuple

import httpx
from httpx_retries import Retry

from pyatlan.client.transport import RETRY_EXTENSION
from pyatlan.errors import ERROR_CODE_FOR_HTTP_STATUS, ErrorCode
from pyatlan.model.lakehouse import LakehouseQueryResult, LakehouseStatus

ARROW_STREAM_CONTENT_TYPE = "application/vnd.apache.arrow.stream"
REQUEST_ID_HEADER = "X-Lakehouse-Request-Id"
FORMAT_JSON = "json"
FORMAT_ARROW_STREAM = "arrow_stream"
MAX_ROWS_LIMIT = 10_000_000
# The server allows a JSON query up to 3 minutes and an Arrow stream up to 5; the
# client must wait at least that long for the first byte.
MIN_READ_TIMEOUT_SECONDS = 330.0
_POOL_TIMEOUT_SECONDS = 30.0
# Arrow IPC end-of-stream marker: a continuation token followed by a zero length.
ARROW_END_OF_STREAM = b"\xff\xff\xff\xff\x00\x00\x00\x00"

# Each query runs on the server for up to its full time budget, so only failures
# that happened before it ran are retried: rate limits (honouring Retry-After) and
# failed connections. A 403 (no persona), a 504 (the query timed out) or a 5xx
# from the engine would only fail again, after running the query again.
LAKEHOUSE_RETRY = Retry(
    total=3,
    backoff_factor=1,
    status_forcelist=[429],
    allowed_methods=["GET", "POST"],
    retry_on_exceptions=[httpx.ConnectError, httpx.ConnectTimeout],
    respect_retry_after_header=True,
)


class LakehouseQuery:
    """Shared request building and response handling for the lakehouse SQL API."""

    @staticmethod
    def build_body(
        sql: str,
        namespace: Optional[str],
        max_rows: Optional[int],
        fmt: str,
    ) -> Dict[str, Any]:
        if not isinstance(sql, str) or not sql.strip():
            raise ErrorCode.MISSING_REQUIRED_QUERY_PARAM.exception_with_parameters(
                "the lakehouse", "sql"
            )
        if max_rows is not None and (
            isinstance(max_rows, bool)
            or not isinstance(max_rows, int)
            or not 1 <= max_rows <= MAX_ROWS_LIMIT
        ):
            raise ErrorCode.INVALID_PARAMETER_TYPE.exception_with_parameters(
                "max_rows", f"an integer from 1 to {MAX_ROWS_LIMIT:,}"
            )
        body: Dict[str, Any] = {"sql": sql, "format": fmt}
        if namespace:
            body["namespace"] = namespace
        if max_rows is not None:
            body["max_rows"] = max_rows
        return body

    @staticmethod
    def request_kwargs(
        params: Dict[str, Any], connect_timeout: float, read_timeout: float
    ) -> Dict[str, Any]:
        """Request options shared by every lakehouse call: its own retry policy,
        a request id, and a read timeout long enough for the server's limits."""
        params["headers"]["X-Atlan-Request-Id"] = str(uuid.uuid4())
        return {
            **params,
            "timeout": httpx.Timeout(
                None,
                connect=connect_timeout,
                read=max(read_timeout, MIN_READ_TIMEOUT_SECONDS),
                pool=_POOL_TIMEOUT_SECONDS,
            ),
            "extensions": {RETRY_EXTENSION: LAKEHOUSE_RETRY},
        }

    @staticmethod
    def parse_status(raw: Any) -> LakehouseStatus:
        return LakehouseStatus.parse_obj(raw or {})

    @staticmethod
    def parse_result(raw: Any) -> LakehouseQueryResult:
        return LakehouseQueryResult.parse_obj(raw or {})

    @staticmethod
    def check_complete(tail: bytes, headers: Mapping[str, str]) -> None:
        """Raise if an Arrow stream ended without its end-of-stream marker.

        The engine aborts a stream that fails part-way without the marker, and
        pyarrow would otherwise read what arrived as a complete, shorter result.
        """
        if tail != ARROW_END_OF_STREAM:
            request_id = headers.get(REQUEST_ID_HEADER, "")
            raise ErrorCode.ERROR_PASSTHROUGH.exception_with_parameters(
                "CG_STREAM_INCOMPLETE",
                "The Arrow stream ended before its end-of-stream marker, so the "
                "result is incomplete. Run the query again.",
                f"request_id={request_id}" if request_id else "",
            )

    @staticmethod
    def temp_file_for(file_path: str) -> Tuple[Any, str]:
        """An open temp file next to ``file_path``, renamed over it only on success."""
        directory = os.path.dirname(os.path.abspath(file_path))
        fd, temp_path = tempfile.mkstemp(
            dir=directory, prefix=f".{os.path.basename(file_path)}.", suffix=".part"
        )
        return os.fdopen(fd, "wb"), temp_path

    @staticmethod
    def raise_for_error(
        status_code: int, text: str, headers: Mapping[str, str]
    ) -> None:
        """Raise the pyatlan error for a failed call, from the server's error envelope."""
        code: Any = status_code
        request_id = headers.get(REQUEST_ID_HEADER, "")
        try:
            body = json.loads(text)
        except ValueError:
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, dict):
            code = detail.get("error") or status_code
            message = detail.get("message") or _first_line(text)
            request_id = detail.get("request_id") or request_id
        elif body is not None:
            message = _first_line(text)
        else:
            content_type = headers.get("Content-Type", "unknown content type")
            message = f"non-JSON response ({content_type}): {_first_line(text)}"
        causes = []
        if request_id:
            causes.append(f"request_id={request_id}")
        retry_after = headers.get("Retry-After")
        if retry_after:
            causes.append(f"retry_after={retry_after}s")
        if status_code not in ERROR_CODE_FOR_HTTP_STATUS:
            causes.append(f"http_status={status_code}")
        error = ERROR_CODE_FOR_HTTP_STATUS.get(status_code, ErrorCode.ERROR_PASSTHROUGH)
        raise error.exception_with_parameters(code, message, ", ".join(causes))


_MAX_MESSAGE = 200


def _first_line(text: str) -> str:
    """The first non-empty line of a response body, capped, so an HTML error page
    from a proxy does not flood the error message."""
    line = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    return line if len(line) <= _MAX_MESSAGE else line[:_MAX_MESSAGE] + "…"
