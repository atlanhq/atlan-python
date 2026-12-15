# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Dynamic (ABAC) metadata policies against a live tenant.

The unit tests pin the JSON against payloads the Atlan console wrote. These
check the other half: that Atlas accepts what is built here, stores it
unchanged, and hands it back as the same rules.
"""

import json
from typing import Generator

import pytest
from tenacity import retry, retry_if_result, stop_after_attempt, wait_exponential

from pyatlan.client.atlan import AtlanClient
from pyatlan.errors import InvalidRequestError
from pyatlan.model.assets import AuthPolicy, Connection, DataDomain, Persona
from pyatlan.model.dynamic_policy import (
    DynamicPolicyAttribute,
    DynamicPolicyOperator,
    DynamicPolicyRule,
    build_policy_filter_criteria,
    is_all_assets_policy,
    parse_policy_filter_criteria,
    policy_coverage_query,
    validate_metadata_actions,
)
from pyatlan.model.enums import (
    AtlanConnectorType,
    AuthPolicyType,
    PersonaMetadataAction,
)
from pyatlan.model.enums import AtlanTagColor
from pyatlan.model.search import DSL, IndexSearchRequest
from pyatlan.model.typedef import AtlanTagDef
from tests.integration.client import TestId, delete_asset
from tests.integration.connection_test import create_connection
from tests.integration.utils import wait_for_successful_tagdef_purge

MODULE_NAME = TestId.make_unique("DynPolicy")

CONNECTOR_TYPE = AtlanConnectorType.GCS
TAG_NAME = f"{MODULE_NAME}-tag"
DOMAIN_NAME = f"{MODULE_NAME}-domain"
SUBDOMAIN_NAME = f"{MODULE_NAME}-subdomain"


@pytest.fixture(scope="module")
def connection(client: AtlanClient) -> Generator[Connection, None, None]:
    result = create_connection(
        client=client, name=MODULE_NAME, connector_type=CONNECTOR_TYPE
    )
    yield result
    delete_asset(client, guid=result.guid, asset_type=Connection)


@pytest.fixture(scope="module")
def persona(client: AtlanClient) -> Generator[Persona, None, None]:
    response = client.asset.save(Persona.creator(name=MODULE_NAME))
    result = response.assets_created(asset_type=Persona)[0]
    yield result
    delete_asset(client, guid=result.guid, asset_type=Persona)


@pytest.fixture(scope="module")
def domain(client: AtlanClient) -> Generator[DataDomain, None, None]:
    response = client.asset.save(DataDomain.creator(name=DOMAIN_NAME))
    result = response.assets_created(asset_type=DataDomain)[0]
    yield result
    delete_asset(client, guid=result.guid, asset_type=DataDomain)


@pytest.fixture(scope="module")
def sub_domain(
    client: AtlanClient, domain: DataDomain
) -> Generator[DataDomain, None, None]:
    response = client.asset.save(
        DataDomain.creator(
            name=SUBDOMAIN_NAME,
            parent_domain_qualified_name=domain.qualified_name,
        )
    )
    result = response.assets_created(asset_type=DataDomain)[0]
    yield result
    delete_asset(client, guid=result.guid, asset_type=DataDomain)


@retry(
    reraise=True,
    retry=retry_if_result(lambda found: not found),
    stop=stop_after_attempt(10),
    wait=wait_exponential(multiplier=1, min=2, max=10),
)
def _wait_until_searchable(client: AtlanClient, qualified_name: str) -> bool:
    """Subdomain expansion reads the search index, which lags a write.

    The policy would otherwise be built before the subdomain is visible and
    would legitimately leave it out — the same race the console has.
    """
    from pyatlan.model.fluent_search import FluentSearch

    results = (
        FluentSearch()
        .where(FluentSearch.asset_type(DataDomain))
        .where(DataDomain.QUALIFIED_NAME.eq(qualified_name))
        .page_size(1)
        .execute(client=client)
    )
    return any(True for _ in results)


def _fetch(client: AtlanClient, guid: str) -> AuthPolicy:
    return client.asset.get_by_guid(
        guid=guid, asset_type=AuthPolicy, ignore_relationships=False
    )


@pytest.fixture(scope="module")
def type_rules() -> list:
    return [
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.ASSET_TYPE,
            operator=DynamicPolicyOperator.EQ,
            value=["Table", "View"],
        )
    ]


@pytest.fixture(scope="module")
def created_policy(
    client: AtlanClient, persona: Persona, connection: Connection, type_rules
) -> Generator[AuthPolicy, None, None]:
    policy = Persona.create_dynamic_metadata_policy(
        name=f"{MODULE_NAME}-types",
        persona_id=persona.guid,
        policy_type=AuthPolicyType.ALLOW,
        actions={PersonaMetadataAction.UPDATE},
        rules=type_rules,
        connection_qualified_name=connection.qualified_name,
        match_any=True,
    )
    response = client.asset.save(policy)
    yield response.assets_created(asset_type=AuthPolicy)[0]


def test_atlas_accepts_a_dynamic_policy(
    client: AtlanClient, created_policy: AuthPolicy, connection: Connection
):
    """Atlas stores it as an abac policy with no resource list."""
    stored = _fetch(client, created_policy.guid)
    assert connection.qualified_name
    assert stored.policy_service_name == "atlas_abac"
    assert stored.policy_sub_category == "metadata"
    assert stored.policy_type == AuthPolicyType.ALLOW
    assert not stored.policy_resources
    assert stored.connection_qualified_name == connection.qualified_name
    assert stored.policy_filter_criteria


@pytest.mark.order(after="test_atlas_accepts_a_dynamic_policy")
def test_atlas_stores_the_criteria_unchanged(
    client: AtlanClient, created_policy: AuthPolicy, connection: Connection, type_rules
):
    """What came back is byte-for-byte what was sent."""
    stored = _fetch(client, created_policy.guid)
    assert stored.policy_filter_criteria
    assert stored.policy_filter_criteria == build_policy_filter_criteria(
        type_rules,
        connection_qualified_name=connection.qualified_name,
        match_any=True,
    )


@pytest.mark.order(after="test_atlas_stores_the_criteria_unchanged")
def test_a_stored_policy_reads_back_as_the_same_rules(
    client: AtlanClient, created_policy: AuthPolicy, type_rules
):
    stored = _fetch(client, created_policy.guid)
    assert stored.policy_filter_criteria
    assert parse_policy_filter_criteria(stored.policy_filter_criteria) == type_rules
    assert not is_all_assets_policy(stored.policy_filter_criteria)


@pytest.mark.order(after="test_a_stored_policy_reads_back_as_the_same_rules")
def test_updating_the_rules_keeps_the_connection_scope(
    client: AtlanClient, created_policy: AuthPolicy, connection: Connection
):
    stored = _fetch(client, created_policy.guid)
    assert connection.qualified_name
    replacement = [
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
            operator=DynamicPolicyOperator.STARTS_WITH,
            value=[f"{connection.qualified_name}/SALES"],
        )
    ]
    response = client.asset.save(
        Persona.update_dynamic_metadata_policy(stored, rules=replacement)
    )
    assert response.assets_updated(asset_type=AuthPolicy)

    reread = _fetch(client, created_policy.guid)
    assert reread.policy_filter_criteria
    assert parse_policy_filter_criteria(reread.policy_filter_criteria) == replacement
    scope = json.loads(reread.policy_filter_criteria)["entity"]["criterion"][0]
    assert scope["attributeValue"] == connection.qualified_name


@pytest.mark.order(after="test_updating_the_rules_keeps_the_connection_scope")
def test_a_domain_rule_also_covers_its_subdomains(
    client: AtlanClient,
    persona: Persona,
    domain: DataDomain,
    sub_domain: DataDomain,
):
    """An asset carries only its own domain, so the parent must list them.

    This is the one rule where the enforced tree and the editable one are
    meant to differ: writing the selection straight through would leave every
    subdomain outside the policy.
    """
    assert sub_domain.qualified_name
    _wait_until_searchable(client, sub_domain.qualified_name)
    rule = DynamicPolicyRule(
        attribute=DynamicPolicyAttribute.DOMAINS,
        operator=DynamicPolicyOperator.EQ,
        value=[domain],
    )
    policy = Persona.create_dynamic_metadata_policy(
        name=f"{MODULE_NAME}-domains",
        persona_id=persona.guid,
        policy_type=AuthPolicyType.ALLOW,
        actions={PersonaMetadataAction.READ},
        rules=[rule],
        client=client,
    )
    created = client.asset.save(policy).assets_created(asset_type=AuthPolicy)[0]
    try:
        stored = _fetch(client, created.guid)
        assert stored.policy_filter_criteria
        criteria = json.loads(stored.policy_filter_criteria)

        enforced = criteria["entity"]["criterion"][1]["criterion"][0]
        assert enforced["attributeName"] == "domainGUIDs"
        assert domain.guid in enforced["attributeValue"]
        assert sub_domain.guid in enforced["attributeValue"]

        # The editor shows only what was picked.
        editable = criteria["filterSchema"]["rules"][0]["value"]["domains"]
        assert [d["guid"] for d in editable] == [domain.guid]
        assert editable[0]["attributes"]["qualifiedName"] == domain.qualified_name

        # Reading it back gives the selection, not the expansion, so saving
        # again does not promote the subdomain to a pick.
        read_back = parse_policy_filter_criteria(stored.policy_filter_criteria)
        assert read_back[0].value == [
            {
                "guid": domain.guid,
                "qualifiedName": domain.qualified_name,
                "name": domain.name,
            }
        ]
    finally:
        delete_asset(client, guid=created.guid, asset_type=AuthPolicy)


@pytest.mark.order(after="test_a_domain_rule_also_covers_its_subdomains")
def test_the_coverage_query_runs_against_the_index(
    client: AtlanClient, connection: Connection
):
    """The rules as a search: the tenant has to accept the generated query."""
    rules = [
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.ASSET_TYPE,
            operator=DynamicPolicyOperator.EQ,
            value=["Table", "View"],
        )
    ]
    assert connection.qualified_name
    query = policy_coverage_query(
        rules, connection_qualified_name=connection.qualified_name
    )
    results = client.asset.search(IndexSearchRequest(dsl=DSL(query=query, size=1)))
    # A brand-new connection holds nothing, so the count is the assertion that
    # the query parsed and ran, not that anything matched.
    assert results.count == 0


@pytest.mark.order(after="test_the_coverage_query_runs_against_the_index")
def test_atlas_refuses_what_the_sdk_refuses(
    client: AtlanClient, persona: Persona, connection: Connection
):
    """The validations exist because Atlas drops these silently."""
    with pytest.raises(InvalidRequestError):
        validate_metadata_actions({PersonaMetadataAction.DQ_READ})

    with pytest.raises(InvalidRequestError, match="concrete type names"):
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.ASSET_TYPE,
            operator=DynamicPolicyOperator.EQ,
            value=["Table*"],
        )

    assert connection.qualified_name
    static = Persona.create_metadata_policy(
        name=f"{MODULE_NAME}-static",
        persona_id=persona.guid,
        policy_type=AuthPolicyType.ALLOW,
        actions={PersonaMetadataAction.READ},
        connection_qualified_name=connection.qualified_name,
        resources={f"entity:{connection.qualified_name}"},
    )
    with pytest.raises(InvalidRequestError, match="atlas_abac"):
        Persona.update_dynamic_metadata_policy(
            static,
            rules=[
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.ASSET_TYPE,
                    operator=DynamicPolicyOperator.EQ,
                    value=["Table"],
                )
            ],
        )


@pytest.mark.order(after="test_atlas_refuses_what_the_sdk_refuses")
def test_the_policy_is_listed_on_the_persona(
    client: AtlanClient, persona: Persona, created_policy: AuthPolicy
):
    one = client.asset.get_by_guid(
        guid=persona.guid, asset_type=Persona, ignore_relationships=False
    )
    assert one.policies
    assert created_policy.guid in {policy.guid for policy in one.policies}


@pytest.fixture(scope="module")
def atlan_tag(client: AtlanClient) -> Generator[str, None, None]:
    """A real tag, so the rule goes through the tag cache like a caller's would."""
    client.typedef.create(AtlanTagDef.create(name=TAG_NAME, color=AtlanTagColor.GREEN))
    yield TAG_NAME
    wait_for_successful_tagdef_purge(name=TAG_NAME, client=client)


@pytest.mark.order(after="test_the_policy_is_listed_on_the_persona")
@pytest.mark.parametrize(
    "label,build_rules,expected",
    [
        (
            "set-valued attributes",
            lambda conn, domain, tag: [
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.ASSET_TYPE,
                    operator=DynamicPolicyOperator.NEQ,
                    value=["Table"],
                ),
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.TAGS,
                    operator=DynamicPolicyOperator.EQ,
                    value=[tag],
                ),
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.DOMAINS,
                    operator=DynamicPolicyOperator.NEQ,
                    value=[domain],
                ),
            ],
            [
                ("__typeName.keyword", "NOT_IN"),
                ("__traitNames", "IN"),
                ("domainGUIDs", "NOT_IN"),
            ],
        ),
        (
            "text attributes",
            lambda conn, domain, tag: [
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME,
                    operator=DynamicPolicyOperator.STARTS_WITH,
                    value=[f"{conn}/SALES"],
                ),
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.DATABASE_QUALIFIED_NAME,
                    operator=DynamicPolicyOperator.ENDS_WITH,
                    value=["_RAW"],
                ),
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
                    operator=DynamicPolicyOperator.EQUALS,
                    value=[f"{conn}/SALES/ORDERS"],
                ),
            ],
            [
                ("schemaQualifiedName", "STARTS_WITH"),
                ("databaseQualifiedName", "ENDS_WITH"),
                ("qualifiedName", "EQUALS"),
            ],
        ),
        (
            "the remaining negation",
            lambda conn, domain, tag: [
                DynamicPolicyRule(
                    attribute=DynamicPolicyAttribute.DATABASE_QUALIFIED_NAME,
                    operator=DynamicPolicyOperator.NOT_EQUALS,
                    value=[f"{conn}/ARCHIVE"],
                ),
            ],
            [("databaseQualifiedName", "NOT_IN")],
        ),
    ],
)
def test_every_attribute_and_operator_survives_a_round_trip(
    client: AtlanClient,
    persona: Persona,
    connection: Connection,
    domain: DataDomain,
    atlan_tag: str,
    label: str,
    build_rules,
    expected,
):
    """All six attributes and all six operators, in policies Atlas accepts.

    Each attribute is stored differently - tags as objects carrying their
    internal name, domains nested under a key, text as a list - so the
    assertion that matters is that what comes back is what was sent.

    Three rules per policy because that is Atlas's ceiling (MAX_RULES); a
    fourth is refused outright, which the test below covers.
    """
    assert connection.qualified_name
    conn = connection.qualified_name
    rules = build_rules(conn, domain, atlan_tag)
    sent = build_policy_filter_criteria(
        rules, connection_qualified_name=conn, match_any=False, client=client
    )
    policy = Persona.create_dynamic_metadata_policy(
        name=f"{MODULE_NAME}-{label.replace(' ', '-')}",
        persona_id=persona.guid,
        policy_type=AuthPolicyType.ALLOW,
        actions={PersonaMetadataAction.READ, PersonaMetadataAction.UPDATE},
        rules=rules,
        connection_qualified_name=conn,
        match_any=False,
        client=client,
    )
    created = client.asset.save(policy).assets_created(asset_type=AuthPolicy)[0]
    try:
        stored = _fetch(client, created.guid)
        assert stored.policy_filter_criteria == sent

        criteria = json.loads(stored.policy_filter_criteria)
        group = criteria["entity"]["criterion"][1]
        # match_any=False means every rule has to hold.
        assert group["condition"] == "AND"
        assert criteria["filterSchema"]["condition"] == "AND"
        assert [
            (c["attributeName"], c["operator"]) for c in group["criterion"]
        ] == expected

        if any(name == "__traitNames" for name, _ in expected):
            # A tag travels as an object carrying the internal (hashed) name,
            # not the one a person types.
            tag = next(
                c for c in group["criterion"] if c["attributeName"] == "__traitNames"
            )["attributeValue"][0]
            assert tag["displayName"] == atlan_tag
            assert tag["name"] and tag["name"] != atlan_tag
            assert tag["tagValues"] == []

        if any(name == "domainGUIDs" for name, _ in expected):
            # "isn't" never expands, so the list is exactly what was given.
            dom = next(
                c for c in group["criterion"] if c["attributeName"] == "domainGUIDs"
            )
            assert dom["attributeValue"] == [domain.guid]

        assert parse_policy_filter_criteria(stored.policy_filter_criteria) == rules
    finally:
        delete_asset(client, guid=created.guid, asset_type=AuthPolicy)


@pytest.mark.order(after="test_every_attribute_and_operator_survives_a_round_trip")
def test_atlas_refuses_a_fourth_rule(client: AtlanClient, connection: Connection):
    """Atlas caps a policy at three rules; the SDK refuses before the call.

    ATLAS-400-00-029 rejects the whole policy at save time, so a caller who
    only built the criteria would not find out until much later.
    """
    assert connection.qualified_name
    rules = [
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.QUALIFIED_NAME,
            operator=DynamicPolicyOperator.STARTS_WITH,
            value=[f"{connection.qualified_name}/P{i}"],
        )
        for i in range(4)
    ]
    with pytest.raises(InvalidRequestError, match="at most 3"):
        build_policy_filter_criteria(
            rules, connection_qualified_name=connection.qualified_name
        )


@pytest.mark.order(after="test_every_attribute_and_operator_survives_a_round_trip")
def test_a_policy_can_span_every_connection(client: AtlanClient, persona: Persona):
    """Leaving the connection out scopes the policy to the whole catalog."""
    rules = [
        DynamicPolicyRule(
            attribute=DynamicPolicyAttribute.ASSET_TYPE,
            operator=DynamicPolicyOperator.EQ,
            value=["View"],
        )
    ]
    policy = Persona.create_dynamic_metadata_policy(
        name=f"{MODULE_NAME}-all-connections",
        persona_id=persona.guid,
        policy_type=AuthPolicyType.ALLOW,
        actions={PersonaMetadataAction.READ},
        rules=rules,
    )
    created = client.asset.save(policy).assets_created(asset_type=AuthPolicy)[0]
    try:
        stored = _fetch(client, created.guid)
        assert stored.policy_filter_criteria
        assert stored.connection_qualified_name is None
        scope = json.loads(stored.policy_filter_criteria)["entity"]["criterion"][0]
        assert scope == {
            "attributeName": "connectionQualifiedName",
            "attributeValue": "default/",
            "operator": "STARTS_WITH",
        }
        assert parse_policy_filter_criteria(stored.policy_filter_criteria) == rules
    finally:
        delete_asset(client, guid=created.guid, asset_type=AuthPolicy)
