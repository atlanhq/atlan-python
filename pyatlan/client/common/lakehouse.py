# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
from __future__ import annotations

import json
from typing import Any, Dict, Mapping, Optional

import httpx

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
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                max_rows, "max_rows", f"range of 1 to {MAX_ROWS_LIMIT:,}"
            )
        body: Dict[str, Any] = {"sql": sql, "format": fmt}
        if namespace:
            body["namespace"] = namespace
        if max_rows is not None:
            body["max_rows"] = max_rows
        return body

    @staticmethod
    def timeout(connect_timeout: float, read_timeout: float) -> httpx.Timeout:
        return httpx.Timeout(
            None,
            connect=connect_timeout,
            read=max(read_timeout, MIN_READ_TIMEOUT_SECONDS),
            pool=_POOL_TIMEOUT_SECONDS,
        )

    @staticmethod
    def parse_status(raw: Any) -> LakehouseStatus:
        return LakehouseStatus.parse_obj(raw or {})

    @staticmethod
    def parse_result(raw: Any) -> LakehouseQueryResult:
        return LakehouseQueryResult.parse_obj(raw or {})

    @staticmethod
    def raise_for_error(
        status_code: int, text: str, headers: Mapping[str, str]
    ) -> None:
        """Raise the pyatlan error for a failed call, from the server's error envelope."""
        code: Any = status_code
        message = text or ""
        request_id = headers.get(REQUEST_ID_HEADER, "")
        try:
            detail = json.loads(text).get("detail")
        except (ValueError, AttributeError):
            detail = None
        if isinstance(detail, dict):
            code = detail.get("error") or status_code
            message = detail.get("message") or message
            request_id = detail.get("request_id") or request_id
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
