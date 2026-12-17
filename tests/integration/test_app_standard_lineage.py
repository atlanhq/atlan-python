# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""Standard Lineage re-scoping against a live tenant.

The builder's job is to change which SOURCE connections an existing workflow
spans. The scope is a list of connection qualified names; the UI mints
``default/{connector}/{epoch}`` for a connection, but one published through the
API carries whatever id the publisher chose (a UUID, say), and the platform
accepts both. The builder refused the second kind client-side (AICHAT-2352),
so these cases put a UUID-named connection in scope at create, add one on
re-scope, and read the scope back from the persisted workflow.

The scope is validated for shape at create/update and resolved only when a
run starts, which this module never submits — so the names need not exist.
"""

import time
import uuid
from typing import Generator

import pytest

from pyatlan.client.atlan import AtlanClient
from pyatlan.model.app import AppResponse
from pyatlan.model.apps import AtlanStandardLineage
from tests.integration.client import TestId

MODULE_NAME = TestId.make_unique("StdLineage")

EPOCH_QN = f"default/bigquery/{int(time.time())}"
UUID_QN = f"default/bigquery/{uuid.uuid4()}"
UUID_QN_ADDED = f"default/bigquery/{uuid.uuid4()}"


def _admin_role(client: AtlanClient) -> str:
    role = client.role_cache.get_id_for_name("$admin")
    assert role, "tenant has no $admin role"
    return role


@pytest.fixture(scope="module")
def created(client: AtlanClient) -> Generator[AppResponse, None, None]:
    """A Standard Lineage workflow whose initial scope mixes an epoch-named and a
    UUID-named connection. Created without a run; archived after."""
    response = (
        AtlanStandardLineage(client)
        .connection(name=MODULE_NAME, admin_roles=[_admin_role(client)])
        .connections([EPOCH_QN, UUID_QN])
        .create(name=MODULE_NAME)
    )
    yield response
    if response and response.slug:
        try:
            client.app.delete(response.slug)
        except Exception:
            pass


def test_create_with_a_uuid_named_connection_in_scope(
    client: AtlanClient, created: AppResponse
):
    assert created.slug
    assert AtlanStandardLineage(client).get_connections(created.slug) == [
        EPOCH_QN,
        UUID_QN,
    ]


def test_add_a_uuid_named_connection(client: AtlanClient, created: AppResponse):
    builder = AtlanStandardLineage(client)
    before = client.app.get(created.slug).version

    response = builder.add_connections(created.slug, [UUID_QN_ADDED])

    assert response is not None
    assert response.slug == created.slug
    assert response.version != before
    assert builder.get_connections(created.slug) == [
        EPOCH_QN,
        UUID_QN,
        UUID_QN_ADDED,
    ]


def test_add_is_idempotent(client: AtlanClient, created: AppResponse):
    builder = AtlanStandardLineage(client)
    before = client.app.get(created.slug).version
    assert builder.add_connections(created.slug, [UUID_QN]) is None
    assert client.app.get(created.slug).version == before


def test_remove_a_uuid_named_connection(client: AtlanClient, created: AppResponse):
    builder = AtlanStandardLineage(client)
    response = builder.remove_connections(created.slug, [UUID_QN])
    assert response is not None
    remaining = builder.get_connections(created.slug)
    assert UUID_QN not in remaining
    assert EPOCH_QN in remaining
    assert UUID_QN_ADDED in remaining
