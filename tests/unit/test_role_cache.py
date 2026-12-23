# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
"""validate_idstrs must accept any existing role, not only the cached `$` roles."""

from unittest.mock import AsyncMock, Mock

import pytest

from pyatlan.cache.aio.role_cache import AsyncRoleCache
from pyatlan.cache.role_cache import RoleCache


def test_validate_idstrs_looks_up_uncached_role_by_id():
    client = Mock()
    client.role.get.return_value = Mock(records=[Mock()])
    RoleCache(client).validate_idstrs(["custom-role"])  # e.g. a non-$ role
    client.role.get.assert_called_once_with(
        limit=1, post_filter='{"id": "custom-role"}'
    )


def test_validate_idstrs_rejects_unknown_role():
    client = Mock()
    client.role.get.return_value = Mock(records=[])
    with pytest.raises(ValueError, match="cred-guid was not found"):
        RoleCache(client).validate_idstrs(["cred-guid"])


def test_validate_idstrs_skips_lookup_for_cached_role():
    client = Mock()
    cache = RoleCache(client)
    cache.map_id_to_name["r1"] = "$admin"
    cache.validate_idstrs(["r1"])
    client.role.get.assert_not_called()


async def test_async_validate_idstrs_looks_up_by_id():
    client = Mock()
    client.role.get = AsyncMock(return_value=Mock(records=[]))
    with pytest.raises(ValueError, match="cred-guid was not found"):
        await AsyncRoleCache(client).validate_idstrs(["cred-guid"])
    client.role.get.return_value = Mock(records=[Mock()])
    await AsyncRoleCache(client).validate_idstrs(["custom-role"])
