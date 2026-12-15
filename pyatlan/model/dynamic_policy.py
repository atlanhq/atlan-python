# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Rule-based (ABAC) metadata policies for personas.

A static metadata policy names the assets it covers. A dynamic one describes
them: "every View in this connection", "anything not tagged PII". Atlas stores
that description in ``AuthPolicy.policy_filter_criteria`` as a single JSON
string holding up to three keys:

* ``entity`` — the criterion tree Atlas evaluates. This alone enforces.
* ``filterSchema`` — the same rules in the shape the UI edits them in. Without
  it the policy works but cannot be opened in the UI.
* ``config`` — a generated Elasticsearch query plus UI state. Written by the
  console but never read back by it: reopening a policy reads ``filterSchema``
  alone and regenerates the query. Atlan's MCP server reads only
  ``policyScope``. So it is not written here, and a policy carrying ``entity``
  and ``filterSchema`` is fully editable, preview included.

Both trees are generated from one list of :class:`DynamicPolicyRule`, so they
can never disagree.

Atlas drops a rule it does not understand **silently** — the policy saves and
covers nothing. Everything here is therefore validated before the call: the
attributes, the six operators, which operators each attribute takes, and the
ten actions a metadata policy accepts.
"""

from __future__ import annotations

import json
from enum import Enum
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Union

from pyatlan.errors import ErrorCode
from pyatlan.model.enums import PersonaMetadataAction
from pyatlan.model.search import Bool, Prefix, Query, Term, Terms, Wildcard

if TYPE_CHECKING:
    from pyatlan.client.atlan import AtlanClient
    from pyatlan.model.assets import DataDomain


class DynamicPolicyOperator(str, Enum):
    """How a rule compares its attribute, in the vocabulary the UI stores.

    ``EQ``/``NEQ`` are for attributes whose value is a set (asset types, tags,
    domains); the others are for free-text attributes.
    """

    EQ = "eq"
    NEQ = "neq"
    EQUALS = "equals"
    NOT_EQUALS = "notEquals"
    STARTS_WITH = "startsWith"
    ENDS_WITH = "endsWith"


class DynamicPolicyAttribute(str, Enum):
    """The asset attributes a dynamic metadata policy can filter on."""

    ASSET_TYPE = "__typeName.keyword"
    TAGS = "__traitNames"
    SCHEMA_QUALIFIED_NAME = "schemaQualifiedName"
    DATABASE_QUALIFIED_NAME = "databaseQualifiedName"
    QUALIFIED_NAME = "qualifiedName"
    DOMAINS = "dataDomain"


# Per attribute: the label the UI shows, the operators it accepts, and the name
# Atlas knows it by — which is not always the key the UI uses (`dataDomain` is
# stored as `domainGUIDs`).
_LABELS: Dict[DynamicPolicyAttribute, str] = {
    DynamicPolicyAttribute.ASSET_TYPE: "Asset type",
    DynamicPolicyAttribute.TAGS: "Tags",
    DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME: "Schema qualified name",
    DynamicPolicyAttribute.DATABASE_QUALIFIED_NAME: "Database qualified name",
    DynamicPolicyAttribute.QUALIFIED_NAME: "Qualified name",
    DynamicPolicyAttribute.DOMAINS: "Domains",
}

_BACKEND_NAMES: Dict[DynamicPolicyAttribute, str] = {
    DynamicPolicyAttribute.DOMAINS: "domainGUIDs",
}

_SET_OPERATORS = frozenset({DynamicPolicyOperator.EQ, DynamicPolicyOperator.NEQ})
_TEXT_OPERATORS = frozenset(
    {
        DynamicPolicyOperator.EQUALS,
        DynamicPolicyOperator.NOT_EQUALS,
        DynamicPolicyOperator.STARTS_WITH,
        DynamicPolicyOperator.ENDS_WITH,
    }
)

_ALLOWED_OPERATORS: Dict[DynamicPolicyAttribute, frozenset] = {
    DynamicPolicyAttribute.ASSET_TYPE: _SET_OPERATORS,
    DynamicPolicyAttribute.TAGS: _SET_OPERATORS,
    DynamicPolicyAttribute.DOMAINS: _SET_OPERATORS,
    DynamicPolicyAttribute.SCHEMA_QUALIFIED_NAME: _TEXT_OPERATORS,
    DynamicPolicyAttribute.DATABASE_QUALIFIED_NAME: _TEXT_OPERATORS,
    DynamicPolicyAttribute.QUALIFIED_NAME: _TEXT_OPERATORS,
}

# The UI's own mapping. Both negations collapse to NOT_IN: Atlas declares a
# NOT_EQUALS operator but the product never emits it, so neither do we — IN /
# NOT_IN / EQUALS / STARTS_WITH / ENDS_WITH is what Atlas has been exercised
# against.
_TO_BACKEND_OPERATOR: Dict[DynamicPolicyOperator, str] = {
    DynamicPolicyOperator.EQ: "IN",
    DynamicPolicyOperator.NEQ: "NOT_IN",
    DynamicPolicyOperator.EQUALS: "EQUALS",
    DynamicPolicyOperator.NOT_EQUALS: "NOT_IN",
    DynamicPolicyOperator.STARTS_WITH: "STARTS_WITH",
    DynamicPolicyOperator.ENDS_WITH: "ENDS_WITH",
}

#: The actions a dynamic metadata policy accepts. ``PersonaMetadataAction``
#: also carries four ``DQ_*`` values, which belong to data-quality policies —
#: Atlas rejects them here, so they are refused up front rather than saved into
#: a policy that silently does nothing.
DYNAMIC_METADATA_ACTIONS: frozenset = frozenset(
    action for action in PersonaMetadataAction if not action.name.startswith("DQ_")
)

#: What a rule holds: text, a set of names, or — for domains — a GUID and a
#: qualified name per domain, since one without the other cannot be expanded.
DomainRef = Dict[str, str]
RuleValue = Union[str, List[str], List[DomainRef], List["DataDomain"]]

_CONNECTION_ATTRIBUTE = "connectionQualifiedName"
_ALL_CONNECTIONS_PREFIX = "default/"

#: A subdomain's qualified name nests under its parent's.
_SUBDOMAIN_INFIX = "/domain/"

#: Atlas refuses a policy with more rules than this
#: (``ATLAS-400-00-029: maximum of 3 conditions are supported currently``).
#: The connection scope is not counted, so three rules plus a connection is
#: accepted. The console shows the same ceiling as "up to 3 filters for now".
MAX_RULES = 3

#: A general-access policy carries no rules at all — the UI marks it with this
#: scope and it covers every asset. It is stored on the same field as a
#: rule-based policy, so the two have to be told apart before either is read.
_ALL_ASSETS_SCOPE = "allAssets"

#: ``policyServiceName`` on a dynamic (ABAC) metadata policy. A static policy
#: carries ``"atlas"`` and stores no filter criteria, so reading one as a
#: dynamic policy is a mistake worth being able to test for.
DYNAMIC_POLICY_SERVICE_NAME = "atlas_abac"


class DynamicPolicyRule:
    """One condition in a dynamic metadata policy.

    ``value`` is a list for the set-valued attributes (asset types, tag names,
    domain GUIDs) and a string for the free-text ones.
    """

    def __init__(
        self,
        *,
        attribute: DynamicPolicyAttribute,
        operator: DynamicPolicyOperator,
        value: RuleValue,
    ):
        if not isinstance(attribute, DynamicPolicyAttribute):
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                attribute, "attribute", "DynamicPolicyAttribute values"
            )
        if not isinstance(operator, DynamicPolicyOperator):
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                operator, "operator", "DynamicPolicyOperator values"
            )
        allowed = _ALLOWED_OPERATORS[attribute]
        if operator not in allowed:
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                operator.value,
                f"operator for {attribute.value}",
                "operators: " + ", ".join(sorted(o.value for o in allowed)),
            )
        self._validate_value(attribute, operator, value)
        self.attribute = attribute
        self.operator = operator
        if attribute is DynamicPolicyAttribute.DOMAINS:
            # Normalise a DataDomain asset down to the fields a policy stores,
            # so a rule written from an asset equals the same rule read back.
            value = _domain_refs(value)
        self.value = value

    @staticmethod
    def _validate_value(
        attribute: DynamicPolicyAttribute,
        operator: DynamicPolicyOperator,
        value: RuleValue,
    ) -> None:
        if operator in _SET_OPERATORS:
            if not isinstance(value, list) or not value:
                raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                    value, f"value for {attribute.value}", "non-empty list of strings"
                )
            if attribute is DynamicPolicyAttribute.DOMAINS:
                # Domains carry a GUID and a qualified name, not a bare string;
                # _domain_refs checks the shape where it is read.
                return
            if not all(isinstance(v, str) and v for v in value):
                raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                    value, f"value for {attribute.value}", "non-empty strings"
                )
            # Atlas matches a type name exactly; a wildcard saves and matches
            # nothing, which is the failure this whole class exists to prevent.
            if attribute is DynamicPolicyAttribute.ASSET_TYPE and any(
                "*" in v or "?" in v for v in value
            ):
                raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                    value,
                    DynamicPolicyAttribute.ASSET_TYPE.value,
                    "concrete type names, not patterns",
                )
        else:
            # The product stores a text value as a one-element list, so accept
            # either form and normalise on the way out.
            values = [value] if isinstance(value, str) else value
            if not isinstance(values, list) or not values:
                raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                    value,
                    f"value for {attribute.value}",
                    "a non-empty string, or a non-empty list of them",
                )
            if not all(isinstance(v, str) and v for v in values):
                raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                    value, f"value for {attribute.value}", "non-empty strings"
                )

    def __repr__(self) -> str:
        return (
            f"{self.attribute.value} {_TO_BACKEND_OPERATOR[self.operator]} "
            f"{self.value!r}"
        )

    def __eq__(self, other: Any) -> bool:
        return (
            isinstance(other, DynamicPolicyRule)
            and other.attribute is self.attribute
            and other.operator is self.operator
            and other.value == self.value
        )


def _tag_objects(
    names: List[str], client: Optional[AtlanClient]
) -> List[Dict[str, Any]]:
    """Tags travel as objects carrying the tag's INTERNAL name.

    A policy written with the human name saves and matches nothing, so the
    display name is resolved through the tag cache and both are recorded, the
    way the UI stores them.
    """
    if client is None:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            "None", "client", "an AtlanClient, needed to resolve tag names"
        )
    resolved = []
    for display_name in names:
        internal = client.atlan_tag_cache.get_id_for_name(display_name)
        if not internal:
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                display_name, "tag name", "tags that exist on this tenant"
            )
        resolved.append(
            {"tagValues": [], "name": internal, "displayName": display_name}
        )
    return resolved


def _domain_refs(value: Any) -> List[DomainRef]:
    """The domains a rule names, as ``guid`` / ``qualifiedName`` / ``name``.

    Accepts a ``DataDomain``, a mapping, or a bare GUID string. A GUID on its
    own is allowed here because that is all an ``entity`` tree stores, so a
    policy written by anything can still be read back; writing one needs the
    qualified name too, which :func:`_writable_domain_refs` enforces.
    """
    refs: List[DomainRef] = []
    for entry in value:
        guid: Any
        qualified_name: Any
        name: Any
        if isinstance(entry, str):
            guid, qualified_name, name = entry, "", ""
        else:
            guid = getattr(entry, "guid", None) or (
                entry.get("guid") if isinstance(entry, dict) else None
            )
            qualified_name = getattr(entry, "qualified_name", None) or (
                entry.get("qualifiedName") if isinstance(entry, dict) else None
            )
            name = getattr(entry, "name", None) or (
                entry.get("name") if isinstance(entry, dict) else None
            )
        if not guid:
            raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
                entry,
                "domain",
                "a DataDomain, or a mapping with 'guid' and 'qualifiedName'",
            )
        refs.append(
            {
                "guid": guid,
                "qualifiedName": qualified_name or "",
                "name": name or "",
            }
        )
    return refs


def _writable_domain_refs(value: Any) -> List[DomainRef]:
    """The same refs, refused unless each carries a qualified name.

    Writing needs it twice over: the subdomain expansion keys on it, and the
    console renders the rule from it. A rule parsed out of an ``entity`` tree
    has only GUIDs, so saving one needs the domains looked up first.
    """
    refs = _domain_refs(value)
    bare = [ref["guid"] for ref in refs if not ref["qualifiedName"]]
    if bare:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            ", ".join(bare),
            "domain",
            "domains carrying a qualifiedName (look them up with "
            "client.asset.get_by_guid before saving)",
        )
    return refs


def _with_subdomains(
    refs: List[Dict[str, str]], client: Optional[AtlanClient]
) -> List[str]:
    """Every GUID an "is one of" domain rule has to list.

    An asset's ``domainGUIDs`` holds only the domain it sits in, so a rule
    naming a parent domain covers nothing below it unless each subdomain is
    listed too. The console expands the list at save time and so does this;
    subdomains created later are picked up the next time the policy is saved.

    The subdomains are found through the search index, which lags a write by a
    few seconds. A subdomain created moments earlier can therefore be missed,
    leaving it outside the policy until the policy is saved again. The console
    reads the same index and has the same race.
    """
    if client is None:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            "None", "client", "an AtlanClient, needed to resolve subdomains"
        )
    from pyatlan.model.assets import DataDomain
    from pyatlan.model.fluent_search import FluentSearch

    guids = [ref["guid"] for ref in refs]
    prefixes = [ref["qualifiedName"] + _SUBDOMAIN_INFIX for ref in refs]
    search = FluentSearch().where(FluentSearch.asset_type(DataDomain))
    for prefix in prefixes:
        search = search.where_some(DataDomain.QUALIFIED_NAME.startswith(prefix))
    search = search.min_somes(1).include_on_results(DataDomain.QUALIFIED_NAME)
    for descendant in search.execute(client=client):
        if descendant.guid and descendant.guid not in guids:
            guids.append(descendant.guid)
    return guids


def _rule_value(rule: DynamicPolicyRule, client: Optional[AtlanClient]) -> Any:
    if rule.attribute is DynamicPolicyAttribute.TAGS:
        return _tag_objects([str(name) for name in rule.value], client)
    if rule.operator in _TEXT_OPERATORS:
        # A text rule carries a list even when it holds one value: that is
        # what the product saves, and a bare string is not read back.
        return [rule.value] if isinstance(rule.value, str) else list(rule.value)
    return rule.value


def _criterion(
    rule: DynamicPolicyRule, client: Optional[AtlanClient]
) -> Dict[str, Any]:
    """The rule as Atlas evaluates it."""
    operator = _TO_BACKEND_OPERATOR[rule.operator]
    if rule.attribute is DynamicPolicyAttribute.DOMAINS:
        refs = _writable_domain_refs(rule.value)
        # Only "is one of" expands; "isn't" keeps exactly what it was given,
        # the way the console does it.
        value: Any = (
            _with_subdomains(refs, client)
            if operator == "IN"
            else [ref["guid"] for ref in refs]
        )
    else:
        value = _rule_value(rule, client)
    return {
        "attributeName": _BACKEND_NAMES.get(rule.attribute, rule.attribute.value),
        "attributeValue": value,
        "operator": operator,
    }


def _filter_rule(
    rule: DynamicPolicyRule, client: Optional[AtlanClient]
) -> Dict[str, Any]:
    """The rule as the UI edits it.

    Same content as the criterion, but keyed on the UI's own attribute name and
    operator — and tags are wrapped in a ``classifications`` object rather than
    sitting bare.
    """
    if rule.attribute is DynamicPolicyAttribute.DOMAINS:
        # Domains are nested, not bare. The console embeds a whole DataDomain
        # snapshot here, but reads back only the GUID and the qualified name —
        # the rest is its tree widget's own state, which it rebuilds on open.
        # This keeps the SELECTION, never the expanded subdomains: that is what
        # the editor shows, and expanding it here would make every subdomain
        # look hand-picked.
        value: Any = {
            "domains": [
                {
                    "typeName": "DataDomain",
                    "guid": ref["guid"],
                    "attributes": {
                        "qualifiedName": ref["qualifiedName"],
                        "name": ref["name"],
                    },
                }
                for ref in _writable_domain_refs(rule.value)
            ]
        }
    else:
        value = _rule_value(rule, client)
        if rule.attribute is DynamicPolicyAttribute.TAGS:
            value = {"classifications": value}
    return {
        "key": rule.attribute.value,
        "operator": rule.operator.value,
        "value": value,
        "isLocked": False,
        "isMuted": False,
        "label": _LABELS[rule.attribute],
    }


def build_policy_filter_criteria(
    rules: List[DynamicPolicyRule],
    *,
    connection_qualified_name: Optional[str] = None,
    match_any: bool = True,
    client: Optional[AtlanClient] = None,
) -> str:
    """The ``policy_filter_criteria`` string for ``rules``.

    The rules sit inside a group, and that group is ANDed with a connection
    scope — one connection when ``connection_qualified_name`` is given, every
    connection otherwise. ``match_any`` picks whether an asset has to satisfy
    one rule or all of them.
    """
    if not rules:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            rules, "rules", "at least one DynamicPolicyRule"
        )
    if len(rules) > MAX_RULES:
        # Caught here rather than at save: Atlas rejects the whole policy, and
        # a caller who only built the criteria would not find out until later.
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            len(rules), "rules", f"at most {MAX_RULES} rules"
        )
    group_condition = "OR" if match_any else "AND"
    scope: Dict[str, Any] = (
        {
            "attributeName": _CONNECTION_ATTRIBUTE,
            "attributeValue": connection_qualified_name,
            "operator": "EQUALS",
        }
        if connection_qualified_name
        else {
            "attributeName": _CONNECTION_ATTRIBUTE,
            "attributeValue": _ALL_CONNECTIONS_PREFIX,
            "operator": "STARTS_WITH",
        }
    )
    entity = {
        "condition": "AND",
        "criterion": [
            scope,
            {
                "condition": group_condition,
                "criterion": [_criterion(r, client) for r in rules],
            },
        ],
    }
    filter_schema = {
        "condition": group_condition,
        "isGroupLocked": False,
        "rules": [_filter_rule(r, client) for r in rules],
    }
    return json.dumps({"entity": entity, "filterSchema": filter_schema})


_FROM_BACKEND_OPERATOR: Dict[str, Dict[str, DynamicPolicyOperator]] = {
    "set": {"IN": DynamicPolicyOperator.EQ, "NOT_IN": DynamicPolicyOperator.NEQ},
    "text": {
        "EQUALS": DynamicPolicyOperator.EQUALS,
        "NOT_IN": DynamicPolicyOperator.NOT_EQUALS,
        "NOT_EQUALS": DynamicPolicyOperator.NOT_EQUALS,
        "STARTS_WITH": DynamicPolicyOperator.STARTS_WITH,
        "ENDS_WITH": DynamicPolicyOperator.ENDS_WITH,
    },
}

_BY_BACKEND_NAME: Dict[str, DynamicPolicyAttribute] = {
    _BACKEND_NAMES.get(attribute, attribute.value): attribute
    for attribute in DynamicPolicyAttribute
}


def _loads(criteria: str) -> Dict[str, Any]:
    try:
        parsed = json.loads(criteria)
    except (TypeError, ValueError) as err:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            str(err), "criteria", "the policy's filter criteria JSON"
        )
    return parsed if isinstance(parsed, dict) else {}


def is_all_assets_policy(criteria: str) -> bool:
    """True when the policy grants general access to every asset.

    Such a policy sits on the same field as a rule-based one but has no rules,
    so callers reading a policy must tell the two apart before acting on an
    empty rule list.
    """
    return _loads(criteria).get("policyScope") == _ALL_ASSETS_SCOPE


def parse_policy_filter_criteria(criteria: str) -> List[DynamicPolicyRule]:
    """The rules inside a stored policy, for reading one back or diffing it.

    Reads the ``entity`` tree, which is the one Atlas enforces, so a policy
    written by anything — the UI, a script, this module — comes back the same.
    The connection scope is not a rule and is left out.

    Domains are the exception: ``entity`` holds the selection *plus* every
    subdomain under it, so reading from there would report domains nobody
    chose. The selection itself lives in ``filterSchema``, and that is what
    comes back when the policy carries one.
    """
    parsed = _loads(criteria)
    if parsed.get("policyScope") == _ALL_ASSETS_SCOPE:
        # Returning an empty list here would read as "covers nothing" for a
        # policy that covers everything, so refuse rather than invite that.
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            _ALL_ASSETS_SCOPE,
            "criteria",
            "a rule-based policy; this one grants general access to every "
            "asset and has no rules (see is_all_assets_policy)",
        )
    entity = parsed.get("entity") or {}
    selected = _selected_domains(parsed.get("filterSchema") or {})
    rules: List[DynamicPolicyRule] = []
    for node in entity.get("criterion") or []:
        for criterion in node.get("criterion") or []:
            rule = _parse_criterion(criterion)
            if rule is None:
                continue
            if rule.attribute is DynamicPolicyAttribute.DOMAINS and selected:
                rule.value = selected
            rules.append(rule)
    return rules


def _selected_domains(filter_schema: Dict[str, Any]) -> List[Dict[str, str]]:
    """The domains a Domains rule actually names, before expansion."""
    for rule in filter_schema.get("rules") or []:
        if rule.get("key") != DynamicPolicyAttribute.DOMAINS.value:
            continue
        domains = (rule.get("value") or {}).get("domains")
        if not isinstance(domains, list):
            continue
        return [
            {
                "guid": domain.get("guid", ""),
                "qualifiedName": (domain.get("attributes") or {}).get(
                    "qualifiedName", ""
                ),
                "name": (domain.get("attributes") or {}).get("name", ""),
            }
            for domain in domains
            if isinstance(domain, dict) and domain.get("guid")
        ]
    return []


def _parse_criterion(criterion: Dict[str, Any]) -> Optional[DynamicPolicyRule]:
    attribute = _BY_BACKEND_NAME.get(criterion.get("attributeName", ""))
    if attribute is None:
        return None
    family = "set" if _ALLOWED_OPERATORS[attribute] is _SET_OPERATORS else "text"
    operator = _FROM_BACKEND_OPERATOR[family].get(criterion.get("operator", ""))
    if operator is None:
        return None
    value = criterion.get("attributeValue")
    if value is None:
        return None
    if attribute is DynamicPolicyAttribute.TAGS and isinstance(value, list):
        # Stored as objects; the display name is what a caller works with.
        value = [
            t["displayName"]
            for t in value
            if isinstance(t, dict) and t.get("displayName")
        ]
    return DynamicPolicyRule(attribute=attribute, operator=operator, value=value)


def validate_metadata_actions(actions: Set[PersonaMetadataAction]) -> None:
    """Refuse the actions Atlas would drop rather than reject.

    ``PersonaMetadataAction`` also carries data-quality actions, which belong
    to a different policy kind.
    """
    if not actions:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            actions, "actions", "at least one PersonaMetadataAction"
        )
    unsupported = sorted(
        action.value for action in actions if action not in DYNAMIC_METADATA_ACTIONS
    )
    if unsupported:
        raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
            ", ".join(unsupported),
            "actions",
            "actions: " + ", ".join(sorted(a.value for a in DYNAMIC_METADATA_ACTIONS)),
        )


def policy_coverage_query(
    rules: List[DynamicPolicyRule],
    *,
    connection_qualified_name: Optional[str] = None,
    match_any: bool = True,
    client: Optional[AtlanClient] = None,
) -> Query:
    """A query matching the assets ``rules`` describe.

    There is no endpoint that validates a policy, so the way to see what one
    covers is to run its own rules as a search. Pass the result to an index
    search and read the count.

    **This is not the number the console shows**, and the difference is not a
    bug in either: the console also restricts the count to a fixed list of
    catalog supertypes, which changes as types are added. Hard-coding that list
    here would bake in something that drifts, and a count quietly disagreeing
    with the console is worse than no count. Only ``__state: ACTIVE`` is
    applied, since a deleted asset is covered by nothing.

    One gap is worth stating to whoever reads the number: a tag rule counts
    propagated tags, matching the console, but access checks ignore propagated
    tags unless the tenant turns that on. So a tag-scoped policy can report
    more assets than it actually governs.
    """
    criteria = json.loads(
        build_policy_filter_criteria(
            rules,
            connection_qualified_name=connection_qualified_name,
            match_any=match_any,
            client=client,
        )
    )
    return Bool(
        filter=[
            Bool(
                must=[
                    _as_query(criteria["entity"]),
                    Term(field="__state", value="ACTIVE"),
                ]
            )
        ]
    )


def _tag_query(internal_names: List[str], operator: str) -> Query:
    """A tag rule counts assets the tag reached as well as those it was put on.

    A policy's rule names ``__traitNames`` only, but a tag also propagates and
    the console counts both, so counting direct assignments alone would report
    far fewer assets than the console shows for the same policy.
    """
    direct = Terms(field="__traitNames", values=internal_names)
    propagated = Terms(field="__propagatedTraitNames", values=internal_names)
    if operator == "NOT_IN":
        return Bool(must=[Bool(must_not=[direct]), Bool(must_not=[propagated])])
    return Bool(should=[direct, propagated])


def _as_query(node: Dict[str, Any]) -> Query:
    """One criterion node as its search equivalent."""
    if "criterion" in node:
        children = [_as_query(c) for c in node["criterion"]]
        if node.get("condition", "AND") == "AND":
            return Bool(must=children)
        return Bool(should=children)

    name = node["attributeName"]
    value = node["attributeValue"]
    operator = node["operator"]
    if name == "__traitNames" and isinstance(value, list):
        # Stored as objects; the index holds the internal name.
        return _tag_query(
            [t["name"] for t in value if isinstance(t, dict) and t.get("name")],
            operator,
        )

    if operator in ("IN", "NOT_IN"):
        terms = Terms(field=name, values=value if isinstance(value, list) else [value])
        return Bool(must_not=[terms]) if operator == "NOT_IN" else terms

    # A text rule's value is stored as a list, so read every entry and treat
    # several of them the way IN does: any one of them matching is a match.
    values = value if isinstance(value, list) else [value]
    if operator == "EQUALS":
        parts: List[Query] = [Term(field=name, value=v) for v in values]
    elif operator == "STARTS_WITH":
        parts = [Prefix(field=name, value=v) for v in values]
    elif operator == "ENDS_WITH":
        parts = [Wildcard(field=name, value=f"*{v}") for v in values]
    else:
        parts = []
    if parts:
        return parts[0] if len(parts) == 1 else Bool(should=parts)
    raise ErrorCode.INVALID_PARAMETER_VALUE.exception_with_parameters(
        operator, "operator", "operators: IN, NOT_IN, EQUALS, STARTS_WITH, ENDS_WITH"
    )
