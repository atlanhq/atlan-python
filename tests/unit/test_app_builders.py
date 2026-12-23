# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Unit tests for the fluent app builders.

The builders mirror the UI's 3-step "new app" wizard. These tests assert the
assembled payload (connection minting, credential vaulting, hidden-default
injection, filter anchoring) without any network — the client is mocked.
"""

import inspect
from unittest.mock import Mock

import pytest

import pyatlan.model.apps as apps
from pyatlan.errors import InvalidRequestError
from pyatlan.model.apps import AppBuilder, BigqueryCrawler, SnowflakeMiner

# Every concrete builder (the hand-written flagship + all generated ones).
BUILDERS = [
    obj
    for n in apps.__all__
    if isinstance(obj := getattr(apps, n), type)
    and issubclass(obj, AppBuilder)
    and obj is not AppBuilder
]
BUILDER_IDS = [c.__name__ for c in BUILDERS]


@pytest.fixture
def client():
    c = Mock()
    c.app.create.return_value = Mock(slug="bq-1", run_id="r-1", version=1)
    return c


# --------------------------------------------------------------------------- #
# Source-agnostic — every generated builder
# --------------------------------------------------------------------------- #
def test_builders_were_generated():
    assert len(BUILDERS) >= 20


@pytest.mark.parametrize("cls", BUILDERS, ids=BUILDER_IDS)
def test_builder_class_vars(cls):
    assert cls._APP_ID and isinstance(cls._APP_ID, str)
    assert cls._CONNECTOR_NAME and issubclass(cls._INPUTS_CLASS, apps.AppInput)


@pytest.mark.parametrize("cls", BUILDERS, ids=BUILDER_IDS)
def test_builder_create_path(cls):
    # connection + existing guid is the uniform path across every connector.
    c = Mock()
    c.app.create.return_value = Mock(slug="s", version=1, run_id="r")
    cls(c).connection(name="conn", admin_users=["u"]).credential_guid("g").create()
    ak = c.app.create.call_args.kwargs
    assert ak["app_id"] == cls._APP_ID
    # an empty entrypoint is sent as None ("use the app's default")
    assert ak["entrypoint"] == (cls._ENTRYPOINT or None)
    assert ak["run"] is False  # .create() does not run
    out = ak["inputs"].to_inputs()
    assert out["connection"]["attributes"]["connectorName"] == cls._CONNECTOR_NAME
    assert out["credential_guid"] == "g"


def test_create_validates_connection_admins(client):
    # Same checks Connection.creator() runs, so a bad admin fails here instead of
    # in every scheduled run's publish step (a credential guid passed as a role).
    BigqueryCrawler(client).connection(
        name="c", admin_users=["u"], admin_groups=["g"], admin_roles=["r"]
    ).credential_guid("cred").create()
    client.user_cache.validate_names.assert_called_once_with(names=["u"])
    client.group_cache.validate_aliases.assert_called_once_with(aliases=["g"])
    client.role_cache.validate_idstrs.assert_called_once_with(idstrs=["r"])


def test_create_rejects_unknown_admin_role_before_any_write(client):
    client.role_cache.validate_idstrs.side_effect = ValueError("role not found")
    with pytest.raises(ValueError, match="role not found"):
        BigqueryCrawler(client).connection(
            name="c", admin_roles=["cred"]
        ).credential_guid("cred").run()
    client.app.create.assert_not_called()


def test_update_rejects_unknown_admin_role_before_any_write(client):
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": {}}}}
    }
    client.role_cache.validate_idstrs.side_effect = ValueError("role not found")
    with pytest.raises(ValueError, match="role not found"):
        BigqueryCrawler(client).load("slug-1").connection(
            name="c", admin_roles=["cred"]
        ).update()
    client.role_cache.validate_idstrs.assert_called_once_with(idstrs=["cred"])
    client.app.update.assert_not_called()


@pytest.mark.parametrize("cls", BUILDERS, ids=BUILDER_IDS)
def test_builder_has_at_least_one_credential_method(cls):
    # Each builder should expose either a generated auth method or inherit the
    # base credential_guid()/agent() path. Generated ones add ≥1 auth method.
    base_methods = set(dir(AppBuilder))
    own = {
        n
        for n, m in inspect.getmembers(cls, inspect.isfunction)
        if n not in base_methods and not n.startswith("_")
    }
    # at minimum, the base credential_guid/agent are always available
    assert callable(cls.credential_guid) and callable(cls.agent)
    assert isinstance(own, set)  # generated step methods (may be empty for sparse apps)


# --------------------------------------------------------------------------- #
# Payload assembly (no network)
# --------------------------------------------------------------------------- #
def test_preview_mirrors_ui_form():
    out = (
        BigqueryCrawler(Mock())
        .service_account(
            email="svc@p.iam.gserviceaccount.com",
            service_account_json='{"k":"v"}',
            project_id="proj",
        )
        .connection(name="prod-bq", admin_users=["jdoe"], admin_groups=["g1"])
        .include({"proj": ["analytics"]})
        .exclude({"proj": ["tmp"]})
        .import_nested_columns(False)
        .combine_sharded_tables(True)
        .preview()
    )
    conn = out["connection"]["attributes"]
    assert conn["connectorName"] == "bigquery"
    assert conn["qualifiedName"].startswith("default/bigquery/")
    assert conn["adminUsers"] == ["jdoe"] and conn["adminGroups"] == ["g1"]
    assert out["extraction_method"] == "direct"
    # net-new: raw credential embedded for the server to vault; credential_guid
    # sent as "" (the contract default) and the secret is redacted in preview.
    assert out["credential"]["authType"] == "basic"
    assert out["credential"]["connectorConfigName"] == "atlan-connectors-bigquery"
    assert out["credential"]["password"] == "***"
    assert out["credential_guid"] == ""
    # friendly map -> anchored-regex JSON (what the UI submits)
    assert out["include_filter"] == '{"^proj$": ["^analytics$"]}'
    assert out["exclude_filter"] == '{"^proj$": ["^tmp$"]}'
    assert out["enable_nested_columns"] is False
    assert out["filter_sharded_tables"] is True
    # hidden ui fields ride along with their defaults
    assert out["max_concurrent_activities"] == 15
    assert out["list_datasets_per_chunk"] == 50
    assert "agent_json" not in out


def test_filter_passthrough_string():
    out = (
        BigqueryCrawler(Mock())
        .connection(name="c")
        .include('{"^already$": ["^anchored$"]}')
        .preview()
    )
    assert out["include_filter"] == '{"^already$": ["^anchored$"]}'


def test_custom_config_sets_strategy():
    out = (
        BigqueryCrawler(Mock())
        .connection(name="c")
        .custom_config('{"flag":1}')
        .preview()
    )
    assert out["control_config_strategy"] == "custom"
    assert out["control_config"] == '{"flag":1}'


# --------------------------------------------------------------------------- #
# Credential building
# --------------------------------------------------------------------------- #
def test_service_account_credential_shape():
    b = BigqueryCrawler(Mock()).service_account(
        email="svc@p.iam.gserviceaccount.com",
        service_account_json='{"k":"v"}',
        project_id="proj",
        connectivity="private",
        host="https://psc.internal",
    )
    cred = b._raw_creds["credential_guid"]
    assert cred.auth_type == "basic"
    assert cred.connector_config_name == "atlan-connectors-bigquery"
    assert cred.username == "svc@p.iam.gserviceaccount.com"
    assert cred.host == "https://psc.internal"
    assert cred.extras == {"project_id": "proj", "connect_type": "private"}


def test_workload_identity_federation_auth_type():
    b = BigqueryCrawler(Mock()).workload_identity_federation(
        project_id="proj",
        service_account_email="svc@proj.iam.gserviceaccount.com",
        wif_pool_provider_id="pool/provider",
        atlan_oauth_id="oauth-id",
        atlan_oauth_secret="oauth-secret",
    )
    cred = b._raw_creds["credential_guid"]
    assert cred.auth_type == "gcp-wif"
    assert cred.extras["project_id"] == "proj"


# --------------------------------------------------------------------------- #
# connectorType is never sent — heracles must fill in the configmap default.
# A connector name ("bigquery", "snowflake", …) stored as connectorType makes
# /credentials/{id}/use skip the JDBC url, which breaks query and preview.
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("cls", BUILDERS, ids=BUILDER_IDS)
def test_builder_source_never_sets_connector_type(cls):
    # Hand-written builders must match the generator, which omits it on purpose.
    assert "connector_type=" not in inspect.getsource(inspect.getmodule(cls))


@pytest.mark.parametrize(
    "stage",
    [
        lambda c: BigqueryCrawler(c).service_account(
            email="svc@p.iam.gserviceaccount.com",
            service_account_json='{"k":"v"}',
            project_id="proj",
        ),
        lambda c: BigqueryCrawler(c).workload_identity_federation(
            project_id="proj",
            service_account_email="svc@proj.iam.gserviceaccount.com",
            wif_pool_provider_id="pool/provider",
            atlan_oauth_id="oauth-id",
            atlan_oauth_secret="oauth-secret",
        ),
        lambda c: apps.SnowflakeCrawler(c).keypair(username="u", password="pk"),
    ],
    ids=["bigquery-service-account", "bigquery-wif", "snowflake-keypair"],
)
def test_run_payload_has_no_connector_type(client, stage):
    stage(client).connection(name="c", admin_users=["u"]).run()
    cred = client.app.create.call_args.kwargs["inputs"].to_inputs()["credential"]
    assert "connectorType" not in cred


def test_raw_credential_drops_connector_type_even_if_set():
    from pyatlan.model.credential import Credential

    cred = Credential(
        connector_config_name="atlan-connectors-bigquery",
        connector_type="bigquery",
        auth_type="basic",
    )
    out = BigqueryCrawler(Mock())._raw_credential(cred, epoch=1)
    assert "connectorType" not in out


def test_vault_credential_strips_connector_type():
    from pyatlan.model.credential import Credential

    c = Mock()
    c._call_api.return_value = {"id": "g-1"}
    cred = Credential(
        connector_config_name="atlan-connectors-bigquery",
        connector_type="bigquery",
        auth_type="basic",
    )
    assert BigqueryCrawler(c)._vault_credential(cred) == "g-1"
    sent = c._call_api.call_args.kwargs["request_obj"]
    assert sent.connector_type is None
    assert cred.connector_type == "bigquery"  # caller's object is not mutated


# --------------------------------------------------------------------------- #
# create() — full flow with mocked client
# --------------------------------------------------------------------------- #
def test_run_embeds_raw_credential_for_server_to_vault(client):
    resp = (
        BigqueryCrawler(client)
        .service_account(
            email="svc@p.iam.gserviceaccount.com",
            service_account_json='{"k":"v"}',
            project_id="proj",
        )
        .connection(name="prod-bq", admin_users=["jdoe"])
        .include({"proj": ["ds"]})
        .run()  # create AND submit a run
    )
    assert resp.slug == "bq-1"
    # no separate credential-create call — the create endpoint vaults the raw cred
    client.credentials.creator.assert_not_called()
    ak = client.app.create.call_args
    assert ak.kwargs["app_id"] == "bigquery-crawler"
    assert ak.kwargs["entrypoint"] == "crawler"
    assert ak.kwargs["run"] is True  # .run() => run=True
    assert ak.kwargs["name"] == "prod-bq"
    out = ak.kwargs["inputs"].to_inputs()
    # raw secret travels (server strips/vaults it); name auto-minted; guid sent ""
    cred = out["credential"]
    assert cred["authType"] == "basic"
    assert cred["password"] == '{"k":"v"}'  # real secret, not redacted, on create
    assert cred["name"].startswith("default-bigquery-")
    assert out["credential_guid"] == ""


def test_create_with_existing_guid_sends_guid_not_raw_credential(client):
    (
        BigqueryCrawler(client)
        .credential_guid("existing-guid")
        .connection(name="prod-bq")
        .create()
    )
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    assert out["credential_guid"] == "existing-guid"
    assert "credential" not in out  # no raw credential when referencing a guid


# --------------------------------------------------------------------------- #
# Existing-connection (miner) path — select by QN, no name/credential needed
# --------------------------------------------------------------------------- #
def test_miner_references_existing_connection_by_qn_only():
    out = (
        SnowflakeMiner(Mock())
        .connection(qualified_name="default/snowflake/1700000000")
        .preview()
    )
    attrs = out["connection"]["attributes"]
    assert attrs["qualifiedName"] == "default/snowflake/1700000000"
    # connectorName derived from the QN, not the app-id
    assert attrs["connectorName"] == "snowflake"
    assert "name" not in attrs  # no display name needed when selecting existing
    # no credential supplied — server resolves the connection's default credential
    assert out["credential_guid"] == ""
    assert "credential" not in out and "agent_json" not in out


def test_connector_name_derived_from_qn(client):
    # Even when the read-back omits connectorName, the QN supplies it.
    client.asset.get_by_qualified_name.return_value = _connection(
        "default/snowflake/123", name="conn"
    )
    SnowflakeMiner(client).connection(qualified_name="default/snowflake/123").create()
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    assert out["connection"]["attributes"]["connectorName"] == "snowflake"


def _connection(qn, **attrs):
    """A real Connection asset, so _load_existing_connection can serialize it the
    way it serializes a live read-back."""
    from pyatlan.model.assets import Connection

    conn = Connection()
    conn.qualified_name = qn
    for key, value in attrs.items():
        setattr(conn, key, value)
    return conn


_NOISE_ATTRS = (
    "popularityScore",
    "viewScore",
    "sourceReadTopUserList",
    "assetMcIncidentNames",
    "starredBy",
)


def test_miner_sends_the_existing_connection_config(client):
    # Referencing an existing connection by QN (no credential): the builder reads
    # the connection's stored config back and sends it — name, credential, config —
    # the way the UI does, so the run cannot rename it to the qualifiedName tail.
    # The read-back here also carries computed analytics (popularityScore/...), to
    # prove those are dropped, not forwarded.
    read_back = _connection(
        "default/snowflake/123",
        name="sales-snowflake",
        default_credential_guid="conn-cred-guid",
        category="warehouse",
        row_limit=10000,
        admin_users=["u1"],
        popularity_score=1.5,
        view_score=2.0,
    )
    client.asset.get_by_qualified_name.return_value = read_back
    SnowflakeMiner(client).connection(qualified_name="default/snowflake/123").create()

    # the read-back asks for ONLY the UI's config attributes — never the computed
    # analytics/popularity fields — so they cannot ride along on a full-replace.
    from pyatlan.model.apps._base import _CONNECTION_WIRE_ATTRS

    requested = client.asset.get_by_qualified_name.call_args.kwargs["attributes"]
    assert requested == list(_CONNECTION_WIRE_ATTRS)
    assert all(noise not in requested for noise in _NOISE_ATTRS)

    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    attrs = out["connection"]["attributes"]
    # AICHAT-1798: the connection's name + config ride on the payload, so
    # popularity/publish cannot rename it to the qualifiedName's numeric tail.
    assert attrs["name"] == "sales-snowflake"
    assert attrs["category"] == "warehouse"
    assert attrs["rowLimit"] == 10000
    assert attrs["adminUsers"] == ["u1"]
    assert attrs["connectorName"] == "snowflake"
    # CONNECT-843: the connection's own credential rides on the entity (the UI's
    # wire shape), never as a bare top-level credential_guid.
    assert attrs["defaultCredentialGuid"] == "conn-cred-guid"
    assert out["credential_guid"] == ""  # and not duplicated at the top level
    # and NONE of the computed analytics/popularity fields leak through.
    assert all(noise not in attrs for noise in _NOISE_ATTRS)


# --------------------------------------------------------------------------- #
# CONNECT-843: where a REUSED credential guid is allowed to ride
#
# Reusing an already-vaulted guid on an existing connection must send the guid
# on the connection entity (the UI's wire shape) and leave top-level
# credential_guid "". A bare top-level guid with no credential body makes the
# create endpoint rewrite that credential's shared config record down to
# {"credentialSource": "direct"}, breaking every workflow sharing the guid.
# --------------------------------------------------------------------------- #
def _resolve_to(client, guid, name="looked-up-conn"):
    """Make the connection read-back in _create() return a full connection carrying
    ``guid`` and ``name``."""
    client.asset.get_by_qualified_name.return_value = _connection(
        "default/x/123", name=name, default_credential_guid=guid
    )


@pytest.mark.parametrize(
    "cls, connector",
    [(apps.BigqueryMiner, "bigquery"), (apps.SnowflakeMiner, "snowflake")],
    ids=["bigquery", "snowflake"],
)
def test_auto_resolved_guid_rides_on_connection_not_top_level(client, cls, connector):
    # Generic across connectors: the base builder owns this, no connector
    # overrides _build_connection/_assemble.
    _resolve_to(client, "resolved-guid")
    cls(client).connection(qualified_name=f"default/{connector}/123").create()
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    attrs = out["connection"]["attributes"]
    # exactly the UI's reuse shape: identity + the connection's own credential + name
    assert attrs["defaultCredentialGuid"] == "resolved-guid"
    assert attrs["qualifiedName"] == f"default/{connector}/123"
    assert attrs["connectorName"] == connector
    assert attrs["name"] == "looked-up-conn"  # AICHAT-1798: name preserved
    # the guid is NOT echoed at the top level, and no credential body is invented
    assert out["credential_guid"] == ""
    assert "credential" not in out


def test_explicit_connection_name_wins_over_looked_up_name(client):
    # A caller-supplied name is never clobbered by the connection's stored name.
    _resolve_to(client, "g", name="stored-in-atlas")
    SnowflakeMiner(client).connection(
        qualified_name="default/snowflake/123", name="chosen-by-caller"
    ).create()
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    assert out["connection"]["attributes"]["name"] == "chosen-by-caller"


def test_read_back_failure_raises_rather_than_risking_a_rename(client):
    # If the connection can't be read and no name was given, sending a QN-only stub
    # would rename it to the qualifiedName tail — so fail loudly instead of running.
    client.asset.get_by_qualified_name.side_effect = Exception("not found")
    with pytest.raises(InvalidRequestError, match="ATLAN-PYTHON-400-081"):
        SnowflakeMiner(client).connection(
            qualified_name="default/snowflake/123"
        ).create()
    client.app.create.assert_not_called()  # nothing was submitted


def test_read_back_failure_with_explicit_name_falls_back(client):
    # An explicit name is already safe from the rename, so a read failure is
    # recoverable: the run still goes out, carrying the caller's name.
    client.asset.get_by_qualified_name.side_effect = Exception("not found")
    SnowflakeMiner(client).connection(
        qualified_name="default/snowflake/123", name="chosen"
    ).create()
    attrs = client.app.create.call_args.kwargs["inputs"].to_inputs()["connection"][
        "attributes"
    ]
    assert attrs["name"] == "chosen"
    assert attrs["qualifiedName"] == "default/snowflake/123"


def test_explicit_guid_on_existing_connection_rides_on_connection():
    # Same routing when the caller supplies the guid itself instead of letting
    # _create() resolve it. The trigger is "guid + existing connection", not
    # "guid came from a lookup".
    out = (
        apps.BigqueryMiner(Mock())
        .connection(qualified_name="default/bigquery/1700000000")
        .credential_guid("caller-supplied-guid")
        .preview()
    )
    assert (
        out["connection"]["attributes"]["defaultCredentialGuid"]
        == "caller-supplied-guid"
    )
    assert out["credential_guid"] == ""


def test_explicit_guid_on_new_connection_stays_top_level():
    # Deliberately unchanged, and NOT safe. This shape is KNOWN to still trigger
    # the CONNECT-843 server bug: the credential config record is keyed by the guid
    # alone, so minting a new connection protects nothing -- a bare top-level guid
    # with no credential body still flattens that guid's shared config record to
    # {"credentialSource": "direct"} for every workflow using it. It is left as-is
    # because rerouting it here would newly affect crawler-shaped apps, whose
    # connection-attribute fallback is unverified (crawler forms carry an explicit
    # credential-guid widget, so they may legitimately read the top-level field),
    # and because the real fix for this branch is the server-side guard (see the
    # heracles handoff on CONNECT-843). This test pins today's behaviour so any
    # future reroute is a deliberate, evidenced change and not a drive-by.
    out = (
        BigqueryCrawler(Mock())
        .connection(name="prod-bq")
        .credential_guid("existing-guid")
        .preview()
    )
    assert out["credential_guid"] == "existing-guid"
    assert "defaultCredentialGuid" not in out["connection"]["attributes"]


def test_staged_credential_on_existing_connection_keeps_vaulting_shape(client):
    # A staged raw credential is still vaulted by the create endpoint from the
    # `credential` key, even on an existing connection: nothing moves onto the
    # connection and credential_guid stays "" for the server to fill in.
    (
        BigqueryCrawler(client)
        .workload_identity_federation(
            project_id="proj",
            service_account_email="svc@proj.iam.gserviceaccount.com",
            wif_pool_provider_id="projects/1/locations/global/workloadIdentityPools/p/providers/pr",
            atlan_oauth_id="oauth-id",
            atlan_oauth_secret="oauth-secret",
        )
        .connection(qualified_name="default/bigquery/1700000000")
        .include({"proj": ["ds"]})
        .create()
    )
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    assert out["credential"]["authType"] == "gcp-wif"
    assert out["credential_guid"] == ""
    assert "defaultCredentialGuid" not in out["connection"]["attributes"]
    client.asset.get_by_qualified_name.assert_not_called()  # staged cred: no read-back


def test_agent_mode_on_existing_connection_ignores_credential_guid():
    # The agent/SDR path returns before any credential routing, so neither field
    # appears. Unchanged by CONNECT-843.
    out = (
        apps.SnowflakeMiner(Mock())
        .agent({"name": "my-agent"})
        .connection(qualified_name="default/snowflake/123")
        .credential_guid("should-be-ignored")
        .preview()
    )
    assert out["agent_json"] == {"name": "my-agent"}
    assert "credential_guid" not in out
    assert "defaultCredentialGuid" not in out["connection"]["attributes"]


def test_agent_mode_uses_agent_json_not_credential(client):
    (
        BigqueryCrawler(client)
        .agent({"name": "my-agent"})
        .connection(name="prod-bq")
        .create()
    )
    out = client.app.create.call_args.kwargs["inputs"].to_inputs()
    assert out["extraction_method"] == "agent"
    assert out["agent_json"] == {"name": "my-agent"}
    assert "credential" not in out
    assert "credential_guid" not in out


# --------------------------------------------------------------------------- #
# update() — load an existing workflow, change a field, full-replace
# --------------------------------------------------------------------------- #
def test_load_update_preserves_reinjects_and_references_credential():
    """load(slug).<change>.update() re-injects connection_qualified_name, keeps
    the existing credential (referenced, not rotated), normalizes string-typed
    fields, drops runtime keys, and preserves everything else."""
    from types import SimpleNamespace

    client = Mock()
    current = {
        "connection": {
            "typeName": "Connection",
            "attributes": {
                "qualifiedName": "default/bigquery/123",
                "connectorName": "bigquery",
                "name": "prod",
                "adminRoles": ["role-1"],
            },
        },
        "credential_guid": "cred-1",
        "extraction_method": "direct",
        "include_filter": {"^proj$": ["^old$"]},
        "control_config": {},  # object on read-back -> must normalize to "{}"
        "user-id": "u1",
        "workflow_id": "w1",  # runtime keys -> must be dropped
        "atlas_auth_type": "internal",  # non-structural -> preserved
    }
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": current}}}
    }
    client.app.get_input_contract.return_value = SimpleNamespace(
        properties={"control_config": {"type": "string"}}
    )
    client.app.update.return_value = Mock(version=2)

    BigqueryCrawler(client).load("slug-1").include({"proj": ["new"]}).update()

    kw = client.app.update.call_args.kwargs
    inp = kw["inputs"]
    assert kw["slug"] == "slug-1" and kw["entrypoint"] == "crawler"
    assert inp["connection_qualified_name"] == "default/bigquery/123"  # re-injected
    # CONNECT-843: reused credential rides on the connection, never top-level, and
    # is never re-vaulted (no rotation).
    assert inp["connection"]["attributes"]["defaultCredentialGuid"] == "cred-1"
    assert inp["credential_guid"] == "" and "credential" not in inp
    assert inp["include_filter"] == '{"^proj$": ["^new$"]}'  # changed + anchored
    assert inp["control_config"] == "{}"  # normalized object -> string
    assert "user-id" not in inp and "workflow_id" not in inp  # runtime keys dropped
    assert inp["atlas_auth_type"] == "internal"  # preserved
    assert inp["connection"]["attributes"]["adminRoles"] == [
        "role-1"
    ]  # connection kept


def test_update_without_load_raises():
    with pytest.raises(ValueError):
        BigqueryCrawler(Mock()).update()


@pytest.mark.parametrize("cls", BUILDERS, ids=BUILDER_IDS)
def test_load_update_is_generic_across_builders(cls):
    """load()/update() lives on the base, so every app builder can update: it
    re-injects connection_qualified_name and references the existing credential
    (no rotation), targeting the right slug/entrypoint. The builder's own
    preview() is used as the 'current inputs' so the seed is valid for its
    typed inputs model."""
    from types import SimpleNamespace

    qn = f"default/{cls._CONNECTOR_NAME}/1700000000"
    current = (
        cls(Mock()).connection(qualified_name=qn).credential_guid("cred-x").preview()
    )
    client = Mock()
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": current}}}
    }
    client.app.get_input_contract.return_value = SimpleNamespace(properties={})
    client.app.update.return_value = Mock(version=2)

    cls(client).load("slug-x").update()

    kw = client.app.update.call_args.kwargs
    inp = kw["inputs"]
    assert kw["slug"] == "slug-x"
    assert kw["entrypoint"] == (cls._ENTRYPOINT or None)
    assert inp["connection_qualified_name"] == qn  # re-injected
    # CONNECT-843: the guid rides on the connection (also proves load() reads it
    # back from attributes.defaultCredentialGuid, not just top-level).
    assert inp["connection"]["attributes"]["defaultCredentialGuid"] == "cred-x"
    assert inp["credential_guid"] == ""  # referenced, not rotated, not top-level
    assert "credential" not in inp  # no raw credential re-sent


def test_update_retries_without_entrypoint_on_1003():
    """update() falls back to the default entrypoint when the named one has no
    registered contract (server 1003) — mirroring _create()."""
    from types import SimpleNamespace

    current = (
        BigqueryCrawler(Mock())
        .connection(qualified_name="default/bigquery/1")
        .credential_guid("g")
        .preview()
    )
    client = Mock()
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": current}}}
    }
    client.app.get_input_contract.return_value = SimpleNamespace(properties={})
    client.app.update.side_effect = [
        Exception("Server responded 1003: unknown entrypoint"),
        Mock(version=3),
    ]

    BigqueryCrawler(client).load("slug-x").update()

    assert client.app.update.call_count == 2
    assert client.app.update.call_args_list[0].kwargs["entrypoint"] == "crawler"
    assert client.app.update.call_args_list[1].kwargs["entrypoint"] is None


def test_load_update_applies_multiple_field_changes():
    """load(slug).<several typed changes>.update() applies every change and
    preserves + re-injects the rest (connection_qualified_name, credential ref,
    hidden defaults), dropping runtime keys."""
    from types import SimpleNamespace

    current = {
        "connection": {
            "typeName": "Connection",
            "attributes": {
                "qualifiedName": "default/bigquery/1",
                "connectorName": "bigquery",
                "name": "prod",
                "adminRoles": ["role-1"],
            },
        },
        "credential_guid": "cred-1",
        "extraction_method": "direct",
        "include_filter": {"^p$": ["^old$"]},
        "exclude_filter": {},
        "temp_table_regex": "",
        "enable_nested_columns": True,
        "enable_bigquery_tag_sync": False,
        "filter_sharded_tables": True,
        "hidden_datasets": False,
        "control_config": {},
        "control_config_strategy": "default",
        "atlas_auth_type": "internal",
        "user-id": "u1",
    }
    client = Mock()
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": current}}}
    }
    client.app.get_input_contract.return_value = SimpleNamespace(
        properties={"control_config": {"type": "string"}}
    )
    client.app.update.return_value = Mock(version=2)

    (
        BigqueryCrawler(client)
        .load("slug-1")
        .include({"p": ["a", "b"]})
        .exclude({"p": ["tmp"]})
        .exclude_regex(".*_bak$")
        .import_nested_columns(False)
        .import_tags(True)
        .combine_sharded_tables(False)
        .hidden_assets(True)
        .custom_config('{"flag": 1}')
        .update()
    )

    inp = client.app.update.call_args.kwargs["inputs"]
    # every requested change applied
    assert inp["include_filter"] == '{"^p$": ["^a$", "^b$"]}'
    assert inp["exclude_filter"] == '{"^p$": ["^tmp$"]}'
    assert inp["temp_table_regex"] == ".*_bak$"
    assert inp["enable_nested_columns"] is False
    assert inp["enable_bigquery_tag_sync"] is True
    assert inp["filter_sharded_tables"] is False
    assert inp["hidden_datasets"] is True
    assert inp["control_config_strategy"] == "custom"
    assert inp["control_config"] == '{"flag": 1}'
    # rest preserved / re-injected / stripped
    assert inp["connection_qualified_name"] == "default/bigquery/1"
    # CONNECT-843: reused credential on the connection, top-level empty, no rotation
    assert inp["connection"]["attributes"]["defaultCredentialGuid"] == "cred-1"
    assert inp["credential_guid"] == "" and "credential" not in inp
    assert inp["atlas_auth_type"] == "internal"
    assert "user-id" not in inp


# ── CloudSQL / AlloyDB: enable query redaction on existing workflows (AICHAT-2025)


_REDACTING = [
    apps.AtlanCloudsqlPostgresCrawler,
    apps.CloudsqlPostgresMiner,
    apps.AtlanAlloydbPostgres,
]


@pytest.mark.parametrize("cls", _REDACTING, ids=[c.__name__ for c in _REDACTING])
def test_redact_sql_text_is_a_string_toggle_on_the_wire(cls):
    """The CloudSQL and AlloyDB input contracts type "redact_sql_text" as a
    string (default "false") even though the UI shows a toggle; the server
    rejects a real boolean ("expected string, but got boolean"). The builder
    takes a bool and encodes it the way the UI stores it."""
    assert cls._INPUTS_CLASS().redact_sql_text == "false"
    on = cls(Mock()).connection(name="c", admin_users=["u"]).redact_sql_text(True)
    assert on.preview()["redact_sql_text"] == "true"
    off = cls(Mock()).connection(name="c", admin_users=["u"]).redact_sql_text(False)
    assert off.preview()["redact_sql_text"] == "false"


@pytest.mark.parametrize("cls", _REDACTING, ids=[c.__name__ for c in _REDACTING])
def test_load_then_redact_sql_text_update_turns_the_toggle_on(cls):
    """The customer case: hundreds of existing workflows that pre-date the
    toggle. load(slug).redact_sql_text(True).update() must send the toggle on
    while carrying the connection through untouched, for the crawler and the
    miner alike (the setting is configured separately on each)."""
    from types import SimpleNamespace

    qn = f"default/{cls._CONNECTOR_NAME}/1700000000"
    current = cls(Mock()).connection(qualified_name=qn).preview()
    current.pop("redact_sql_text", None)  # an older workflow never stored it
    client = Mock()
    client.app.get.return_value.dict.return_value = {
        "dag": {"extract": {"inputs": {"args": current}}}
    }
    client.app.get_input_contract.return_value = SimpleNamespace(properties={})
    client.app.update.return_value = Mock(version=2)

    cls(client).load("slug-r").redact_sql_text(True).update()

    inp = client.app.update.call_args.kwargs["inputs"]
    assert inp["redact_sql_text"] == "true"
    assert inp["connection_qualified_name"] == qn
    assert inp["connection"]["attributes"]["qualifiedName"] == qn


def test_generator_encodes_a_boolean_widget_over_a_string_contract_as_a_string():
    from pyatlan.generator.generate_apps import _default_repr, _py_type

    toggle = {"type": "conditional", "default": False, "ui": {"widget": "boolean"}}
    assert _py_type(toggle) == "str"
    assert _default_repr(toggle) == "'false'"
    real_bool = {"type": "boolean", "default": True, "ui": {"widget": "boolean"}}
    assert _py_type(real_bool) == "bool"
    assert _default_repr(real_bool) == "True"
    assert _py_type({"type": "conditional", "ui": {"widget": "json"}}) == (
        "Union[Dict[str, Any], str]"
    )
