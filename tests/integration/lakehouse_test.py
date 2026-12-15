# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
import pytest

from pyatlan.client.atlan import AtlanClient
from pyatlan.errors import AtlanError

COUNT_BY_TYPE = (
    "SELECT asset_type, COUNT(*) AS assets FROM context_store.gold.assets "
    "GROUP BY asset_type ORDER BY assets DESC LIMIT 5"
)


@pytest.fixture(scope="module")
def lakehouse(client: AtlanClient):
    status = client.lakehouse.status()
    if not (status.allowed and status.available):
        pytest.skip(
            "The test tenant does not let this token query the lakehouse "
            f"(allowed={status.allowed}, available={status.available})."
        )
    return client.lakehouse


def test_status(lakehouse):
    status = lakehouse.status()
    assert status.catalog == "context_store"


def test_query_json(lakehouse):
    result = lakehouse.query(COUNT_BY_TYPE)
    assert result.columns == ["asset_type", "assets"]
    assert 0 < result.row_count <= 5
    assert result.request_id


def test_query_arrow(lakehouse):
    pytest.importorskip("pyarrow")
    table = lakehouse.query_arrow(
        "SELECT guid FROM context_store.gold.assets", max_rows=100
    )
    assert table.column_names == ["guid"]
    assert table.num_rows <= 100


def test_download_arrow(lakehouse, tmp_path):
    target = tmp_path / "assets.arrows"
    path = lakehouse.download_arrow(
        "SELECT guid FROM context_store.gold.assets", str(target), max_rows=100
    )
    assert path == str(target)
    assert target.stat().st_size > 0


def test_invalid_sql_raises(lakehouse):
    # A missing table is CG_SQL_INVALID on remote microVM DuckDB and
    # 502 CG_SQL_EXECUTION_FAILED on other engines.
    with pytest.raises(AtlanError) as err:
        lakehouse.query("SELECT * FROM context_store.gold.no_such_table")
    text = str(err.value)
    assert "CG_SQL_INVALID" in text or "CG_SQL_EXECUTION_FAILED" in text
    assert "request_id=" in text
