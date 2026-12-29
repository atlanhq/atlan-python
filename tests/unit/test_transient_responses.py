# SPDX-License-Identifier: Apache-2.0
# Copyright 2025 Atlan Pte. Ltd.
"""Responses the tenant returns under load or for empty matches, which the
SDK used to turn into TypeError / ValidationError instead of handling."""

from unittest.mock import AsyncMock, Mock, patch

import pytest

from pyatlan.client.aio.role import AsyncRoleClient
from pyatlan.client.aio.typedef import AsyncTypeDefClient
from pyatlan.client.aio.user import AsyncUserClient
from pyatlan.client.common import ApiCaller, AsyncApiCaller
from pyatlan.client.common.typedef import (
    TYPEDEF_LOCK_ERROR_CODE,
    call_with_typedef_lock_retry,
    call_with_typedef_lock_retry_async,
)
from pyatlan.client.role import RoleClient
from pyatlan.client.typedef import TypeDefClient
from pyatlan.client.user import UserClient
from pyatlan.errors import ApiError, ErrorCode
from pyatlan.model.enums import AtlanTagColor
from pyatlan.model.typedef import AtlanTagDef

NO_ROLE_MATCH = {"totalRecord": 5288, "filterRecord": 0, "records": None}
ONE_ROLE = {
    "totalRecord": 1,
    "filterRecord": 1,
    "records": [{"id": "abc123", "name": "$admin"}],
}
TAG_CREATED = {
    "classificationDefs": [
        {"name": "x", "displayName": "x", "guid": "g", "category": "CLASSIFICATION"}
    ]
}


def _lock_error() -> ApiError:
    return ErrorCode.ERROR_PASSTHROUGH.exception_with_parameters(
        500,
        f"{TYPEDEF_LOCK_ERROR_CODE}: Failed to get the lock; "
        "another type update might be in progress",
        "",
    )


def _other_error() -> ApiError:
    return ErrorCode.ERROR_PASSTHROUGH.exception_with_parameters(
        500, "ATLAS-500-00-001: something else", ""
    )


@pytest.fixture
def api_caller():
    return Mock(spec=ApiCaller)


@pytest.fixture
def async_api_caller():
    return Mock(spec=AsyncApiCaller)


def test_role_get_accepts_null_records(api_caller):
    api_caller._call_api.return_value = NO_ROLE_MATCH
    response = RoleClient(api_caller).get(limit=1, post_filter='{"id":"nope"}')
    assert response.records is None
    assert response.filter_record == 0
    assert not response.records


async def test_async_role_get_accepts_null_records(async_api_caller):
    async_api_caller._call_api = AsyncMock(return_value=NO_ROLE_MATCH)
    response = await AsyncRoleClient(async_api_caller).get(
        limit=1, post_filter='{"id":"nope"}'
    )
    assert response.records is None


def test_role_get_still_parses_records(api_caller):
    api_caller._call_api.return_value = ONE_ROLE
    response = RoleClient(api_caller).get(limit=1)
    assert response.records and response.records[0].id == "abc123"


@pytest.mark.parametrize("body", [None, "", []])
def test_role_get_empty_body_is_api_error(api_caller, body):
    api_caller._call_api.return_value = body
    with pytest.raises(ApiError, match="ATLAN-PYTHON-500-009"):
        RoleClient(api_caller).get(limit=1)


def test_user_get_current_empty_body_is_api_error(api_caller):
    api_caller._call_api.return_value = None
    with pytest.raises(ApiError, match="empty response for the current user"):
        UserClient(api_caller).get_current()


async def test_async_user_get_current_empty_body_is_api_error(async_api_caller):
    async_api_caller._call_api = AsyncMock(return_value=None)
    with pytest.raises(ApiError, match="ATLAN-PYTHON-500-009"):
        await AsyncUserClient(async_api_caller).get_current()


def test_typedef_lock_retry_waits_then_succeeds():
    call = Mock(side_effect=[_lock_error(), _lock_error(), "done"])
    with patch("pyatlan.client.common.typedef.time.sleep") as sleep:
        assert call_with_typedef_lock_retry(call, waits=(1, 2, 3)) == "done"
    assert call.call_count == 3
    assert [c.args[0] for c in sleep.call_args_list] == [1, 2]


def test_typedef_lock_retry_gives_up_after_waits():
    call = Mock(side_effect=[_lock_error(), _lock_error(), _lock_error()])
    with patch("pyatlan.client.common.typedef.time.sleep") as sleep:
        with pytest.raises(ApiError, match=TYPEDEF_LOCK_ERROR_CODE):
            call_with_typedef_lock_retry(call, waits=(1, 2))
    assert call.call_count == 3
    assert sleep.call_count == 2


def test_typedef_lock_retry_ignores_other_errors():
    call = Mock(side_effect=_other_error())
    with patch("pyatlan.client.common.typedef.time.sleep") as sleep:
        with pytest.raises(ApiError, match="ATLAS-500-00-001"):
            call_with_typedef_lock_retry(call)
    assert call.call_count == 1
    sleep.assert_not_called()


async def test_async_typedef_lock_retry_waits_then_succeeds():
    call = AsyncMock(side_effect=[_lock_error(), "done"])
    with patch(
        "pyatlan.client.common.typedef.asyncio.sleep", new_callable=AsyncMock
    ) as sleep:
        assert await call_with_typedef_lock_retry_async(call, waits=(4,)) == "done"
    assert call.call_count == 2
    sleep.assert_awaited_once_with(4)


def test_typedef_create_retries_on_registry_lock(api_caller):
    api_caller._call_api.side_effect = [_lock_error(), TAG_CREATED]
    tag = AtlanTagDef.create(name="x", color=AtlanTagColor.GREEN)
    with (
        patch("pyatlan.client.common.typedef.time.sleep") as sleep,
        patch.object(TypeDefClient, "_refresh_caches"),
    ):
        response = TypeDefClient(api_caller).create(tag)
    assert response.atlan_tag_defs and response.atlan_tag_defs[0].name == "x"
    assert api_caller._call_api.call_count == 2
    sleep.assert_called_once()


async def test_async_typedef_update_retries_on_registry_lock(async_api_caller):
    async_api_caller._call_api = AsyncMock(side_effect=[_lock_error(), TAG_CREATED])
    tag = AtlanTagDef.create(name="x", color=AtlanTagColor.GREEN)
    with (
        patch(
            "pyatlan.client.common.typedef.asyncio.sleep", new_callable=AsyncMock
        ) as sleep,
        patch.object(AsyncTypeDefClient, "_refresh_caches", new_callable=AsyncMock),
    ):
        response = await AsyncTypeDefClient(async_api_caller).update(tag)
    assert response.atlan_tag_defs and response.atlan_tag_defs[0].name == "x"
    assert async_api_caller._call_api.call_count == 2
    sleep.assert_awaited_once()
