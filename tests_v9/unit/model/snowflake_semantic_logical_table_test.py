import json

from pyatlan_v9.model import SnowflakeSemanticLogicalTable


def test_serialises_referenced_and_referencing_tables():
    table = SnowflakeSemanticLogicalTable(
        snowflake_semantic_referenced_tables=[
            SnowflakeSemanticLogicalTable(
                qualified_name="default/snowflake/1/db/s/v/A"
            ).relate()
        ],
        snowflake_semantic_referencing_tables=[
            SnowflakeSemanticLogicalTable(
                qualified_name="default/snowflake/1/db/s/v/B"
            ).relate()
        ],
    )
    payload = json.loads(table.to_json())

    relationships = payload["relationshipAttributes"]
    assert "snowflakeSemanticReferencedTables" in relationships
    assert "snowflakeSemanticReferencingTables" in relationships
    restored = SnowflakeSemanticLogicalTable.from_json(table.to_json())
    assert len(restored.snowflake_semantic_referenced_tables) == 1
    assert len(restored.snowflake_semantic_referencing_tables) == 1
