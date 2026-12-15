# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Dynamic (ABAC) metadata policies.

The shapes asserted here were taken from policies the product itself saved —
both UI-authored and script-authored — with tenant values replaced by
placeholders. Atlas drops a rule it does not understand without complaining,
so a policy that is subtly wrong looks saved and covers nothing: these tests
exist to keep the generated shape identical to the one the product writes.
"""

import json
from contextlib import contextmanager
from unittest.mock import Mock, patch

import pytest

from pyatlan.errors import InvalidRequestError
from pyatlan.model.dynamic_policy import (
    DYNAMIC_METADATA_ACTIONS,
    is_all_assets_policy,
    policy_coverage_query,
    DynamicPolicyAttribute,
    DynamicPolicyOperator,
    DynamicPolicyRule,
    build_policy_filter_criteria,
    parse_policy_filter_criteria,
    validate_metadata_actions,
)
from pyatlan.model.assets import AuthPolicy, Persona
from pyatlan.model.search import Query
from pyatlan.model.enums import AuthPolicyType, PersonaMetadataAction

CONNECTION = "default/snowflake/1234567890"
TAG_DISPLAY = "PII"
TAG_INTERNAL = "aBcDeFgHiJkLmNoPqRsTuV"


def _client_with_tag() -> Mock:
    client = Mock()
    client.atlan_tag_cache.get_id_for_name.return_value = TAG_INTERNAL
    return client


DOMAIN_QN = "default/domain/aaa/super"
SUBDOMAIN_QN = f"{DOMAIN_QN}/domain/bbb"


def _client_with_domains() -> Mock:
    return Mock()


@contextmanager
def _subdomains(*guids: str):
    """Stand in for the search that finds subdomains under a domain."""
    found = []
    for guid in guids:
        descendant = Mock()
        descendant.guid = guid
        found.append(descendant)
    with patch(
        "pyatlan.model.fluent_search.FluentSearch.execute", return_value=found
    ) as execute:
        yield execute


def _types_rule() -> DynamicPolicyRule:
    return DynamicPolicyRule(
        attribute=DynamicPolicyAttribute.ASSET_TYPE,
        operator=DynamicPolicyOperator.EQ,
        value=["Database", "View"],
    )


class TestTheEntityTreeAtlasEnforces:
    def test_rules_sit_under_a_connection_scope(self):
        entity = json.loads(
            build_policy_filter_criteria(
                [_types_rule()], connection_qualified_name=CONNECTION
            )
        )["entity"]

        assert entity == {
            "condition": "AND",
            "criterion": [
                {
                    "attributeName": "connectionQualifiedName",
                    "attributeValue": CONNECTION,
                    "operator": "EQUALS",
                },
                {
                    "condition": "OR",
                    "criterion": [
                        {
                            "attributeName": "__typeName.keyword",
                            "attributeValue": ["Database", "View"],
                            "operator": "IN",
                        }
                    ],
                },
            ],
        }

    def test_no_connection_spans_them_all(self):
        entity = json.loads(build_policy_filter_criteria([_types_rule()]))["entity"]
        assert entity["criterion"][0] == {
            "attributeName": "connectionQualifiedName",
            "attributeValue": "default/",
            "operator": "STARTS_WITH",
        }

    def test_match_all_switches_the_group_condition(self):
        criteria = json.loads(
            build_policy_filter_criteria([_types_rule()], match_any=False)
        )
        assert criteria["entity"]["criterion"][1]["condition"] == "AND"
        assert criteria["filterSchema"]["condition"] == "AND"

    def test_a_text_rule_carries_a_list_even_for_one_value(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME,
            operator=DynamicPolicyOperator.STARTS_WITH,
            value=f"{CONNECTION}/SALES",
        )
        group = json.loads(build_policy_filter_criteria([rule]))["entity"]["criterion"][
            1
        ]
        assert group["criterion"][0]["attributeValue"] == [f"{CONNECTION}/SALES"]

    def test_a_string_and_a_one_item_list_build_the_same_thing(self):
        def built(value):
            return build_policy_filter_criteria(
                [
                    DynamicPolicyRule(
                        attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
                        operator=DynamicPolicyOperator.ENDS_WITH,
                        value=value,
                    )
                ]
            )

        assert built("_RAW") == built(["_RAW"])

    def test_a_tag_rule_carries_the_internal_name(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.NEQ,
            value=[TAG_DISPLAY],
        )
        criteria = json.loads(
            build_policy_filter_criteria([rule], client=_client_with_tag())
        )
        criterion = criteria["entity"]["criterion"][1]["criterion"][0]
        assert criterion == {
            "attributeName": "__traitNames",
            "attributeValue": [
                {"tagValues": [], "name": TAG_INTERNAL, "displayName": TAG_DISPLAY}
            ],
            "operator": "NOT_IN",
        }


class TestTheFilterSchemaTheUiEdits:
    def test_it_mirrors_the_rules(self):
        schema = json.loads(build_policy_filter_criteria([_types_rule()]))[
            "filterSchema"
        ]
        assert schema == {
            "condition": "OR",
            "isGroupLocked": False,
            "rules": [
                {
                    "key": "__typeName.keyword",
                    "operator": "eq",
                    "value": ["Database", "View"],
                    "isLocked": False,
                    "isMuted": False,
                    "label": "Asset type",
                }
            ],
        }

    def test_tags_are_wrapped_as_classifications(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.NEQ,
            value=[TAG_DISPLAY],
        )
        schema = json.loads(
            build_policy_filter_criteria([rule], client=_client_with_tag())
        )["filterSchema"]
        assert schema["rules"][0]["value"] == {
            "classifications": [
                {"tagValues": [], "name": TAG_INTERNAL, "displayName": TAG_DISPLAY}
            ]
        }
        assert schema["rules"][0]["label"] == "Tags"

    def test_config_is_never_written(self):
        criteria = json.loads(build_policy_filter_criteria([_types_rule()]))
        assert set(criteria) == {"entity", "filterSchema"}


class TestRefusingWhatAtlasWouldDropSilently:
    def test_a_wildcard_asset_type_is_refused(self):
        with pytest.raises(InvalidRequestError, match="concrete type names"):
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.EQ,
                value=["Table*"],
            )

    def test_an_operator_the_attribute_does_not_take_is_refused(self):
        with pytest.raises(InvalidRequestError, match="operator for __typeName"):
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.STARTS_WITH,
                value=["Table"],
            )

    def test_a_set_attribute_needs_a_list(self):
        with pytest.raises(InvalidRequestError, match="non-empty list"):
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.EQ,
                value="Table",
            )

    def test_a_text_attribute_needs_a_value(self):
        with pytest.raises(InvalidRequestError, match="non-empty"):
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME,
                operator=DynamicPolicyOperator.STARTS_WITH,
                value="",
            )

    def test_a_text_attribute_refuses_an_empty_list(self):
        with pytest.raises(InvalidRequestError, match="non-empty"):
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
                operator=DynamicPolicyOperator.ENDS_WITH,
                value=[],
            )

    def test_a_domain_read_from_an_entity_tree_cannot_be_saved_back(self):
        """A GUID alone reads fine but cannot be written: no qualifiedName."""
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.DOMAINS,
            operator=DynamicPolicyOperator.EQ,
            value=["d-1"],
        )
        assert rule.value == [{"guid": "d-1", "qualifiedName": "", "name": ""}]
        with pytest.raises(InvalidRequestError, match="qualifiedName"):
            build_policy_filter_criteria([rule], client=_client_with_domains())

    def test_expanding_subdomains_needs_a_client(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.DOMAINS,
            operator=DynamicPolicyOperator.EQ,
            value=[{"guid": "d-1", "qualifiedName": "default/domain/aaa/super"}],
        )
        with pytest.raises(InvalidRequestError, match="resolve subdomains"):
            build_policy_filter_criteria([rule])

    def test_no_rules_is_refused(self):
        with pytest.raises(InvalidRequestError, match="at least one"):
            build_policy_filter_criteria([])

    def test_a_tag_rule_without_a_client_is_refused(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.EQ,
            value=[TAG_DISPLAY],
        )
        with pytest.raises(InvalidRequestError, match="resolve tag names"):
            build_policy_filter_criteria([rule])

    def test_an_unknown_tag_is_refused(self):
        client = Mock()
        client.atlan_tag_cache.get_id_for_name.return_value = None
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.EQ,
            value=["NoSuchTag"],
        )
        with pytest.raises(InvalidRequestError, match="tags that exist"):
            build_policy_filter_criteria([rule], client=client)


class TestActionsAtlasAccepts:
    def test_the_ten_metadata_actions_pass(self):
        assert len(DYNAMIC_METADATA_ACTIONS) == 10
        validate_metadata_actions(set(DYNAMIC_METADATA_ACTIONS))

    def test_a_data_quality_action_is_refused(self):
        """PersonaMetadataAction carries DQ actions too; Atlas rejects them on
        a metadata policy, so they are refused rather than silently saved."""
        with pytest.raises(InvalidRequestError, match="persona-dq-read"):
            validate_metadata_actions({PersonaMetadataAction.DQ_READ})

    def test_no_actions_is_refused(self):
        with pytest.raises(InvalidRequestError, match="at least one"):
            validate_metadata_actions(set())


class TestReadingAPolicyBack:
    def test_what_is_built_parses_back_to_the_same_rules(self):
        rules = [
            _types_rule(),
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME,
                operator=DynamicPolicyOperator.STARTS_WITH,
                value=[f"{CONNECTION}/SALES"],
            ),
        ]
        assert (
            parse_policy_filter_criteria(
                build_policy_filter_criteria(
                    rules, connection_qualified_name=CONNECTION
                )
            )
            == rules
        )

    def test_the_connection_scope_is_not_a_rule(self):
        parsed = parse_policy_filter_criteria(
            build_policy_filter_criteria(
                [_types_rule()], connection_qualified_name=CONNECTION
            )
        )
        assert len(parsed) == 1
        assert parsed[0].attribute is DynamicPolicyAttribute.ASSET_TYPE

    def test_a_tag_rule_comes_back_as_display_names(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.NEQ,
            value=[TAG_DISPLAY],
        )
        built = build_policy_filter_criteria([rule], client=_client_with_tag())
        assert parse_policy_filter_criteria(built) == [rule]

    def test_a_policy_saved_by_the_product_parses(self):
        """Shape taken from a UI-authored policy, values replaced."""
        saved = json.dumps(
            {
                "entity": {
                    "condition": "AND",
                    "criterion": [
                        {
                            "attributeName": "connectionQualifiedName",
                            "attributeValue": CONNECTION,
                            "operator": "EQUALS",
                        },
                        {
                            "condition": "OR",
                            "criterion": [
                                {
                                    "attributeName": "__typeName.keyword",
                                    "attributeValue": ["Database"],
                                    "operator": "IN",
                                },
                                {
                                    "attributeName": "__typeName.keyword",
                                    "attributeValue": ["View"],
                                    "operator": "IN",
                                },
                            ],
                        },
                    ],
                },
                "filterSchema": {
                    "condition": "OR",
                    "isGroupLocked": False,
                    "rules": [],
                },
                "config": {"query": {"bool": {}}, "filterScrubbed": True},
            }
        )
        assert parse_policy_filter_criteria(saved) == [
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.EQ,
                value=["Database"],
            ),
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.EQ,
                value=["View"],
            ),
        ]

    def test_an_attribute_we_do_not_model_is_skipped_not_guessed(self):
        saved = json.dumps(
            {
                "entity": {
                    "condition": "AND",
                    "criterion": [
                        {
                            "attributeName": "connectionQualifiedName",
                            "attributeValue": CONNECTION,
                            "operator": "EQUALS",
                        },
                        {
                            "condition": "OR",
                            "criterion": [
                                {
                                    "attributeName": "ownerUsers",
                                    "attributeValue": ["alice"],
                                    "operator": "IN",
                                }
                            ],
                        },
                    ],
                }
            }
        )
        assert parse_policy_filter_criteria(saved) == []

    def test_junk_is_reported_not_swallowed(self):
        with pytest.raises(InvalidRequestError):
            parse_policy_filter_criteria("not json")


class TestGeneralAccessPolicies:
    """A general-access policy lives on the same field but has no rules at
    all. Reading one as an empty rule list would say "covers nothing" about a
    policy that covers everything."""

    ALL_ASSETS = json.dumps({"policyScope": "allAssets"})

    def test_it_is_recognised(self):
        assert is_all_assets_policy(self.ALL_ASSETS) is True

    def test_a_rule_based_policy_is_not(self):
        assert (
            is_all_assets_policy(build_policy_filter_criteria([_types_rule()])) is False
        )

    def test_parsing_one_as_rules_is_refused(self):
        with pytest.raises(InvalidRequestError, match="general access"):
            parse_policy_filter_criteria(self.ALL_ASSETS)


class TestCreatingAndUpdatingThroughPersona:
    def _create(self, **kwargs) -> AuthPolicy:
        return Persona.create_dynamic_metadata_policy(
            name="rule-based",
            persona_id="persona-guid",
            policy_type=AuthPolicyType.ALLOW,
            actions={PersonaMetadataAction.READ},
            rules=[_types_rule()],
            **kwargs,
        )

    def test_it_is_a_dynamic_policy_with_no_resources(self):
        policy = self._create(connection_qualified_name=CONNECTION)
        assert policy.policy_service_name == "atlas_abac"
        assert policy.policy_sub_category == "metadata"
        assert policy.policy_resources == set()
        assert policy.policy_actions == {"persona-asset-read"}
        assert (
            json.loads(policy.policy_filter_criteria)["entity"]["criterion"][0][
                "attributeValue"
            ]
            == CONNECTION
        )

    def test_a_data_quality_action_is_refused(self):
        with pytest.raises(InvalidRequestError, match="persona-dq-read"):
            Persona.create_dynamic_metadata_policy(
                name="x",
                persona_id="g",
                policy_type=AuthPolicyType.ALLOW,
                actions={PersonaMetadataAction.DQ_READ},
                rules=[_types_rule()],
            )

    def test_update_replaces_the_rules_and_keeps_the_scope(self):
        policy = self._create(connection_qualified_name=CONNECTION)
        replacement = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
            operator=DynamicPolicyOperator.STARTS_WITH,
            value=[f"{CONNECTION}/SALES"],
        )
        updated = Persona.update_dynamic_metadata_policy(policy, rules=[replacement])
        assert parse_policy_filter_criteria(updated.policy_filter_criteria) == [
            replacement
        ]
        assert (
            json.loads(updated.policy_filter_criteria)["entity"]["criterion"][0][
                "attributeValue"
            ]
            == CONNECTION
        )

    def test_a_static_policy_cannot_be_given_rules(self):
        static = Persona.create_metadata_policy(
            name="static",
            persona_id="g",
            policy_type=AuthPolicyType.ALLOW,
            actions={PersonaMetadataAction.READ},
            connection_qualified_name=CONNECTION,
            resources={f"entity:{CONNECTION}"},
        )
        with pytest.raises(InvalidRequestError, match="dynamic metadata policy"):
            Persona.update_dynamic_metadata_policy(static, rules=[_types_rule()])


class TestCoverageQuery:
    """The rules run as a search, so a caller can see what a policy covers
    before saving it. Shapes checked against the query the console itself
    generated and stored on three real policies."""

    def test_it_returns_a_pyatlan_query(self):
        assert isinstance(policy_coverage_query([_types_rule()]), Query)

    def test_only_active_assets_are_counted(self):
        rendered = policy_coverage_query([_types_rule()]).to_dict()
        state = rendered["bool"]["filter"][0]["bool"]["must"][1]
        assert state == {"term": {"__state": {"value": "ACTIVE"}}}

    def test_a_type_rule_becomes_terms(self):
        rendered = policy_coverage_query(
            [_types_rule()], connection_qualified_name=CONNECTION
        ).to_dict()
        criterion = rendered["bool"]["filter"][0]["bool"]["must"][0]
        assert criterion["bool"]["must"][1] == {
            "bool": {
                "should": [{"terms": {"__typeName.keyword": ["Database", "View"]}}]
            }
        }

    def test_a_tag_rule_counts_propagated_tags_too(self):
        """The console counts a tag wherever it reached, so counting only
        direct assignments would report far fewer assets for the same policy."""
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.EQ,
            value=[TAG_DISPLAY],
        )
        rendered = policy_coverage_query([rule], client=_client_with_tag()).to_dict()
        group = rendered["bool"]["filter"][0]["bool"]["must"][0]["bool"]["must"][1]
        assert group["bool"]["should"][0]["bool"]["should"] == [
            {"terms": {"__traitNames": [TAG_INTERNAL]}},
            {"terms": {"__propagatedTraitNames": [TAG_INTERNAL]}},
        ]

    def test_an_excluded_tag_excludes_both(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.TAGS,
            operator=DynamicPolicyOperator.NEQ,
            value=[TAG_DISPLAY],
        )
        rendered = policy_coverage_query([rule], client=_client_with_tag()).to_dict()
        group = rendered["bool"]["filter"][0]["bool"]["must"][0]["bool"]["must"][1]
        assert group["bool"]["should"][0]["bool"]["must"] == [
            {"bool": {"must_not": [{"terms": {"__traitNames": [TAG_INTERNAL]}}]}},
            {
                "bool": {
                    "must_not": [{"terms": {"__propagatedTraitNames": [TAG_INTERNAL]}}]
                }
            },
        ]

    def test_a_text_rule_becomes_a_prefix(self):
        rule = DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
            operator=DynamicPolicyOperator.STARTS_WITH,
            value=f"{CONNECTION}/SALES",
        )
        rendered = policy_coverage_query([rule]).to_dict()
        group = rendered["bool"]["filter"][0]["bool"]["must"][0]["bool"]["must"][1]
        assert group["bool"]["should"] == [
            {"prefix": {"qualifiedName": {"value": f"{CONNECTION}/SALES"}}}
        ]


class TestAgainstWhatTheConsoleSaved:
    """Pinned to a policy the Atlan console actually wrote.

    The shapes below were read back from a policy created in the UI, not
    derived from the console's source. Two of them had been guessed wrong:
    a text rule stores a list, never a bare string.
    """

    CONN = "default/snowflake/1698696666"
    SCHEMA = "default/snowflake/1700000000/SAMPLE_DB/PUBLIC"
    DATABASE = "default/snowflake/1700000000/RAW_DB"

    def _built(self):
        rules = [
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME,
                operator=DynamicPolicyOperator.STARTS_WITH,
                value=[self.SCHEMA],
            ),
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.DATABASE_QUALIFIED_NAME,
                operator=DynamicPolicyOperator.NOT_EQUALS,
                value=[self.DATABASE],
            ),
        ]
        return json.loads(
            build_policy_filter_criteria(
                rules, connection_qualified_name=self.CONN, match_any=True
            )
        )

    def test_the_entity_tree_matches(self):
        entity = self._built()["entity"]
        assert entity["criterion"][0] == {
            "attributeName": "connectionQualifiedName",
            "attributeValue": self.CONN,
            "operator": "EQUALS",
        }
        assert entity["criterion"][1]["criterion"] == [
            {
                "attributeName": "schemaQualifiedName",
                "attributeValue": [self.SCHEMA],
                "operator": "STARTS_WITH",
            },
            {
                "attributeName": "databaseQualifiedName",
                "attributeValue": [self.DATABASE],
                "operator": "NOT_IN",
            },
        ]

    def test_the_filter_schema_matches(self):
        schema = self._built()["filterSchema"]
        assert schema["condition"] == "OR"
        assert schema["isGroupLocked"] is False
        assert schema["rules"] == [
            {
                "key": "schemaQualifiedName",
                "operator": "startsWith",
                "value": [self.SCHEMA],
                "isLocked": False,
                "isMuted": False,
                "label": "Schema qualified name",
            },
            {
                "key": "databaseQualifiedName",
                "operator": "notEquals",
                "value": [self.DATABASE],
                "isLocked": False,
                "isMuted": False,
                "label": "Database qualified name",
            },
        ]

    def test_a_domain_rule_is_still_readable(self):
        """Writing domains is refused, but an existing one must read back."""
        criteria = json.dumps(
            {
                "entity": {
                    "condition": "AND",
                    "criterion": [
                        {
                            "attributeName": "connectionQualifiedName",
                            "attributeValue": self.CONN,
                            "operator": "EQUALS",
                        },
                        {
                            "condition": "OR",
                            "criterion": [
                                {
                                    "attributeName": "domainGUIDs",
                                    "attributeValue": ["a-guid"],
                                    "operator": "IN",
                                }
                            ],
                        },
                    ],
                }
            }
        )
        parsed = parse_policy_filter_criteria(criteria)
        assert parsed == [
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.DOMAINS,
                operator=DynamicPolicyOperator.EQ,
                value=["a-guid"],
            )
        ]
        assert parsed[0].value == [{"guid": "a-guid", "qualifiedName": "", "name": ""}]


class TestDomainRules:
    """Domains behave unlike every other attribute, in three ways."""

    SELECTION = [{"guid": "d-1", "qualifiedName": DOMAIN_QN, "name": "Design"}]

    def _rule(self, operator=DynamicPolicyOperator.EQ):
        return DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.DOMAINS,
            operator=operator,
            value=self.SELECTION,
        )

    def test_the_filter_schema_nests_domains_under_a_key(self):
        with _subdomains():
            criteria = json.loads(
                build_policy_filter_criteria(
                    [self._rule()], client=_client_with_domains()
                )
            )
        assert criteria["filterSchema"]["rules"][0]["value"] == {
            "domains": [
                {
                    "typeName": "DataDomain",
                    "guid": "d-1",
                    "attributes": {"qualifiedName": DOMAIN_QN, "name": "Design"},
                }
            ]
        }

    def test_is_one_of_also_lists_every_subdomain(self):
        """An asset carries only its own domain, so the parent must list them."""
        with _subdomains("sub-1", "sub-2"):
            criteria = json.loads(
                build_policy_filter_criteria(
                    [self._rule()], client=_client_with_domains()
                )
            )
        criterion = criteria["entity"]["criterion"][1]["criterion"][0]
        assert criterion["attributeName"] == "domainGUIDs"
        assert criterion["attributeValue"] == ["d-1", "sub-1", "sub-2"]

    def test_is_not_keeps_exactly_what_it_was_given(self):
        with _subdomains("sub-1"):
            criteria = json.loads(
                build_policy_filter_criteria(
                    [self._rule(DynamicPolicyOperator.NEQ)],
                    client=_client_with_domains(),
                )
            )
        criterion = criteria["entity"]["criterion"][1]["criterion"][0]
        assert criterion["operator"] == "NOT_IN"
        assert criterion["attributeValue"] == ["d-1"]

    def test_reading_back_gives_the_selection_not_the_expansion(self):
        with _subdomains("sub-1", "sub-2"):
            criteria = build_policy_filter_criteria(
                [self._rule()], client=_client_with_domains()
            )
        assert parse_policy_filter_criteria(criteria)[0].value == self.SELECTION

    def test_a_round_trip_does_not_grow_the_selection(self):
        """Re-saving a parsed policy must not promote subdomains to picks."""
        with _subdomains("sub-1"):
            first = build_policy_filter_criteria(
                [self._rule()], client=_client_with_domains()
            )
        rules = parse_policy_filter_criteria(first)
        with _subdomains("sub-1"):
            second = build_policy_filter_criteria(rules, client=_client_with_domains())
        assert first == second


class TestAtlasRuleCeiling:
    """Atlas refuses a fourth rule (ATLAS-400-00-029), verified on a tenant."""

    def _rules(self, n):
        return [
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
                operator=DynamicPolicyOperator.STARTS_WITH,
                value=[f"{CONNECTION}/P{i}"],
            )
            for i in range(n)
        ]

    def test_three_rules_are_fine(self):
        built = json.loads(build_policy_filter_criteria(self._rules(3)))
        assert len(built["entity"]["criterion"][1]["criterion"]) == 3

    def test_a_fourth_rule_is_refused(self):
        with pytest.raises(InvalidRequestError, match="at most 3"):
            build_policy_filter_criteria(self._rules(4))

    def test_the_connection_scope_does_not_count(self):
        """Three rules plus a connection is accepted; the scope is not a rule."""
        built = json.loads(
            build_policy_filter_criteria(
                self._rules(3), connection_qualified_name=CONNECTION
            )
        )
        assert len(built["entity"]["criterion"]) == 2
        assert built["entity"]["criterion"][0]["attributeName"] == (
            "connectionQualifiedName"
        )


class TestUpdateNeedsThePolicysPersona:
    """Atlas reaches the parent persona through ``access_control``.

    ``get_by_guid`` drops relationships unless asked to keep them, and a policy
    saved without one fails server-side with a NullPointerException, so the
    update refuses it here instead.
    """

    @staticmethod
    def _rules():
        return [
            DynamicPolicyRule(
                attribute=DynamicPolicyAttribute.ASSET_TYPE,
                operator=DynamicPolicyOperator.EQ,
                value=["Table"],
            )
        ]

    def test_a_policy_without_its_persona_is_refused(self):
        policy = AuthPolicy()
        policy.policy_service_name = "atlas_abac"
        policy.connection_qualified_name = CONNECTION
        with pytest.raises(InvalidRequestError, match="ignore_relationships=False"):
            Persona.update_dynamic_metadata_policy(policy, rules=self._rules())

    def test_a_policy_carrying_its_persona_is_updated(self):
        policy = AuthPolicy()
        policy.policy_service_name = "atlas_abac"
        policy.connection_qualified_name = CONNECTION
        persona = Persona()
        persona.guid = "persona-1"
        policy.access_control = persona
        updated = Persona.update_dynamic_metadata_policy(policy, rules=self._rules())
        assert updated.policy_filter_criteria
        assert "__typeName.keyword" in updated.policy_filter_criteria
