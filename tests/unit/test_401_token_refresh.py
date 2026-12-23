# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Atlan Pte. Ltd.
import json
from unittest.mock import Mock, patch

import pytest

from pyatlan.client.atlan import AtlanClient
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


def test_refreshes_token_once_when_endpoint_always_returns_401():
    client = AtlanClient()
    client._user_id = "user@example.com"
    impersonations = []

    def impersonate_user(user_id):
        impersonations.append(user_id)
        if len(impersonations) > 1:
            raise RuntimeError("token refreshed more than once")
        return "refreshed-token"

    user_client = Mock()
    user_client.user = Mock(side_effect=impersonate_user)
    client._impersonate_client = user_client

    target_requests = []

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        target_requests.append(path)
        return _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"})

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(AuthenticationError):
            client.role.get(limit=1)

    assert len(impersonations) == 1
    assert len(target_requests) == 2


def test_later_request_can_refresh_again_after_non_401_response():
    client = AtlanClient()
    client._user_id = "user@example.com"
    impersonations = []

    def impersonate_user(user_id):
        impersonations.append(user_id)
        return f"refreshed-token-{len(impersonations)}"

    user_client = Mock()
    user_client.user = Mock(side_effect=impersonate_user)
    client._impersonate_client = user_client

    target_responses = [
        _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
        _response(403, {"errorCode": "403-000", "errorMessage": "Forbidden"}),
        _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
        _response(200, {"records": []}),
    ]

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        return target_responses.pop(0)

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(PermissionError):
            client.role.get(limit=1)
        response = client.role.get(limit=1)

    assert isinstance(response, RoleResponse)
    assert len(impersonations) == 2


def test_impersonation_401_does_not_start_a_second_refresh():
    client = AtlanClient()
    client._user_id = "user@example.com"
    impersonations = []
    target_requests = []

    def impersonate_user(user_id):
        impersonations.append(user_id)
        if len(impersonations) > 1:
            raise RuntimeError("token refresh recursed")
        return client._call_api(GET_TOKEN, request_obj={"grant_type": "token-exchange"})

    user_client = Mock()
    user_client.user = Mock(side_effect=impersonate_user)
    client._impersonate_client = user_client

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        if "openid-connect/token" in path:
            return _response(
                401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
            )
        target_requests.append(path)
        return _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"})

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(AuthenticationError):
            client.role.get(limit=1)

    assert len(impersonations) == 1
    assert len(target_requests) == 1


def test_token_exchange_401_after_escalation_does_not_start_a_second_refresh():
    client = AtlanClient()
    client._user_id = "user@example.com"
    impersonations = []

    def impersonate_user(user_id):
        impersonations.append(user_id)
        if len(impersonations) > 1:
            raise RuntimeError("token refresh recursed")
        client._call_api(GET_TOKEN, request_obj={"grant_type": "client_credentials"})
        return client._call_api(GET_TOKEN, request_obj={"grant_type": "token-exchange"})

    user_client = Mock()
    user_client.user = Mock(side_effect=impersonate_user)
    client._impersonate_client = user_client

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        if "openid-connect/token" in path:
            data = kwargs.get("data") or {}
            if data.get("grant_type") == "client_credentials":
                return _response(200, {"accessToken": "argo-token"})
            return _response(
                401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
            )
        return _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"})

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(AuthenticationError):
            client.role.get(limit=1)

    assert len(impersonations) == 1


def test_failed_impersonation_allows_later_request_to_refresh():
    client = AtlanClient()
    client._user_id = "user@example.com"
    impersonations = []

    def impersonate_user(user_id):
        impersonations.append(user_id)
        if len(impersonations) > 2:
            raise RuntimeError("token refresh recursed")
        raw = client._call_api(GET_TOKEN, request_obj={"grant_type": "token-exchange"})
        return raw["accessToken"]

    user_client = Mock()
    user_client.user = Mock(side_effect=impersonate_user)
    client._impersonate_client = user_client

    target_responses = [
        _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
        _response(401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}),
        _response(200, {"records": []}),
    ]

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        if "openid-connect/token" in path:
            if len(impersonations) == 1:
                return _response(
                    401, {"errorCode": "401-000", "errorMessage": "Unauthorized"}
                )
            return _response(200, {"accessToken": "refreshed-token"})
        return target_responses.pop(0)

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(AuthenticationError):
            client.role.get(limit=1)
        response = client.role.get(limit=1)

    assert isinstance(response, RoleResponse)
    assert len(impersonations) == 2


def test_later_request_can_refresh_again_after_two_401_responses():
    client = AtlanClient()
    client._user_id = "user@example.com"
    user_client = Mock()
    user_client.user = Mock(return_value="refreshed-token")
    client._impersonate_client = user_client
    unauthorized = {"errorCode": "401-000", "errorMessage": "Unauthorized"}
    target_responses = [
        _response(401, unauthorized),
        _response(401, unauthorized),
        _response(401, unauthorized),
        _response(200, {"records": []}),
    ]

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return _response(200, STRUCT_TYPEDEFS)
        return target_responses.pop(0)

    with patch.object(client._session, "request", side_effect=handler):
        with pytest.raises(AuthenticationError):
            client.role.get(limit=1)
        response = client.role.get(limit=1)

    assert isinstance(response, RoleResponse)
    assert user_client.user.call_count == 2


def test_401_while_waiting_for_the_new_token_does_not_start_a_second_refresh():
    client = AtlanClient()
    client._user_id = "user@example.com"
    user_client = Mock()
    user_client.user = Mock(return_value="refreshed-token")
    client._impersonate_client = user_client
    unauthorized = {"errorCode": "401-000", "errorMessage": "Unauthorized"}
    typedef_responses = [
        _response(200, {}),
        _response(401, unauthorized),
        _response(200, STRUCT_TYPEDEFS),
    ]
    target_responses = [_response(401, unauthorized), _response(200, {"records": []})]

    def handler(method, path, **kwargs):
        if "typedefs" in path:
            return typedef_responses.pop(0)
        return target_responses.pop(0)

    with patch.object(client._session, "request", side_effect=handler):
        with patch("time.sleep"):
            response = client.role.get(limit=1)

    assert isinstance(response, RoleResponse)
    assert user_client.user.call_count == 1
