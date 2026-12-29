import json

from pyatlan.model.assets import SnowflakeSemanticLogicalTable


def test_serialises_referenced_and_referencing_tables():
    table = SnowflakeSemanticLogicalTable()
    table.snowflake_semantic_referenced_tables = [
        SnowflakeSemanticLogicalTable.ref_by_qualified_name(
            "default/snowflake/1/db/s/v/A"
        )
    ]
    table.snowflake_semantic_referencing_tables = [
        SnowflakeSemanticLogicalTable.ref_by_qualified_name(
            "default/snowflake/1/db/s/v/B"
        )
    ]
    attributes = json.loads(table.json(by_alias=True, exclude_unset=True))["attributes"]

    referenced = attributes["snowflakeSemanticReferencedTables"]
    referencing = attributes["snowflakeSemanticReferencingTables"]
    assert referenced[0]["uniqueAttributes"]["qualifiedName"].endswith("/A")
    assert referencing[0]["uniqueAttributes"]["qualifiedName"].endswith("/B")
    assert (
        SnowflakeSemanticLogicalTable.SNOWFLAKE_SEMANTIC_REFERENCED_TABLES.atlan_field_name
        == "snowflakeSemanticReferencedTables"
    )
