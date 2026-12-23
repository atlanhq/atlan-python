# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
import asyncio
import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from pyatlan.client.aio.client import AsyncAtlanClient
from pyatlan.client.constants import GET_TOKEN
from pyatlan.errors import AuthenticationError, PermissionError
from pyatlan.model.role import RoleResponse

STRUCT_TYPEDEFS = {"structDefs": [{"name": "testStruct", "category": "STRUCT"}]}


@pytest.fixture(autouse=True)
def set_env(monkeypatch):
    monkeypatch.setenv("ATLAN_BASE_URL", "https://test.atlan.com")
    monkeypatch.setenv("ATLAN_API_KEY", "test-api-key")


def _response(status_code, payload):
    response = Mock()
    response.status_code = status_code
    response.text = json.dumps(payload)
    response.content = response.text.encode()
    response.headers = {}
    response.json = Mock(return_value=payload)
    return response


async def test_refreshes_token_once_when_endpoint_always_returns_401():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        impersonations = []

        async def impersonate_user(user_id):
            impersonations.append(user_id)
            if len(impersonations) > 1:
                raise RuntimeError("token refreshed more than once")
            return "refreshed-token"

        user_client = Mock()
        user_client.user = AsyncMock(side_effect=impersonate_user)
        client._async_impersonate_client = user_client

        target_requests = []

        async def handler(**request_kwargs):
            path = request_kwargs["url"]
            if "typedefs" in path:
                return _response(200, STRUCT_TYPEDEFS)
            target_requests.append(path)
            return _response(
                401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
            )

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(AuthenticationError):
                await client.role.get(limit=1)

        assert len(impersonations) == 1
        assert len(target_requests) == 2


async def test_later_request_can_refresh_again_after_non_401_response():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        impersonations = []

        async def impersonate_user(user_id):
            impersonations.append(user_id)
            return f"refreshed-token-{len(impersonations)}"

        user_client = Mock()
        user_client.user = AsyncMock(side_effect=impersonate_user)
        client._async_impersonate_client = user_client

        target_responses = [
            _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
            _response(403, {"errorCode": "403-000", "errorMessage": "Forbidden"}),
            _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
            _response(200, {"records": []}),
        ]

        async def handler(**request_kwargs):
            path = request_kwargs["url"]
            if "typedefs" in path:
                return _response(200, STRUCT_TYPEDEFS)
            return target_responses.pop(0)

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(PermissionError):
                await client.role.get(limit=1)
            response = await client.role.get(limit=1)

        assert isinstance(response, RoleResponse)
        assert len(impersonations) == 2


async def test_impersonation_401_does_not_start_a_second_refresh():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        impersonations = []
        target_requests = []

        async def impersonate_user(user_id):
            impersonations.append(user_id)
            if len(impersonations) > 1:
                raise RuntimeError("token refresh recursed")
            return await client._call_api(
                GET_TOKEN, request_obj={"grant_type": "token-exchange"}
            )

        user_client = Mock()
        user_client.user = AsyncMock(side_effect=impersonate_user)
        client._async_impersonate_client = user_client

        async def handler(**request_kwargs):
            path = request_kwargs["url"]
            if "typedefs" in path:
                return _response(200, STRUCT_TYPEDEFS)
            if "openid-connect/token" in path:
                return _response(
                    401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
                )
            target_requests.append(path)
            return _response(
                401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
            )

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(AuthenticationError):
                await client.role.get(limit=1)

        assert len(impersonations) == 1
        assert len(target_requests) == 1


async def test_token_exchange_401_after_escalation_does_not_start_a_second_refresh():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        impersonations = []

        async def impersonate_user(user_id):
            impersonations.append(user_id)
            if len(impersonations) > 1:
                raise RuntimeError("token refresh recursed")
            await client._call_api(
                GET_TOKEN, request_obj={"grant_type": "client_credentials"}
            )
            return await client._call_api(
                GET_TOKEN, request_obj={"grant_type": "token-exchange"}
            )

        user_client = Mock()
        user_client.user = AsyncMock(side_effect=impersonate_user)
        client._async_impersonate_client = user_client

        async def handler(**request_kwargs):
            path = request_kwargs["url"]
            if "typedefs" in path:
                return _response(200, STRUCT_TYPEDEFS)
            if "openid-connect/token" in path:
                data = request_kwargs.get("data") or {}
                if data.get("grant_type") == "client_credentials":
                    return _response(200, {"accessToken": "argo-token"})
                return _response(
                    401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
                )
            return _response(
                401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
            )

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(AuthenticationError):
                await client.role.get(limit=1)

        assert len(impersonations) == 1


async def test_failed_impersonation_allows_later_request_to_refresh():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        impersonations = []

        async def impersonate_user(user_id):
            impersonations.append(user_id)
            if len(impersonations) > 2:
                raise RuntimeError("token refresh recursed")
            raw = await client._call_api(
                GET_TOKEN, request_obj={"grant_type": "token-exchange"}
            )
            return raw["accessToken"]

        user_client = Mock()
        user_client.user = AsyncMock(side_effect=impersonate_user)
        client._async_impersonate_client = user_client

        target_responses = [
            _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
            _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
            _response(200, {"records": []}),
        ]

        async def handler(**request_kwargs):
            path = request_kwargs["url"]
            if "typedefs" in path:
                return _response(200, STRUCT_TYPEDEFS)
            if "openid-connect/token" in path:
                if len(impersonations) == 1:
                    return _response(
                        401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
                    )
                return _response(200, {"accessToken": "refreshed-token"})
            return target_responses.pop(0)

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(AuthenticationError):
                await client.role.get(limit=1)
            response = await client.role.get(limit=1)

        assert isinstance(response, RoleResponse)
        assert len(impersonations) == 2


async def test_later_request_can_refresh_again_after_two_401_responses():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        user_client = Mock()
        user_client.user = AsyncMock(return_value="refreshed-token")
        client._async_impersonate_client = user_client
        unauthorized = {"errorCode": "401-000", "errorMessage": "Unauthorized"}
        target_responses = [
            _response(401, unauthorized),
            _response(401, unauthorized),
            _response(401, unauthorized),
            _response(200, {"records": []}),
        ]

        async def handler(**request_kwargs):
            if "typedefs" in request_kwargs["url"]:
                return _response(200, STRUCT_TYPEDEFS)
            return target_responses.pop(0)

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(AuthenticationError):
                await client.role.get(limit=1)
            response = await client.role.get(limit=1)

        assert isinstance(response, RoleResponse)
        assert user_client.user.call_count == 2


async def test_later_request_can_refresh_again_after_a_cancelled_refresh():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        user_client = Mock()
        user_client.user = AsyncMock(
            side_effect=[asyncio.CancelledError(), "refreshed-token"]
        )
        client._async_impersonate_client = user_client
        unauthorized = {"errorCode": "401-000", "errorMessage": "Unauthorized"}
        target_responses = [
            _response(401, unauthorized),
            _response(401, unauthorized),
            _response(200, {"records": []}),
        ]

        async def handler(**request_kwargs):
            if "typedefs" in request_kwargs["url"]:
                return _response(200, STRUCT_TYPEDEFS)
            return target_responses.pop(0)

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with pytest.raises(asyncio.CancelledError):
                await client.role.get(limit=1)
            response = await client.role.get(limit=1)

        assert isinstance(response, RoleResponse)
        assert user_client.user.call_count == 2


async def test_401_while_waiting_for_the_new_token_does_not_start_a_second_refresh():
    async with AsyncAtlanClient() as client:
        client._user_id = "user@example.com"
        user_client = Mock()
        user_client.user = AsyncMock(return_value="refreshed-token")
        client._async_impersonate_client = user_client
        unauthorized = {"errorCode": "401-000", "errorMessage": "Unauthorized"}
        typedef_responses = [
            _response(200, {}),
            _response(401, unauthorized),
            _response(200, STRUCT_TYPEDEFS),
        ]
        target_responses = [
            _response(401, unauthorized),
            _response(200, {"records": []}),
        ]

        async def handler(**request_kwargs):
            if "typedefs" in request_kwargs["url"]:
                return typedef_responses.pop(0)
            return target_responses.pop(0)

        with patch.object(
            client._async_session, "request", new=AsyncMock(side_effect=handler)
        ):
            with patch("asyncio.sleep", new=AsyncMock()):
                response = await client.role.get(limit=1)

        assert isinstance(response, RoleResponse)
        assert user_client.user.call_count == 1
