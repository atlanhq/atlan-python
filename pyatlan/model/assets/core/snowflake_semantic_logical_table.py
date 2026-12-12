# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.


from __future__ import annotations

from datetime import datetime
from typing import ClassVar, Dict, List, Optional, Set

from pydantic.v1 import Field, validator

from pyatlan.model.fields.atlan_fields import (
    BooleanField,
    KeywordField,
    KeywordTextField,
    NumericField,
    RelationField,
    TextField,
)

from .semantic_entity import SemanticEntity


class SnowflakeSemanticLogicalTable(SemanticEntity):
    """Description"""

    type_name: str = Field(
        default="SnowflakeSemanticLogicalTable", allow_mutation=False
    )

    @validator("type_name")
    def validate_type_name(cls, v):
        if v != "SnowflakeSemanticLogicalTable":
            raise ValueError("must be SnowflakeSemanticLogicalTable")
        return v

    def __setattr__(self, name, value):
        if name in SnowflakeSemanticLogicalTable._convenience_properties:
            return object.__setattr__(self, name, value)
        super().__setattr__(name, value)

    SNOWFLAKE_SEMANTIC_VIEW_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "snowflakeSemanticViewQualifiedName", "snowflakeSemanticViewQualifiedName"
    )
    """
    Unique name of the semantic view in which this logical table exists.
    """
    SNOWFLAKE_SEMANTIC_VIEW_NAME: ClassVar[KeywordField] = KeywordField(
        "snowflakeSemanticViewName", "snowflakeSemanticViewName"
    )
    """
    Simple name of the semantic view in which this logical table exists.
    """
    SNOWFLAKE_SEMANTIC_TABLE_PRIMARY_KEYS: ClassVar[KeywordField] = KeywordField(
        "snowflakeSemanticTablePrimaryKeys", "snowflakeSemanticTablePrimaryKeys"
    )
    """
    Comma separated list of primary key columns for the logical table.
    """
    SNOWFLAKE_SEMANTIC_TABLE_UNIQUE_KEYS: ClassVar[KeywordField] = KeywordField(
        "snowflakeSemanticTableUniqueKeys", "snowflakeSemanticTableUniqueKeys"
    )
    """
    Unique key columns for the logical table.
    """
    SNOWFLAKE_SEMANTIC_TABLE_DISTINCT_RANGES: ClassVar[KeywordField] = KeywordField(
        "snowflakeSemanticTableDistinctRanges", "snowflakeSemanticTableDistinctRanges"
    )
    """
    Distinct ranges defined for the logical table.
    """
    CATALOG_DATASET_GUID: ClassVar[KeywordField] = KeywordField(
        "catalogDatasetGuid", "catalogDatasetGuid"
    )
    """
    Unique identifier of the dataset this asset belongs to.
    """
    SEMANTIC_EXPRESSION: ClassVar[KeywordField] = KeywordField(
        "semanticExpression", "semanticExpression"
    )
    """
    Column name or SQL expression for the semantic field.
    """
    SEMANTIC_TYPE: ClassVar[KeywordField] = KeywordField("semanticType", "semanticType")
    """
    Detailed type of the semantic field (e.g., type of measure, type of dimension, or type of entity).
    """
    SEMANTIC_SYNONYMS: ClassVar[KeywordField] = KeywordField(
        "semanticSynonyms", "semanticSynonyms"
    )
    """
    Alternative names or terms for the semantic field.
    """
    SEMANTIC_SAMPLE_VALUES: ClassVar[TextField] = TextField(
        "semanticSampleValues", "semanticSampleValues"
    )
    """
    Sample values for the semantic field.
    """
    SEMANTIC_ACCESS_MODIFIER: ClassVar[KeywordField] = KeywordField(
        "semanticAccessModifier", "semanticAccessModifier"
    )
    """
    Access level for the semantic field (e.g., public_access/private_access).
    """
    SEMANTIC_DATA_TYPE: ClassVar[KeywordField] = KeywordField(
        "semanticDataType", "semanticDataType"
    )
    """
    Data type of the semantic field.
    """
    SEMANTIC_LABELS: ClassVar[KeywordField] = KeywordField(
        "semanticLabels", "semanticLabels"
    )
    """
    Labels associated with the semantic field.
    """
    QUERY_COUNT: ClassVar[NumericField] = NumericField("queryCount", "queryCount")
    """
    Number of times this asset has been queried.
    """
    QUERY_USER_COUNT: ClassVar[NumericField] = NumericField(
        "queryUserCount", "queryUserCount"
    )
    """
    Number of unique users who have queried this asset.
    """
    QUERY_USER_MAP: ClassVar[KeywordField] = KeywordField(
        "queryUserMap", "queryUserMap"
    )
    """
    Map of unique users who have queried this asset to the number of times they have queried it.
    """
    QUERY_COUNT_UPDATED_AT: ClassVar[NumericField] = NumericField(
        "queryCountUpdatedAt", "queryCountUpdatedAt"
    )
    """
    Time (epoch) at which the query count was last updated, in milliseconds.
    """
    DATABASE_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "databaseName", "databaseName.keyword", "databaseName"
    )
    """
    Simple name of the database in which this SQL asset exists, or empty if it does not exist within a database.
    """
    DATABASE_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "databaseQualifiedName", "databaseQualifiedName"
    )
    """
    Unique name of the database in which this SQL asset exists, or empty if it does not exist within a database.
    """
    SCHEMA_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "schemaName", "schemaName.keyword", "schemaName"
    )
    """
    Simple name of the schema in which this SQL asset exists, or empty if it does not exist within a schema.
    """
    SCHEMA_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "schemaQualifiedName", "schemaQualifiedName"
    )
    """
    Unique name of the schema in which this SQL asset exists, or empty if it does not exist within a schema.
    """
    TABLE_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "tableName", "tableName.keyword", "tableName"
    )
    """
    Simple name of the table in which this SQL asset exists, or empty if it does not exist within a table.
    """
    TABLE_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "tableQualifiedName", "tableQualifiedName"
    )
    """
    Unique name of the table in which this SQL asset exists, or empty if it does not exist within a table.
    """
    VIEW_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "viewName", "viewName.keyword", "viewName"
    )
    """
    Simple name of the view in which this SQL asset exists, or empty if it does not exist within a view.
    """
    VIEW_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "viewQualifiedName", "viewQualifiedName"
    )
    """
    Unique name of the view in which this SQL asset exists, or empty if it does not exist within a view.
    """
    CALCULATION_VIEW_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "calculationViewName", "calculationViewName.keyword", "calculationViewName"
    )
    """
    Simple name of the calculation view in which this SQL asset exists, or empty if it does not exist within a calculation view.
    """  # noqa: E501
    CALCULATION_VIEW_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "calculationViewQualifiedName", "calculationViewQualifiedName"
    )
    """
    Unique name of the calculation view in which this SQL asset exists, or empty if it does not exist within a calculation view.
    """  # noqa: E501
    IS_PROFILED: ClassVar[BooleanField] = BooleanField("isProfiled", "isProfiled")
    """
    Whether this asset has been profiled (true) or not (false).
    """
    LAST_PROFILED_AT: ClassVar[NumericField] = NumericField(
        "lastProfiledAt", "lastProfiledAt"
    )
    """
    Time (epoch) at which this asset was last profiled, in milliseconds.
    """
    SQL_AI_MODEL_CONTEXT_QUALIFIED_NAME: ClassVar[KeywordField] = KeywordField(
        "sqlAIModelContextQualifiedName", "sqlAIModelContextQualifiedName"
    )
    """
    Unique name of the context in which the model versions exist, or empty if it does not exist within an AI model context.
    """  # noqa: E501
    SQL_IS_SECURE: ClassVar[BooleanField] = BooleanField("sqlIsSecure", "sqlIsSecure")
    """
    Whether this asset is secure (true) or not (false).
    """
    SQL_HAS_AI_INSIGHTS: ClassVar[BooleanField] = BooleanField(
        "sqlHasAiInsights", "sqlHasAiInsights"
    )
    """
    Whether this asset has any AI insights data available.
    """
    SQL_AI_INSIGHTS_LAST_ANALYZED_AT: ClassVar[NumericField] = NumericField(
        "sqlAiInsightsLastAnalyzedAt", "sqlAiInsightsLastAnalyzedAt"
    )
    """
    Time (epoch) at which this asset was last analyzed for AI insights, in milliseconds.
    """
    SQL_AI_INSIGHTS_POPULAR_BUSINESS_QUESTION_COUNT: ClassVar[NumericField] = (
        NumericField(
            "sqlAiInsightsPopularBusinessQuestionCount",
            "sqlAiInsightsPopularBusinessQuestionCount",
        )
    )
    """
    Number of popular business questions associated with this asset.
    """
    SQL_AI_INSIGHTS_POPULAR_JOIN_COUNT: ClassVar[NumericField] = NumericField(
        "sqlAiInsightsPopularJoinCount", "sqlAiInsightsPopularJoinCount"
    )
    """
    Number of popular join patterns associated with this asset.
    """
    SQL_AI_INSIGHTS_POPULAR_FILTER_COUNT: ClassVar[NumericField] = NumericField(
        "sqlAiInsightsPopularFilterCount", "sqlAiInsightsPopularFilterCount"
    )
    """
    Number of popular filter patterns associated with this asset.
    """
    SQL_AI_INSIGHTS_RELATIONSHIP_COUNT: ClassVar[NumericField] = NumericField(
        "sqlAiInsightsRelationshipCount", "sqlAiInsightsRelationshipCount"
    )
    """
    Number of relationship insights associated with this asset.
    """
    SQL_COALESCE_LAST_RUN_STATUS: ClassVar[KeywordField] = KeywordField(
        "sqlCoalesceLastRunStatus", "sqlCoalesceLastRunStatus"
    )
    """
    Status of the Coalesce run. One of: success, failure, cancelled, or skipped.
    """
    SQL_COALESCE_NODE_STATUS: ClassVar[KeywordField] = KeywordField(
        "sqlCoalesceNodeStatus", "sqlCoalesceNodeStatus"
    )
    """
    Status of the Coalesce node for a given run.
    """
    SQL_COALESCE_LAST_RUN_AT: ClassVar[NumericField] = NumericField(
        "sqlCoalesceLastRunAt", "sqlCoalesceLastRunAt"
    )
    """
    Time (epoch) at which the Coalesce node that materialized this asset last ran, in milliseconds.
    """
    SQL_COALESCE_NODE_TYPE: ClassVar[KeywordField] = KeywordField(
        "sqlCoalesceNodeType", "sqlCoalesceNodeType"
    )
    """
    Type of the Coalesce node.
    """
    SQL_COALESCE_ENVIRONMENT_ID: ClassVar[KeywordField] = KeywordField(
        "sqlCoalesceEnvironmentId", "sqlCoalesceEnvironmentId"
    )
    """
    Identifier of the Coalesce environment.
    """
    SQL_COALESCE_ENVIRONMENT_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "sqlCoalesceEnvironmentName",
        "sqlCoalesceEnvironmentName.keyword",
        "sqlCoalesceEnvironmentName",
    )
    """
    Name of the Coalesce environment.
    """
    SQL_COALESCE_PROJECT_ID: ClassVar[KeywordField] = KeywordField(
        "sqlCoalesceProjectId", "sqlCoalesceProjectId"
    )
    """
    Identifier of the Coalesce project.
    """
    SQL_COALESCE_PROJECT_NAME: ClassVar[KeywordTextField] = KeywordTextField(
        "sqlCoalesceProjectName",
        "sqlCoalesceProjectName.keyword",
        "sqlCoalesceProjectName",
    )
    """
    Name of the Coalesce project.
    """
    SQL_SHARE_QUALIFIED_NAMES: ClassVar[KeywordField] = KeywordField(
        "sqlShareQualifiedNames", "sqlShareQualifiedNames"
    )
    """
    Qualified names of data shares this asset is granted to.
    """

    SNOWFLAKE_SEMANTIC_METRICS: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticMetrics"
    )
    """
    TBC
    """
    DBT_SOURCES: ClassVar[RelationField] = RelationField("dbtSources")
    """
    TBC
    """
    SQL_DBT_MODELS: ClassVar[RelationField] = RelationField("sqlDbtModels")
    """
    TBC
    """
    SQL_INSIGHT_INCOMING_JOINS: ClassVar[RelationField] = RelationField(
        "sqlInsightIncomingJoins"
    )
    """
    TBC
    """
    SNOWFLAKE_BASE_TABLE: ClassVar[RelationField] = RelationField("snowflakeBaseTable")
    """
    TBC
    """
    SNOWFLAKE_SEMANTIC_DIMENSIONS: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticDimensions"
    )
    """
    TBC
    """
    SNOWFLAKE_SEMANTIC_FACTS: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticFacts"
    )
    """
    TBC
    """
    SQL_INSIGHT_BUSINESS_QUESTIONS: ClassVar[RelationField] = RelationField(
        "sqlInsightBusinessQuestions"
    )
    """
    TBC
    """
    DBT_MODELS: ClassVar[RelationField] = RelationField("dbtModels")
    """
    TBC
    """
    SQL_INSIGHT_OUTGOING_JOINS: ClassVar[RelationField] = RelationField(
        "sqlInsightOutgoingJoins"
    )
    """
    TBC
    """
    SNOWFLAKE_SEMANTIC_LOGICAL_TABLES: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticLogicalTables"
    )
    """
    TBC
    """
    SNOWFLAKE_SEMANTIC_REFERENCED_TABLES: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticReferencedTables"
    )
    """
    Logical tables this logical table joins to, as the side holding the foreign keys.
    """
    SNOWFLAKE_SEMANTIC_REFERENCING_TABLES: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticReferencingTables"
    )
    """
    Logical tables that join to this logical table, which is the referenced side.
    """
    DBT_TESTS: ClassVar[RelationField] = RelationField("dbtTests")
    """
    TBC
    """
    SNOWFLAKE_SEMANTIC_VIEW: ClassVar[RelationField] = RelationField(
        "snowflakeSemanticView"
    )
    """
    TBC
    """
    SQL_DBT_SOURCES: ClassVar[RelationField] = RelationField("sqlDBTSources")
    """
    TBC
    """
    DBT_SEED_ASSETS: ClassVar[RelationField] = RelationField("dbtSeedAssets")
    """
    TBC
    """

    _convenience_properties: ClassVar[List[str]] = [
        "snowflake_semantic_view_qualified_name",
        "snowflake_semantic_view_name",
        "snowflake_semantic_table_primary_keys",
        "snowflake_semantic_table_unique_keys",
        "snowflake_semantic_table_distinct_ranges",
        "catalog_dataset_guid",
        "semantic_expression",
        "semantic_type",
        "semantic_synonyms",
        "semantic_sample_values",
        "semantic_access_modifier",
        "semantic_data_type",
        "semantic_labels",
        "query_count",
        "query_user_count",
        "query_user_map",
        "query_count_updated_at",
        "database_name",
        "database_qualified_name",
        "schema_name",
        "schema_qualified_name",
        "table_name",
        "table_qualified_name",
        "view_name",
        "view_qualified_name",
        "calculation_view_name",
        "calculation_view_qualified_name",
        "is_profiled",
        "last_profiled_at",
        "sql_a_i_model_context_qualified_name",
        "sql_is_secure",
        "sql_has_ai_insights",
        "sql_ai_insights_last_analyzed_at",
        "sql_ai_insights_popular_business_question_count",
        "sql_ai_insights_popular_join_count",
        "sql_ai_insights_popular_filter_count",
        "sql_ai_insights_relationship_count",
        "sql_coalesce_last_run_status",
        "sql_coalesce_node_status",
        "sql_coalesce_last_run_at",
        "sql_coalesce_node_type",
        "sql_coalesce_environment_id",
        "sql_coalesce_environment_name",
        "sql_coalesce_project_id",
        "sql_coalesce_project_name",
        "sql_share_qualified_names",
        "snowflake_semantic_metrics",
        "dbt_sources",
        "sql_dbt_models",
        "sql_insight_incoming_joins",
        "snowflake_base_table",
        "snowflake_semantic_dimensions",
        "snowflake_semantic_facts",
        "sql_insight_business_questions",
        "dbt_models",
        "sql_insight_outgoing_joins",
        "snowflake_semantic_logical_tables",
        "snowflake_semantic_referenced_tables",
        "snowflake_semantic_referencing_tables",
        "dbt_tests",
        "snowflake_semantic_view",
        "sql_dbt_sources",
        "dbt_seed_assets",
    ]

    @property
    def snowflake_semantic_view_qualified_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_view_qualified_name
        )

    @snowflake_semantic_view_qualified_name.setter
    def snowflake_semantic_view_qualified_name(
        self, snowflake_semantic_view_qualified_name: Optional[str]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_view_qualified_name = (
            snowflake_semantic_view_qualified_name
        )

    @property
    def snowflake_semantic_view_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_view_name
        )

    @snowflake_semantic_view_name.setter
    def snowflake_semantic_view_name(self, snowflake_semantic_view_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_view_name = snowflake_semantic_view_name

    @property
    def snowflake_semantic_table_primary_keys(self) -> Optional[Set[str]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_table_primary_keys
        )

    @snowflake_semantic_table_primary_keys.setter
    def snowflake_semantic_table_primary_keys(
        self, snowflake_semantic_table_primary_keys: Optional[Set[str]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_table_primary_keys = (
            snowflake_semantic_table_primary_keys
        )

    @property
    def snowflake_semantic_table_unique_keys(self) -> Optional[Set[str]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_table_unique_keys
        )

    @snowflake_semantic_table_unique_keys.setter
    def snowflake_semantic_table_unique_keys(
        self, snowflake_semantic_table_unique_keys: Optional[Set[str]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_table_unique_keys = (
            snowflake_semantic_table_unique_keys
        )

    @property
    def snowflake_semantic_table_distinct_ranges(self) -> Optional[Set[str]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_table_distinct_ranges
        )

    @snowflake_semantic_table_distinct_ranges.setter
    def snowflake_semantic_table_distinct_ranges(
        self, snowflake_semantic_table_distinct_ranges: Optional[Set[str]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_table_distinct_ranges = (
            snowflake_semantic_table_distinct_ranges
        )

    @property
    def catalog_dataset_guid(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.catalog_dataset_guid

    @catalog_dataset_guid.setter
    def catalog_dataset_guid(self, catalog_dataset_guid: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.catalog_dataset_guid = catalog_dataset_guid

    @property
    def semantic_expression(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.semantic_expression

    @semantic_expression.setter
    def semantic_expression(self, semantic_expression: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_expression = semantic_expression

    @property
    def semantic_type(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.semantic_type

    @semantic_type.setter
    def semantic_type(self, semantic_type: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_type = semantic_type

    @property
    def semantic_synonyms(self) -> Optional[Set[str]]:
        return None if self.attributes is None else self.attributes.semantic_synonyms

    @semantic_synonyms.setter
    def semantic_synonyms(self, semantic_synonyms: Optional[Set[str]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_synonyms = semantic_synonyms

    @property
    def semantic_sample_values(self) -> Optional[Set[str]]:
        return (
            None if self.attributes is None else self.attributes.semantic_sample_values
        )

    @semantic_sample_values.setter
    def semantic_sample_values(self, semantic_sample_values: Optional[Set[str]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_sample_values = semantic_sample_values

    @property
    def semantic_access_modifier(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.semantic_access_modifier
        )

    @semantic_access_modifier.setter
    def semantic_access_modifier(self, semantic_access_modifier: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_access_modifier = semantic_access_modifier

    @property
    def semantic_data_type(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.semantic_data_type

    @semantic_data_type.setter
    def semantic_data_type(self, semantic_data_type: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_data_type = semantic_data_type

    @property
    def semantic_labels(self) -> Optional[Set[str]]:
        return None if self.attributes is None else self.attributes.semantic_labels

    @semantic_labels.setter
    def semantic_labels(self, semantic_labels: Optional[Set[str]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.semantic_labels = semantic_labels

    @property
    def query_count(self) -> Optional[int]:
        return None if self.attributes is None else self.attributes.query_count

    @query_count.setter
    def query_count(self, query_count: Optional[int]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.query_count = query_count

    @property
    def query_user_count(self) -> Optional[int]:
        return None if self.attributes is None else self.attributes.query_user_count

    @query_user_count.setter
    def query_user_count(self, query_user_count: Optional[int]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.query_user_count = query_user_count

    @property
    def query_user_map(self) -> Optional[Dict[str, int]]:
        return None if self.attributes is None else self.attributes.query_user_map

    @query_user_map.setter
    def query_user_map(self, query_user_map: Optional[Dict[str, int]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.query_user_map = query_user_map

    @property
    def query_count_updated_at(self) -> Optional[datetime]:
        return (
            None if self.attributes is None else self.attributes.query_count_updated_at
        )

    @query_count_updated_at.setter
    def query_count_updated_at(self, query_count_updated_at: Optional[datetime]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.query_count_updated_at = query_count_updated_at

    @property
    def database_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.database_name

    @database_name.setter
    def database_name(self, database_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.database_name = database_name

    @property
    def database_qualified_name(self) -> Optional[str]:
        return (
            None if self.attributes is None else self.attributes.database_qualified_name
        )

    @database_qualified_name.setter
    def database_qualified_name(self, database_qualified_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.database_qualified_name = database_qualified_name

    @property
    def schema_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.schema_name

    @schema_name.setter
    def schema_name(self, schema_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.schema_name = schema_name

    @property
    def schema_qualified_name(self) -> Optional[str]:
        return (
            None if self.attributes is None else self.attributes.schema_qualified_name
        )

    @schema_qualified_name.setter
    def schema_qualified_name(self, schema_qualified_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.schema_qualified_name = schema_qualified_name

    @property
    def table_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.table_name

    @table_name.setter
    def table_name(self, table_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.table_name = table_name

    @property
    def table_qualified_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.table_qualified_name

    @table_qualified_name.setter
    def table_qualified_name(self, table_qualified_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.table_qualified_name = table_qualified_name

    @property
    def view_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.view_name

    @view_name.setter
    def view_name(self, view_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.view_name = view_name

    @property
    def view_qualified_name(self) -> Optional[str]:
        return None if self.attributes is None else self.attributes.view_qualified_name

    @view_qualified_name.setter
    def view_qualified_name(self, view_qualified_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.view_qualified_name = view_qualified_name

    @property
    def calculation_view_name(self) -> Optional[str]:
        return (
            None if self.attributes is None else self.attributes.calculation_view_name
        )

    @calculation_view_name.setter
    def calculation_view_name(self, calculation_view_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.calculation_view_name = calculation_view_name

    @property
    def calculation_view_qualified_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.calculation_view_qualified_name
        )

    @calculation_view_qualified_name.setter
    def calculation_view_qualified_name(
        self, calculation_view_qualified_name: Optional[str]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.calculation_view_qualified_name = (
            calculation_view_qualified_name
        )

    @property
    def is_profiled(self) -> Optional[bool]:
        return None if self.attributes is None else self.attributes.is_profiled

    @is_profiled.setter
    def is_profiled(self, is_profiled: Optional[bool]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.is_profiled = is_profiled

    @property
    def last_profiled_at(self) -> Optional[datetime]:
        return None if self.attributes is None else self.attributes.last_profiled_at

    @last_profiled_at.setter
    def last_profiled_at(self, last_profiled_at: Optional[datetime]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.last_profiled_at = last_profiled_at

    @property
    def sql_a_i_model_context_qualified_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_a_i_model_context_qualified_name
        )

    @sql_a_i_model_context_qualified_name.setter
    def sql_a_i_model_context_qualified_name(
        self, sql_a_i_model_context_qualified_name: Optional[str]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_a_i_model_context_qualified_name = (
            sql_a_i_model_context_qualified_name
        )

    @property
    def sql_is_secure(self) -> Optional[bool]:
        return None if self.attributes is None else self.attributes.sql_is_secure

    @sql_is_secure.setter
    def sql_is_secure(self, sql_is_secure: Optional[bool]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_is_secure = sql_is_secure

    @property
    def sql_has_ai_insights(self) -> Optional[bool]:
        return None if self.attributes is None else self.attributes.sql_has_ai_insights

    @sql_has_ai_insights.setter
    def sql_has_ai_insights(self, sql_has_ai_insights: Optional[bool]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_has_ai_insights = sql_has_ai_insights

    @property
    def sql_ai_insights_last_analyzed_at(self) -> Optional[datetime]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_ai_insights_last_analyzed_at
        )

    @sql_ai_insights_last_analyzed_at.setter
    def sql_ai_insights_last_analyzed_at(
        self, sql_ai_insights_last_analyzed_at: Optional[datetime]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_ai_insights_last_analyzed_at = (
            sql_ai_insights_last_analyzed_at
        )

    @property
    def sql_ai_insights_popular_business_question_count(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_ai_insights_popular_business_question_count
        )

    @sql_ai_insights_popular_business_question_count.setter
    def sql_ai_insights_popular_business_question_count(
        self, sql_ai_insights_popular_business_question_count: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_ai_insights_popular_business_question_count = (
            sql_ai_insights_popular_business_question_count
        )

    @property
    def sql_ai_insights_popular_join_count(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_ai_insights_popular_join_count
        )

    @sql_ai_insights_popular_join_count.setter
    def sql_ai_insights_popular_join_count(
        self, sql_ai_insights_popular_join_count: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_ai_insights_popular_join_count = (
            sql_ai_insights_popular_join_count
        )

    @property
    def sql_ai_insights_popular_filter_count(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_ai_insights_popular_filter_count
        )

    @sql_ai_insights_popular_filter_count.setter
    def sql_ai_insights_popular_filter_count(
        self, sql_ai_insights_popular_filter_count: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_ai_insights_popular_filter_count = (
            sql_ai_insights_popular_filter_count
        )

    @property
    def sql_ai_insights_relationship_count(self) -> Optional[int]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_ai_insights_relationship_count
        )

    @sql_ai_insights_relationship_count.setter
    def sql_ai_insights_relationship_count(
        self, sql_ai_insights_relationship_count: Optional[int]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_ai_insights_relationship_count = (
            sql_ai_insights_relationship_count
        )

    @property
    def sql_coalesce_last_run_status(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_last_run_status
        )

    @sql_coalesce_last_run_status.setter
    def sql_coalesce_last_run_status(self, sql_coalesce_last_run_status: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_last_run_status = sql_coalesce_last_run_status

    @property
    def sql_coalesce_node_status(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_node_status
        )

    @sql_coalesce_node_status.setter
    def sql_coalesce_node_status(self, sql_coalesce_node_status: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_node_status = sql_coalesce_node_status

    @property
    def sql_coalesce_last_run_at(self) -> Optional[datetime]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_last_run_at
        )

    @sql_coalesce_last_run_at.setter
    def sql_coalesce_last_run_at(self, sql_coalesce_last_run_at: Optional[datetime]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_last_run_at = sql_coalesce_last_run_at

    @property
    def sql_coalesce_node_type(self) -> Optional[str]:
        return (
            None if self.attributes is None else self.attributes.sql_coalesce_node_type
        )

    @sql_coalesce_node_type.setter
    def sql_coalesce_node_type(self, sql_coalesce_node_type: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_node_type = sql_coalesce_node_type

    @property
    def sql_coalesce_environment_id(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_environment_id
        )

    @sql_coalesce_environment_id.setter
    def sql_coalesce_environment_id(self, sql_coalesce_environment_id: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_environment_id = sql_coalesce_environment_id

    @property
    def sql_coalesce_environment_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_environment_name
        )

    @sql_coalesce_environment_name.setter
    def sql_coalesce_environment_name(
        self, sql_coalesce_environment_name: Optional[str]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_environment_name = sql_coalesce_environment_name

    @property
    def sql_coalesce_project_id(self) -> Optional[str]:
        return (
            None if self.attributes is None else self.attributes.sql_coalesce_project_id
        )

    @sql_coalesce_project_id.setter
    def sql_coalesce_project_id(self, sql_coalesce_project_id: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_project_id = sql_coalesce_project_id

    @property
    def sql_coalesce_project_name(self) -> Optional[str]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_coalesce_project_name
        )

    @sql_coalesce_project_name.setter
    def sql_coalesce_project_name(self, sql_coalesce_project_name: Optional[str]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_coalesce_project_name = sql_coalesce_project_name

    @property
    def sql_share_qualified_names(self) -> Optional[Set[str]]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_share_qualified_names
        )

    @sql_share_qualified_names.setter
    def sql_share_qualified_names(self, sql_share_qualified_names: Optional[Set[str]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_share_qualified_names = sql_share_qualified_names

    @property
    def snowflake_semantic_metrics(self) -> Optional[List[SnowflakeSemanticMetric]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_metrics
        )

    @snowflake_semantic_metrics.setter
    def snowflake_semantic_metrics(
        self, snowflake_semantic_metrics: Optional[List[SnowflakeSemanticMetric]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_metrics = snowflake_semantic_metrics

    @property
    def dbt_sources(self) -> Optional[List[DbtSource]]:
        return None if self.attributes is None else self.attributes.dbt_sources

    @dbt_sources.setter
    def dbt_sources(self, dbt_sources: Optional[List[DbtSource]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.dbt_sources = dbt_sources

    @property
    def sql_dbt_models(self) -> Optional[List[DbtModel]]:
        return None if self.attributes is None else self.attributes.sql_dbt_models

    @sql_dbt_models.setter
    def sql_dbt_models(self, sql_dbt_models: Optional[List[DbtModel]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_dbt_models = sql_dbt_models

    @property
    def sql_insight_incoming_joins(self) -> Optional[List[SqlInsightJoin]]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_insight_incoming_joins
        )

    @sql_insight_incoming_joins.setter
    def sql_insight_incoming_joins(
        self, sql_insight_incoming_joins: Optional[List[SqlInsightJoin]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_insight_incoming_joins = sql_insight_incoming_joins

    @property
    def snowflake_base_table(self) -> Optional[SQL]:
        return None if self.attributes is None else self.attributes.snowflake_base_table

    @snowflake_base_table.setter
    def snowflake_base_table(self, snowflake_base_table: Optional[SQL]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_base_table = snowflake_base_table

    @property
    def snowflake_semantic_dimensions(
        self,
    ) -> Optional[List[SnowflakeSemanticDimension]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_dimensions
        )

    @snowflake_semantic_dimensions.setter
    def snowflake_semantic_dimensions(
        self, snowflake_semantic_dimensions: Optional[List[SnowflakeSemanticDimension]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_dimensions = snowflake_semantic_dimensions

    @property
    def snowflake_semantic_facts(self) -> Optional[List[SnowflakeSemanticFact]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_facts
        )

    @snowflake_semantic_facts.setter
    def snowflake_semantic_facts(
        self, snowflake_semantic_facts: Optional[List[SnowflakeSemanticFact]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_facts = snowflake_semantic_facts

    @property
    def sql_insight_business_questions(
        self,
    ) -> Optional[List[SqlInsightBusinessQuestion]]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_insight_business_questions
        )

    @sql_insight_business_questions.setter
    def sql_insight_business_questions(
        self, sql_insight_business_questions: Optional[List[SqlInsightBusinessQuestion]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_insight_business_questions = sql_insight_business_questions

    @property
    def dbt_models(self) -> Optional[List[DbtModel]]:
        return None if self.attributes is None else self.attributes.dbt_models

    @dbt_models.setter
    def dbt_models(self, dbt_models: Optional[List[DbtModel]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.dbt_models = dbt_models

    @property
    def sql_insight_outgoing_joins(self) -> Optional[List[SqlInsightJoin]]:
        return (
            None
            if self.attributes is None
            else self.attributes.sql_insight_outgoing_joins
        )

    @sql_insight_outgoing_joins.setter
    def sql_insight_outgoing_joins(
        self, sql_insight_outgoing_joins: Optional[List[SqlInsightJoin]]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_insight_outgoing_joins = sql_insight_outgoing_joins

    @property
    def snowflake_semantic_logical_tables(
        self,
    ) -> Optional[List[SnowflakeSemanticLogicalTable]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_logical_tables
        )

    @snowflake_semantic_logical_tables.setter
    def snowflake_semantic_logical_tables(
        self,
        snowflake_semantic_logical_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ],
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_logical_tables = (
            snowflake_semantic_logical_tables
        )

    @property
    def snowflake_semantic_referenced_tables(
        self,
    ) -> Optional[List[SnowflakeSemanticLogicalTable]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_referenced_tables
        )

    @snowflake_semantic_referenced_tables.setter
    def snowflake_semantic_referenced_tables(
        self,
        snowflake_semantic_referenced_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ],
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_referenced_tables = (
            snowflake_semantic_referenced_tables
        )

    @property
    def snowflake_semantic_referencing_tables(
        self,
    ) -> Optional[List[SnowflakeSemanticLogicalTable]]:
        return (
            None
            if self.attributes is None
            else self.attributes.snowflake_semantic_referencing_tables
        )

    @snowflake_semantic_referencing_tables.setter
    def snowflake_semantic_referencing_tables(
        self,
        snowflake_semantic_referencing_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ],
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_referencing_tables = (
            snowflake_semantic_referencing_tables
        )

    @property
    def dbt_tests(self) -> Optional[List[DbtTest]]:
        return None if self.attributes is None else self.attributes.dbt_tests

    @dbt_tests.setter
    def dbt_tests(self, dbt_tests: Optional[List[DbtTest]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.dbt_tests = dbt_tests

    @property
    def snowflake_semantic_view(self) -> Optional[SnowflakeSemanticView]:
        return (
            None if self.attributes is None else self.attributes.snowflake_semantic_view
        )

    @snowflake_semantic_view.setter
    def snowflake_semantic_view(
        self, snowflake_semantic_view: Optional[SnowflakeSemanticView]
    ):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.snowflake_semantic_view = snowflake_semantic_view

    @property
    def sql_dbt_sources(self) -> Optional[List[DbtSource]]:
        return None if self.attributes is None else self.attributes.sql_dbt_sources

    @sql_dbt_sources.setter
    def sql_dbt_sources(self, sql_dbt_sources: Optional[List[DbtSource]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.sql_dbt_sources = sql_dbt_sources

    @property
    def dbt_seed_assets(self) -> Optional[List[DbtSeed]]:
        return None if self.attributes is None else self.attributes.dbt_seed_assets

    @dbt_seed_assets.setter
    def dbt_seed_assets(self, dbt_seed_assets: Optional[List[DbtSeed]]):
        if self.attributes is None:
            self.attributes = self.Attributes()
        self.attributes.dbt_seed_assets = dbt_seed_assets

    class Attributes(SemanticEntity.Attributes):
        snowflake_semantic_view_qualified_name: Optional[str] = Field(
            default=None, description=""
        )
        snowflake_semantic_view_name: Optional[str] = Field(
            default=None, description=""
        )
        snowflake_semantic_table_primary_keys: Optional[Set[str]] = Field(
            default=None, description=""
        )
        snowflake_semantic_table_unique_keys: Optional[Set[str]] = Field(
            default=None, description=""
        )
        snowflake_semantic_table_distinct_ranges: Optional[Set[str]] = Field(
            default=None, description=""
        )
        catalog_dataset_guid: Optional[str] = Field(default=None, description="")
        semantic_expression: Optional[str] = Field(default=None, description="")
        semantic_type: Optional[str] = Field(default=None, description="")
        semantic_synonyms: Optional[Set[str]] = Field(default=None, description="")
        semantic_sample_values: Optional[Set[str]] = Field(default=None, description="")
        semantic_access_modifier: Optional[str] = Field(default=None, description="")
        semantic_data_type: Optional[str] = Field(default=None, description="")
        semantic_labels: Optional[Set[str]] = Field(default=None, description="")
        query_count: Optional[int] = Field(default=None, description="")
        query_user_count: Optional[int] = Field(default=None, description="")
        query_user_map: Optional[Dict[str, int]] = Field(default=None, description="")
        query_count_updated_at: Optional[datetime] = Field(default=None, description="")
        database_name: Optional[str] = Field(default=None, description="")
        database_qualified_name: Optional[str] = Field(default=None, description="")
        schema_name: Optional[str] = Field(default=None, description="")
        schema_qualified_name: Optional[str] = Field(default=None, description="")
        table_name: Optional[str] = Field(default=None, description="")
        table_qualified_name: Optional[str] = Field(default=None, description="")
        view_name: Optional[str] = Field(default=None, description="")
        view_qualified_name: Optional[str] = Field(default=None, description="")
        calculation_view_name: Optional[str] = Field(default=None, description="")
        calculation_view_qualified_name: Optional[str] = Field(
            default=None, description=""
        )
        is_profiled: Optional[bool] = Field(default=None, description="")
        last_profiled_at: Optional[datetime] = Field(default=None, description="")
        sql_a_i_model_context_qualified_name: Optional[str] = Field(
            default=None, description=""
        )
        sql_is_secure: Optional[bool] = Field(default=None, description="")
        sql_has_ai_insights: Optional[bool] = Field(default=None, description="")
        sql_ai_insights_last_analyzed_at: Optional[datetime] = Field(
            default=None, description=""
        )
        sql_ai_insights_popular_business_question_count: Optional[int] = Field(
            default=None, description=""
        )
        sql_ai_insights_popular_join_count: Optional[int] = Field(
            default=None, description=""
        )
        sql_ai_insights_popular_filter_count: Optional[int] = Field(
            default=None, description=""
        )
        sql_ai_insights_relationship_count: Optional[int] = Field(
            default=None, description=""
        )
        sql_coalesce_last_run_status: Optional[str] = Field(
            default=None, description=""
        )
        sql_coalesce_node_status: Optional[str] = Field(default=None, description="")
        sql_coalesce_last_run_at: Optional[datetime] = Field(
            default=None, description=""
        )
        sql_coalesce_node_type: Optional[str] = Field(default=None, description="")
        sql_coalesce_environment_id: Optional[str] = Field(default=None, description="")
        sql_coalesce_environment_name: Optional[str] = Field(
            default=None, description=""
        )
        sql_coalesce_project_id: Optional[str] = Field(default=None, description="")
        sql_coalesce_project_name: Optional[str] = Field(default=None, description="")
        sql_share_qualified_names: Optional[Set[str]] = Field(
            default=None, description=""
        )
        snowflake_semantic_metrics: Optional[List[SnowflakeSemanticMetric]] = Field(
            default=None, description=""
        )  # relationship
        dbt_sources: Optional[List[DbtSource]] = Field(
            default=None, description=""
        )  # relationship
        sql_dbt_models: Optional[List[DbtModel]] = Field(
            default=None, description=""
        )  # relationship
        sql_insight_incoming_joins: Optional[List[SqlInsightJoin]] = Field(
            default=None, description=""
        )  # relationship
        snowflake_base_table: Optional[SQL] = Field(
            default=None, description=""
        )  # relationship
        snowflake_semantic_dimensions: Optional[List[SnowflakeSemanticDimension]] = (
            Field(default=None, description="")
        )  # relationship
        snowflake_semantic_facts: Optional[List[SnowflakeSemanticFact]] = Field(
            default=None, description=""
        )  # relationship
        sql_insight_business_questions: Optional[List[SqlInsightBusinessQuestion]] = (
            Field(default=None, description="")
        )  # relationship
        dbt_models: Optional[List[DbtModel]] = Field(
            default=None, description=""
        )  # relationship
        sql_insight_outgoing_joins: Optional[List[SqlInsightJoin]] = Field(
            default=None, description=""
        )  # relationship
        snowflake_semantic_logical_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ] = Field(default=None, description="")  # relationship
        snowflake_semantic_referenced_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ] = Field(default=None, description="")  # relationship
        snowflake_semantic_referencing_tables: Optional[
            List[SnowflakeSemanticLogicalTable]
        ] = Field(default=None, description="")  # relationship
        dbt_tests: Optional[List[DbtTest]] = Field(
            default=None, description=""
        )  # relationship
        snowflake_semantic_view: Optional[SnowflakeSemanticView] = Field(
            default=None, description=""
        )  # relationship
        sql_dbt_sources: Optional[List[DbtSource]] = Field(
            default=None, description=""
        )  # relationship
        dbt_seed_assets: Optional[List[DbtSeed]] = Field(
            default=None, description=""
        )  # relationship

    attributes: SnowflakeSemanticLogicalTable.Attributes = Field(
        default_factory=lambda: SnowflakeSemanticLogicalTable.Attributes(),
        description=(
            "Map of attributes in the instance and their values. "
            "The specific keys of this map will vary by type, "
            "so are described in the sub-types of this schema."
        ),
    )


from .dbt_model import DbtModel  # noqa: E402, F401
from .dbt_seed import DbtSeed  # noqa: E402, F401
from .dbt_source import DbtSource  # noqa: E402, F401
from .dbt_test import DbtTest  # noqa: E402, F401
from .s_q_l import SQL  # noqa: E402, F401
from .snowflake_semantic_dimension import SnowflakeSemanticDimension  # noqa: E402, F401
from .snowflake_semantic_fact import SnowflakeSemanticFact  # noqa: E402, F401
from .snowflake_semantic_metric import SnowflakeSemanticMetric  # noqa: E402, F401
from .snowflake_semantic_view import SnowflakeSemanticView  # noqa: E402, F401
from .sql_insight_business_question import (
    SqlInsightBusinessQuestion,  # noqa: E402, F401
)
from .sql_insight_join import SqlInsightJoin  # noqa: E402, F401
