# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Bases for the app abstraction.

Two layers, both derived from an app's UI configmaps so nothing is hand-tuned:

* ``AppInput`` — a typed ``inputs`` payload (the metadata model). Field names are
  the snake_case wire keys, so serialization needs no aliasing. Pass an instance
  straight to ``client.app.create(..., inputs=...)``.
* ``AppBuilder`` — a fluent, UI-mirroring builder. It walks the same 3 steps as
  the "new app" wizard (Credential → Connection → Metadata): you give it typed
  credential fields + a connection name + metadata toggles, and ``create()``
  vaults the credential, mints the connection qualified name, assembles the full
  payload (including the hidden defaults the UI submits), and runs the app — so a
  caller never hand-builds a connection object or guesses an input key.
"""

from __future__ import annotations

import json
import time
from typing import Any, ClassVar, Dict, List, Mapping, Optional, Type, Union

from pydantic.v1 import BaseModel, Extra

from pyatlan.errors import ErrorCode
from pyatlan.model.credential import Credential

# Handshake/runtime ids the server injects into a workflow's inputs; they must
# not be echoed back on update (stripped server-side on create).
_RUNTIME_KEYS = frozenset({"user-id", "user_id", "workflow_id", "correlation_id"})

# The connection attributes an app run puts on its connection object — the stored
# config the UI forwards on a miner run (identity, credential/policy strategy,
# admins, query settings). Deliberately NOT the computed analytics/popularity
# fields (popularityScore, viewScore, sourceRead*, assetMc*, …) that a full
# entity read carries: echoing those from an extract step is noise at best and
# can clobber real popularity at worst. Fetched by name so only these come back.
_CONNECTION_WIRE_ATTRS = (
    "name",
    "connectorName",
    "defaultCredentialGuid",
    "category",
    "adminUsers",
    "adminGroups",
    "adminRoles",
    "allowQuery",
    "allowQueryPreview",
    "queryTimeout",
    "rowLimit",
    "credentialStrategy",
    "previewCredentialStrategy",
    "policyStrategy",
    "policyStrategyForSamplePreview",
    "objectStorageUploadThreshold",
    "hasPopularityInsights",
    "connectionDbtEnvironments",
    "connectionIsDQEnabled",
    "isPartial",
    "isSampleDataPreviewEnabled",
    "vectorEmbeddingsEnabled",
    "sourceLogo",
)


class AppInput(BaseModel):
    """A typed, configmap-derived ``inputs`` payload for an app workflow."""

    class Config:
        extra = Extra.allow  # tolerate fields newer than the generated snapshot
        allow_population_by_field_name = True
        validate_assignment = True

    def to_inputs(self) -> Dict[str, Any]:
        """Return the ``inputs`` dict for ``client.app.create()``.

        Includes the user-facing defaults (matching the UI), drops unset optionals.
        """
        return self.dict(exclude_none=True)


def _anchor_filter(assets: Union[str, Mapping[str, List[str]]]) -> str:
    """Turn a friendly ``{db: [schema, ...]}`` map into the UI's anchored-regex
    filter JSON (``{"^db$": ["^schema$"]}``). A string is passed through as-is."""
    if isinstance(assets, str):
        return assets

    def anchor(token: str) -> str:
        return token if token.startswith("^") and token.endswith("$") else f"^{token}$"

    return json.dumps(
        {anchor(db): [anchor(s) for s in schemas] for db, schemas in assets.items()}
    )


def _selective_filter(assets: Union[str, Mapping[str, Any]]) -> str:
    """Turn a friendly ``{parent: [child, ...]}`` map (or an already-nested
    ``{parent: {child: {}}}`` map) into the nested-object filter JSON some apps
    expect (e.g. Glue: ``{"AwsDataCatalog": {"db1": {}, "db2": {}}}``). Unlike
    :func:`_anchor_filter`, names are NOT regex-anchored. A string passes through."""
    if isinstance(assets, str):
        return assets
    out: Dict[str, Any] = {}
    for parent, children in (assets or {}).items():
        out[parent] = (
            children
            if isinstance(children, dict)
            else {child: {} for child in (children or [])}
        )
    return json.dumps(out)


class AppBuilder:
    """Base fluent builder mirroring the UI's 3-step "new app" wizard.

    Subclasses set the app/connector class vars and add typed step methods; the
    shared mechanics (connection minting, credential vaulting, payload assembly,
    submit) live here so every per-app builder stays thin.
    """

    # — set by each per-app subclass —
    _APP_ID: ClassVar[str] = ""
    _ENTRYPOINT: ClassVar[Optional[str]] = None
    _CONNECTOR_NAME: ClassVar[str] = ""
    _CONNECTOR_CONFIG: ClassVar[str] = ""
    _INPUTS_CLASS: ClassVar[Type[AppInput]] = AppInput
    #: Default extraction method for direct (non-agent) extraction. Usually
    #: "direct"; some apps require another value (e.g. bigquery-miner uses
    #: "query_history"), taken from the configmap's extraction-method default.
    _EXTRACTION_METHOD: ClassVar[str] = "direct"
    #: Hidden (``ui.hidden``) inputs the UI still submits with their defaults.
    _HIDDEN_DEFAULTS: ClassVar[Dict[str, Any]] = {}

    def __init__(self, client: Any):
        self._client = client
        self._extraction_method: str = self._EXTRACTION_METHOD
        # field name (wire key) -> raw Credential to vault into that field. A
        # connector may expose several (e.g. dbt: api_credential_guid +
        # object_store_credential_guid); the standard field is "credential_guid".
        self._raw_creds: Dict[str, Credential] = {}
        self._credential_guid: Optional[str] = None
        self._agent_json: Optional[Any] = {}
        self._connection_name: Optional[str] = None
        self._connection_qualified_name: Optional[str] = None
        self._admin_users: List[str] = []
        self._admin_groups: List[str] = []
        self._admin_roles: List[str] = []
        self._metadata: Dict[str, Any] = {}
        self._update_slug: Optional[str] = None
        # A connection object to send verbatim (typeName + attributes): the full
        # persisted connection captured by load() (update path), or the connection's
        # stored config read back by _create() when a fresh run references an
        # existing connection by QN — so its name reaches the payload and the run
        # cannot rename it (AICHAT-1798). Cleared by an explicit connection() call.
        self._loaded_connection: Optional[Any] = None

    # ── Step 1 · Credential ────────────────────────────────────────────────
    def _stage_credential(self, field: str, credential: Credential):
        """Stage a raw credential to be vaulted into ``field`` (used by generated
        per-auth-type methods)."""
        self._extraction_method = self._EXTRACTION_METHOD
        self._raw_creds[field] = credential
        return self

    def credential_guid(self, guid: str):
        """Reuse an already-vaulted credential instead of creating a new one."""
        self._credential_guid = guid
        return self

    def agent(self, agent_json: Union[Dict[str, Any], str]):
        """Use Self-Deployed Runtime (agent) extraction; secrets stay in the
        customer's vault and only ``agent_json`` travels in the payload."""
        self._extraction_method = "agent"
        self._agent_json = agent_json
        return self

    # ── Step 2 · Connection ────────────────────────────────────────────────
    def connection(
        self,
        name: Optional[str] = None,
        *,
        admin_users: Optional[List[str]] = None,
        admin_groups: Optional[List[str]] = None,
        admin_roles: Optional[List[str]] = None,
        qualified_name: Optional[str] = None,
    ):
        """Configure the connection.

        To **create** a new connection (e.g. crawlers), pass ``name`` (the UI mints
        ``default/{connector}/{epoch}``). To **reference an existing** connection
        (e.g. miners), pass only ``qualified_name`` — on ``create()``/``run()`` the
        builder looks up that connection and reuses its own credential (its
        ``defaultCredentialGuid``), so no credential step is needed.
        """
        self._connection_name = name
        self._admin_users = list(admin_users or [])
        self._admin_groups = list(admin_groups or [])
        self._admin_roles = list(admin_roles or [])
        self._connection_qualified_name = qualified_name
        # An explicit connection() replaces any connection captured by load().
        self._loaded_connection = None
        return self

    # ── assembly (no network) ──────────────────────────────────────────────
    def _build_connection(
        self,
        qualified_name: str,
        *,
        default_credential_guid: Optional[str] = None,
    ) -> Dict[str, Any]:
        # Derive the connector from the QN (``default/{connector}/{epoch}``) so a
        # referenced existing connection (e.g. for miners) reports the right
        # connectorName, not the builder's app-id-derived fallback.
        parts = qualified_name.split("/")
        connector = (
            parts[1]
            if len(parts) >= 3 and parts[0] == "default"
            else self._CONNECTOR_NAME
        )
        attrs: Dict[str, Any] = {
            "qualifiedName": qualified_name,
            "connectorName": connector,
        }
        if default_credential_guid:
            attrs["defaultCredentialGuid"] = default_credential_guid
        if self._connection_name:
            attrs["name"] = self._connection_name
        if self._admin_users:
            attrs["adminUsers"] = self._admin_users
        if self._admin_groups:
            attrs["adminGroups"] = self._admin_groups
        if self._admin_roles:
            attrs["adminRoles"] = self._admin_roles
        return {"typeName": "Connection", "attributes": attrs}

    def _raw_credential(
        self, cred: Credential, *, epoch: int, redact: bool = False
    ) -> Dict[str, Any]:
        """Serialize a staged credential to the camelCase raw-credential body the
        create endpoint vaults server-side (``authType`` + ``extra.*`` …). The
        secret never persists in the workflow — it is stripped after vaulting."""
        out: Dict[str, Any] = {
            "authType": cred.auth_type,
            "name": cred.name or f"default-{self._CONNECTOR_NAME}-{epoch}-0",
            "connectorConfigName": cred.connector_config_name,
        }
        # connectorType is deliberately never sent. Heracles stores the requested
        # value verbatim and only fills in the connector's configmap default
        # (jdbc / dual / rest / event …) when it is absent. A connector name such
        # as "bigquery" is not a connector type: the credential then never gets
        # its JDBC url from /credentials/{id}/use, which breaks query and preview
        # for every connection the builder creates. The generator omits it for
        # the same reason (see generate_apps.py).
        if cred.host:
            out["host"] = cred.host
        if cred.port:
            out["port"] = cred.port
        if cred.username:
            out["username"] = cred.username
        if cred.password is not None:
            out["password"] = "***" if redact else cred.password
        if cred.extras:
            out["extra"] = cred.extras
        return out

    def _assemble(
        self,
        *,
        qualified_name: str,
        epoch: int,
        redact: bool = False,
        resolved_guids: Optional[Dict[str, str]] = None,
    ) -> AppInput:
        resolved_guids = resolved_guids or {}
        # Reusing an already-vaulted credential on an EXISTING connection (e.g. a
        # miner picking up that connection's own credential): the guid rides on the
        # connection entity, the way the UI sends it, and the top-level
        # credential_guid stays "". A bare top-level guid with no credential body
        # makes the create endpoint rewrite that credential's shared config record
        # from the (absent) body, flattening it to {"credentialSource": "direct"}
        # for every workflow sharing the guid (CONNECT-843).
        reuse_on_existing_connection = bool(
            self._extraction_method != "agent"
            and self._credential_guid
            and self._connection_qualified_name
            and "credential_guid" not in self._raw_creds
        )
        kwargs: Dict[str, Any] = dict(self._HIDDEN_DEFAULTS)
        kwargs.update(self._metadata)
        # On the update path (after load()), re-send the full persisted connection
        # so the full-replace drops no attributes (e.g. category/rowLimit); still
        # make sure the reused credential guid rides on it (#1007) when the
        # read-back carried the guid top-level instead of on the connection.
        # Otherwise build one from the supplied name/admins (create path).
        if self._loaded_connection is not None:
            conn = dict(self._loaded_connection)
            if reuse_on_existing_connection:
                attrs = dict(conn.get("attributes") or {})
                attrs.setdefault("defaultCredentialGuid", self._credential_guid)
                conn["attributes"] = attrs
            kwargs["connection"] = conn
        else:
            kwargs["connection"] = self._build_connection(
                qualified_name,
                default_credential_guid=(
                    self._credential_guid if reuse_on_existing_connection else None
                ),
            )
        kwargs["extraction_method"] = self._extraction_method
        if self._extraction_method == "agent":
            kwargs["agent_json"] = self._agent_json
            return self._INPUTS_CLASS(**kwargs)

        # Each staged credential lands in its target field:
        #  * the standard ``credential_guid`` field is a string, so its raw body
        #    goes in the shape-recognized ``credential`` key — the create endpoint
        #    vaults that and routes the issued guid back to credential_guid;
        #  * a named field (e.g. dbt's api_credential_guid) is NOT vaulted from the
        #    payload, so _create() vaults it first (``resolved_guids``) and the guid
        #    string goes straight in the field. In preview (offline) the redacted
        #    raw body is shown instead, for inspection.
        for field, cred in self._raw_creds.items():
            if field == "credential_guid":
                kwargs["credential"] = self._raw_credential(
                    cred, epoch=epoch, redact=redact
                )
            elif field in resolved_guids:
                kwargs[field] = resolved_guids[field]
            else:
                kwargs[field] = self._raw_credential(cred, epoch=epoch, redact=True)
        # credential_guid is a (non-null) string in the contract: reuse an existing
        # guid if given, else "" (omitting it reads as null and is rejected). When
        # the guid rides on the connection instead, this stays "" (see above).
        kwargs["credential_guid"] = (
            ""
            if reuse_on_existing_connection or self._credential_guid is None
            else self._credential_guid
        )
        return self._INPUTS_CLASS(**kwargs)

    def preview(self) -> Dict[str, Any]:
        """Assemble and return the ``inputs`` payload without any network call —
        handy for inspection and tests. The secret is redacted; a placeholder QN
        is used."""
        qn = self._connection_qualified_name or f"default/{self._CONNECTOR_NAME}/0"
        return self._assemble(qualified_name=qn, epoch=0, redact=True).to_inputs()

    # ── create (network) ───────────────────────────────────────────────────
    def create(self, *, name: Optional[str] = None, schedule: Optional[Any] = None):
        """Create the workflow **without** running it (``run=False``).

        Mints the connection and assembles the payload (embedding a raw credential
        for the server to vault, or referencing an existing guid). Use :meth:`run`
        to create and submit a run in one call.
        """
        return self._create(name=name, run=False, schedule=schedule)

    def run(self, *, name: Optional[str] = None, schedule: Optional[Any] = None):
        """Create the workflow **and** submit a run immediately (``run=True``)."""
        return self._create(name=name, run=True, schedule=schedule)

    # ── update (load an existing workflow, change fields, full-replace) ─────
    def load(self, slug: str) -> "AppBuilder":
        """Seed this builder from an existing workflow's current inputs, so
        :meth:`update` can change a few fields and preserve the rest.

        Mirrors the create builders — same fluent methods, one extra step::

            Builder(client).load(slug).include({...}).update()

        The connection and the existing credential are read from the workflow and
        reused: the credential is referenced by guid and **never re-vaulted or
        rotated**. Everything you don't change is carried through untouched.
        """
        args = (
            self._client.app.get(slug)
            .dict()
            .get("dag", {})
            .get("extract", {})
            .get("inputs", {})
            .get("args", {})
        )
        self._update_slug = slug
        conn = args.get("connection")
        conn = json.loads(conn) if isinstance(conn, str) else conn
        attrs = (conn or {}).get("attributes", {}) if isinstance(conn, dict) else {}
        self._connection_qualified_name = attrs.get("qualifiedName")
        self._connection_name = attrs.get("name")
        self._admin_users = list(attrs.get("adminUsers") or [])
        self._admin_groups = list(attrs.get("adminGroups") or [])
        self._admin_roles = list(attrs.get("adminRoles") or [])
        # Keep the whole connection so update() re-sends it verbatim (a rebuilt one
        # would drop attributes the read-back carried, e.g. category/rowLimit).
        self._loaded_connection = conn if isinstance(conn, dict) else None
        # The reused credential guid may ride on the connection entity
        # (attributes.defaultCredentialGuid, the UI/CONNECT-843 shape) or, on
        # older workflows, sit top-level. Read whichever is present so update()
        # never drops the credential reference.
        self._credential_guid = (
            args.get("credential_guid") or attrs.get("defaultCredentialGuid") or ""
        )
        self._extraction_method = (
            args.get("extraction_method") or self._EXTRACTION_METHOD
        )
        # Carry every non-structural current field so nothing is dropped on the
        # full replace; the structural bits are rebuilt from the state above.
        structural = {
            "connection",
            "connection_qualified_name",
            "credential",
            "credential_guid",
            "agent_json",
            "extraction_method",
        } | _RUNTIME_KEYS
        self._metadata = {k: v for k, v in args.items() if k not in structural}
        return self

    def update(self):
        """Publish a new version of the loaded workflow (full-replace) with the
        builder's current fields. Call :meth:`load` first.

        Re-injects ``connection_qualified_name`` (the read-back omits it, but the
        run needs it) and re-encodes string-typed contract fields returned as
        objects — so a caller only sets what they want to change.
        """
        if not self._update_slug:
            raise ValueError("call load(slug) before update()")
        self._validate_admins()
        # Builder setters key off the configmap's field ids, which for most apps
        # are hyphenated (e.g. "miner-start-time-epoch"), while load() populated
        # _metadata with the workflow's stored arg keys — the underscore field
        # names that to_inputs() also emits. When both variants of one field are
        # present the model can't disambiguate and the loaded value can win,
        # silently dropping the caller's change. Collapse every key to its
        # underscore field-name form so a builder-set value (applied after load)
        # always overrides the loaded one. Setter keys are inserted after load's,
        # so iteration order makes the setter value win on collision.
        self._metadata = {
            key.replace("-", "_"): value for key, value in self._metadata.items()
        }
        # Normalize BEFORE assembly — the typed inputs model rejects a string
        # field (e.g. control_config) that the read-back returned as an object.
        self._metadata = self._normalize_string_inputs(dict(self._metadata))
        epoch = int(time.time())
        qn = (
            self._connection_qualified_name or f"default/{self._CONNECTOR_NAME}/{epoch}"
        )
        payload = self._assemble(qualified_name=qn, epoch=epoch).to_inputs()
        payload["connection_qualified_name"] = qn

        def _update_with(entrypoint: Optional[str]):
            return self._client.app.update(
                slug=self._update_slug, inputs=payload, entrypoint=entrypoint or None
            )

        # Same 1003 fallback as _create(): retry at the default slot if the named
        # entrypoint has no registered contract.
        ep = self._ENTRYPOINT or None
        try:
            return _update_with(ep)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if ep is not None and ("1003" in msg or "unknown entrypoint" in msg):
                return _update_with(None)
            raise

    def _normalize_string_inputs(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """JSON-encode string-typed contract fields the read-back returned as
        objects (e.g. ``control_config``), so the full-replace matches the contract."""
        try:
            contract = self._client.app.get_input_contract(
                self._APP_ID, self._ENTRYPOINT or None
            )
        except Exception:  # noqa: BLE001 - best-effort; skip if the contract can't load
            return payload
        for key, spec in (contract.properties or {}).items():
            if (
                isinstance(spec, dict)
                and spec.get("type") == "string"
                and isinstance(payload.get(key), (dict, list))
            ):
                payload[key] = json.dumps(payload[key])
        return payload

    def _vault_credential(self, cred: Credential) -> str:
        """Vault a raw credential into Atlan's secret store and return its guid.

        Used for named credential fields (e.g. dbt's ``api_credential_guid``) that
        the create endpoint does not vault from the payload — only the standard
        ``credential`` shape-key is vaulted there. Created without a connection test
        (these connectors have no credential-test helper); the workflow's own
        preflight validates the credential when it runs.
        """
        from pyatlan.client.common.credential import CredentialCreate
        from pyatlan.model.credential import CredentialResponse

        endpoint, query_params = CredentialCreate.prepare_request(test=False)
        # Never send connectorType: let heracles store the connector's configmap
        # default (see _raw_credential).
        raw = self._client._call_api(
            api=endpoint,
            query_params=query_params,
            request_obj=cred.copy(update={"connector_type": None}),
        )
        return CredentialResponse(**raw).id or ""

    def _load_existing_connection(self, qualified_name: str) -> Dict[str, Any]:
        """Read an existing connection's stored config and return it as the
        ``{typeName, attributes}`` wire object, so a caller referencing a connection
        by QN (e.g. miners) sends the connection the way the UI does — not a stub
        built from the QN alone.

        This is what keeps the connection's name intact: popularity/publish derives
        the connection name from this payload, so a stub missing ``name`` makes the
        exporter fall back to the qualifiedName's numeric tail and rename the
        connection to that number (AICHAT-1798). Only the config attributes the UI
        forwards are fetched (``_CONNECTION_WIRE_ATTRS``) — never the computed
        analytics/popularity fields, which must not be echoed from an extract step.

        Raises whatever the read raised (e.g. ``NotFoundError``) rather than
        returning a stub: a run that cannot read the connection must not rename it.
        The caller decides whether an explicit name makes a failure recoverable.

        The connection's own ``defaultCredentialGuid`` rides on the read-back, so
        the credential is reused with no extra lookup. Explicit ``connection(name=,
        admin_*=)`` / ``credential_guid()`` still win — they are layered back on."""
        from pyatlan.model.assets import Connection

        connection = self._client.asset.get_by_qualified_name(
            qualified_name=qualified_name,
            asset_type=Connection,
            min_ext_info=True,
            ignore_relationships=True,
            attributes=list(_CONNECTION_WIRE_ATTRS),
        )
        # Serialize via .json() (not .dict()): pydantic's encoders turn set-typed
        # attributes into lists and enums/datetimes into their wire form, so the
        # connection is JSON-safe the same way the stored DAG (load path) is.
        # .dict() would leave raw sets that fail to serialize.
        attrs = (
            json.loads(
                connection.json(by_alias=True, exclude_none=True, exclude_unset=True)
            ).get("attributes")
            or {}
        )
        # Keep only the config attributes the UI forwards — defensive in case the
        # read returns more than was asked for — so no computed analytics/popularity
        # field can ride along on a full-replace.
        attrs = {k: v for k, v in attrs.items() if k in _CONNECTION_WIRE_ATTRS}
        # Identity the run was given always wins over the read-back.
        attrs["qualifiedName"] = qualified_name
        parts = qualified_name.split("/")
        if len(parts) >= 3 and parts[0] == "default":
            attrs.setdefault("connectorName", parts[1])
        # Explicit builder values override the stored connection.
        if self._connection_name is not None:
            attrs["name"] = self._connection_name
        if self._admin_users:
            attrs["adminUsers"] = self._admin_users
        if self._admin_groups:
            attrs["adminGroups"] = self._admin_groups
        if self._admin_roles:
            attrs["adminRoles"] = self._admin_roles
        if self._credential_guid:
            attrs["defaultCredentialGuid"] = self._credential_guid
        return {"typeName": "Connection", "attributes": attrs}

    def _validate_admins(self):
        """Same admin checks as Connection.creator(), run before anything is
        vaulted or saved: the server accepts unknown admins, and the bad value only
        fails later, in every scheduled run's publish step (connection create 404)."""
        self._client.user_cache.validate_names(names=self._admin_users)
        self._client.role_cache.validate_idstrs(idstrs=self._admin_roles)
        self._client.group_cache.validate_aliases(aliases=self._admin_groups)

    def _create(self, *, name: Optional[str], run: bool, schedule: Optional[Any]):
        self._validate_admins()
        epoch = int(time.time())
        qn = (
            self._connection_qualified_name or f"default/{self._CONNECTOR_NAME}/{epoch}"
        )
        # Referencing an existing connection by QN (e.g. miners): send the whole
        # connection the UI/rerun way — a full read-back — so a full-replace
        # downstream drops no attributes and cannot rename it (AICHAT-1798). The
        # read-back carries the connection's own defaultCredentialGuid, so the
        # credential is reused too. Falls back to a QN-only stub if the read fails.
        # Skipped when a raw credential is being vaulted onto the connection (that
        # path builds its own) or when load()/an explicit connection already set one.
        if (
            self._extraction_method != "agent"
            and not self._raw_creds
            and self._loaded_connection is None
            and self._connection_qualified_name
        ):
            try:
                self._loaded_connection = self._load_existing_connection(qn)
            except Exception as exc:  # noqa: BLE001
                # Reading the connection is how its name reaches the run. If it
                # can't be read and no name was given, a QN-only stub would let
                # popularity/publish rename the connection to the qualifiedName's
                # numeric tail (AICHAT-1798) — fail loudly instead of silently
                # renaming. An explicit connection(name=...) is already safe, so
                # fall back to the stub there.
                if self._connection_name is None:
                    raise ErrorCode.CONNECTION_READ_FOR_APP_FAILED.exception_with_parameters(
                        qn
                    ) from exc
        # Named credential fields (e.g. dbt's api_credential_guid) aren't vaulted
        # from the payload — vault them now and place the issued guid in the field.
        resolved_guids: Dict[str, str] = {}
        for field, cred in self._raw_creds.items():
            if field == "credential_guid":
                continue
            if not cred.name:
                cred.name = f"default-{self._CONNECTOR_NAME}-{epoch}-0"
            resolved_guids[field] = self._vault_credential(cred)
        inputs = self._assemble(
            qualified_name=qn, epoch=epoch, resolved_guids=resolved_guids
        )

        def _create_with(entrypoint: Optional[str]):
            return self._client.app.create(
                app_id=self._APP_ID,
                # An empty entrypoint means "use the app's default" — send None so it
                # is omitted; an empty string is rejected as an unknown entrypoint.
                entrypoint=entrypoint or None,
                name=name or self._connection_name or self._APP_ID,
                inputs=inputs,
                run=run,
                schedule=schedule,
            )

        # Some apps declare a named entrypoint (e.g. "crawler") but register their
        # input contract only at the app's default slot — passing the declared name
        # then fails with 1003 ("unknown entrypoint or app does not expose an input
        # contract"). Retry once without the entrypoint so the server resolves the
        # default contract. Apps whose entrypoint is correct succeed on the first try.
        ep = self._ENTRYPOINT or None
        try:
            return _create_with(ep)
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            if ep is not None and ("1003" in msg or "unknown entrypoint" in msg):
                return _create_with(None)
            raise
