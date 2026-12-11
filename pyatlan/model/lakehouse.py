# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic.v1 import BaseModel, Extra, Field


class _LakehouseModel(BaseModel):
    class Config:
        extra = Extra.ignore
        allow_population_by_field_name = True


class LakehouseStatus(_LakehouseModel):
    """Whether the caller may query the tenant's lakehouse, and whether it is reachable."""

    available: bool = Field(
        default=False,
        description="Lakehouse compute is set up and reachable for this tenant.",
    )
    allowed: bool = Field(
        default=False,
        description="The caller holds the Lakehouse Query persona.",
    )
    catalog: str = Field(
        default="context_store", description="Catalog name to use in SQL."
    )
    catalog_alias: Optional[str] = Field(
        default=None,
        alias="catalogAlias",
        description="Internal catalog name. Never needed in SQL.",
    )


class LakehouseQueryResult(_LakehouseModel):
    """Result of a lakehouse SQL query run with the JSON format."""

    columns: List[str] = Field(
        default_factory=list, description="Column names, in result order."
    )
    rows: List[Dict[str, Any]] = Field(
        default_factory=list, description="One dict per row, keyed by column name."
    )
    row_count: int = Field(default=0, description="Number of rows returned.")
    truncated: bool = Field(
        default=False,
        description="True when the result was cut at max_rows or the JSON row cap.",
    )
    request_id: Optional[str] = Field(
        default=None, description="Quote this when reporting a problem."
    )
    exec_ms: Optional[int] = Field(
        default=None, description="Time the engine spent, in milliseconds."
    )
    gateway_ms: Optional[int] = Field(
        default=None, description="Total compute time, in milliseconds."
    )
