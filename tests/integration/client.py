# SPDX-License-Identifier: Apache-2.0
# Copyright 2022 Atlan Pte. Ltd.
import logging
from typing import Generator, Type

import pytest
from httpx_retries import Retry

from pyatlan.client.atlan import AtlanClient
from pyatlan.model.enums import AtlanDeleteType
from pyatlan.model.response import A

LOGGER = logging.getLogger(__name__)

# Every integration module runs as its own CI job, all against one tenant at
# the same time. Transient failures therefore last longer than the SDK's
# default retry window (5 attempts, ~15 s on average because of full jitter):
# 403 while a new connection's policies propagate, 500 while the type registry
# is locked by another job, 502 from the gateway. Seven attempts with capped,
# low-jitter backoff give a predictable window of roughly 90 s.
INTEGRATION_RETRY = Retry(
    total=7,
    backoff_factor=1,
    max_backoff_wait=30,
    backoff_jitter=0.2,
    status_forcelist=[302, 403, 429, 500, 502, 503, 504],
    allowed_methods=["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE"],
    respect_retry_after_header=True,
)


class TestId:
    # Mirrors :class:`pyatlan.test_utils.TestId` — kept in sync so a
    # value passed to ``AtlanConnectorType.CREATE_CUSTOM`` matches the
    # platform's ``^[a-z0-9-]+$`` connectorType slug rule (BLDX-1294 /
    # ATLAN-PYTHON-400-079). Lowercase alphanumeric session_id + hyphen
    # separators + lowercased+hyphenated input.
    from nanoid import generate as generate_nanoid  # type: ignore

    session_id = generate_nanoid(
        alphabet="1234567890abcdefghijklmnopqrstuvwxyz",
        size=5,
    )

    @classmethod
    def make_unique(cls, input: str):
        """See :meth:`pyatlan.test_utils.TestId.make_unique`."""
        slug = input.lower().replace("_", "-")
        return f"psdk-{slug}-{cls.session_id}"


@pytest.fixture(scope="module")
def client() -> Generator[AtlanClient, None, None]:
    client = AtlanClient(retry=INTEGRATION_RETRY)

    yield client


@pytest.fixture(scope="module")
def token_client() -> Generator[AtlanClient, None, None]:
    # A private Retry: mutating the shared DEFAULT_RETRY would switch off
    # retries for every other client in the process.
    client = AtlanClient(retry=Retry(total=0))
    yield client


def delete_asset(
    client: AtlanClient,
    asset_type: Type[A],
    guid: str,
    delete_type: AtlanDeleteType = AtlanDeleteType.PURGE,
) -> None:
    # These assertions check the cleanup actually worked
    r = client.asset.purge_by_guid(guid, delete_type)
    s = r is not None
    s = s and len(r.assets_deleted(asset_type)) == 1
    s = s and r.assets_deleted(asset_type)[0].guid == guid
    if not s:
        LOGGER.error(f"Failed to remove {asset_type} with GUID {guid}.")
