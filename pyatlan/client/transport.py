"""
Custom HTTP transport with retry support for Atlan Python SDK.

This module provides transport classes that properly integrate retry logic
with httpx's HTTPTransport while respecting proxy and SSL configurations.
"""

import logging
from functools import partial
from typing import TYPE_CHECKING, Any, Optional, Union, cast

import httpx
from httpx_retries import Retry

from pyatlan.client.common.transport import (
    check_for_duplicate_policy,
    check_for_duplicate_policy_async,
)

if TYPE_CHECKING:
    from pyatlan.client.atlan import AtlanClient

logger = logging.getLogger(__name__)


#: A request may carry its own retry policy in ``request.extensions[RETRY_EXTENSION]``;
#: the transport then uses it instead of the client-wide one.
RETRY_EXTENSION = "pyatlan_retry"


class PyatlanSyncTransport(httpx.BaseTransport):
    """
    A synchronous transport that wraps httpx.HTTPTransport with retry logic.

    This transport properly handles proxy and SSL configurations by passing
    them directly to the underlying HTTPTransport, unlike the default
    RetryTransport which creates its own transport instances.

    Example:
        ```python
        transport = PyatlanSyncTransport(
            retry=Retry(total=5),
            proxy="http://proxy.example.com:8080",
            verify="/path/to/cert.pem"
        )
        client = httpx.Client(transport=transport)
        ```

    Args:
        retry: The retry configuration. Defaults to Retry() if not provided.
        **kwargs: All other arguments are passed to httpx.HTTPTransport,
                 including proxy, verify, cert, trust_env, http1, http2, limits, etc.
    """

    def __init__(
        self,
        retry: Optional[Retry] = None,
        client: Optional["AtlanClient"] = None,
        **kwargs: Any,
    ) -> None:
        self.retry = retry or Retry()
        self._client = client  # Reference to AtlanClient for duplicate checking
        # Ensure trust_env is True by default to respect environment variables
        # unless explicitly overridden
        if "trust_env" not in kwargs:
            kwargs["trust_env"] = True
        # Create the underlying HTTPTransport with all proxy/SSL config
        self._transport = httpx.HTTPTransport(**kwargs)

    def __enter__(self):
        self._transport.__enter__()
        return self

    def __exit__(self, *args):
        return self._transport.__exit__(*args)

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        """
        Sends an HTTP request, possibly with retries.

        Args:
            request: The request to send.

        Returns:
            The final response.
        """
        logger.debug("handle_request started request=%s", request)

        retry = request.extensions.get(RETRY_EXTENSION) or self.retry
        if retry.is_retryable_method(request.method):
            send_method = partial(self._transport.handle_request)
            response = self._retry_operation(request, send_method, retry)
        else:
            response = self._transport.handle_request(request)

        logger.debug(
            "handle_request finished request=%s response=%s", request, response
        )
        return response

    def _retry_operation(
        self,
        request: httpx.Request,
        send_method: partial,
        retry: Optional[Retry] = None,
    ) -> httpx.Response:
        """Execute a request with retry logic."""
        retry = retry or self.retry
        response: Union[httpx.Response, httpx.HTTPError, None] = None

        while True:
            if response is not None:
                logger.debug(
                    "_retry_operation retrying response=%s retry=%s", response, retry
                )
                # Close the response stream before sleeping so httpcore releases
                # the connection back to the pool. Headers are already buffered
                # in memory, so retry.sleep() can still read Retry-After.
                if isinstance(response, httpx.Response):
                    response.close()
                retry = retry.increment()
                retry.sleep(response)

            # Check before EVERY attempt (first + retries).
            # On the first attempt this catches automation re-runs where the policy
            # was already created by a previous run.
            # On retries, the preceding sleep gives the index time to propagate an
            # entity that was committed server-side before a gateway timeout.
            if self._client:
                duplicate_response = check_for_duplicate_policy(self._client, request)
                if duplicate_response:
                    logger.warning(
                        "DUPLICATE PREVENTED: Policy already exists. "
                        "Returning existing policy instead of creating a duplicate."
                    )
                    return duplicate_response

            try:
                response = send_method(request)
            except httpx.HTTPError as e:
                if retry.is_exhausted() or not retry.is_retryable_exception(e):
                    raise
                response = e
                continue

            if retry.is_exhausted() or not retry.is_retryable_status_code(
                cast(httpx.Response, response).status_code
            ):
                return cast(httpx.Response, response)

    def close(self) -> None:
        """Close the underlying transport."""
        self._transport.close()


class PyatlanAsyncTransport(httpx.AsyncBaseTransport):
    """
    An asynchronous transport that wraps httpx.AsyncHTTPTransport with retry logic.

    This transport properly handles proxy and SSL configurations by passing
    them directly to the underlying AsyncHTTPTransport.

    Example:
        ```python
        transport = PyatlanAsyncTransport(
            retry=Retry(total=5),
            proxy="http://proxy.example.com:8080",
            verify="/path/to/cert.pem"
        )
        async with httpx.AsyncClient(transport=transport) as client:
            response = await client.get("https://example.com")
        ```

    Args:
        retry: The retry configuration. Defaults to Retry() if not provided.
        **kwargs: All other arguments are passed to httpx.AsyncHTTPTransport,
                 including proxy, verify, cert, trust_env, http1, http2, limits, etc.
    """

    def __init__(
        self,
        retry: Optional[Retry] = None,
        client: Optional["AtlanClient"] = None,
        **kwargs: Any,
    ) -> None:
        self.retry = retry or Retry()
        self._client = client  # Reference to AtlanClient for duplicate checking
        # Ensure trust_env is True by default to respect environment variables
        # unless explicitly overridden
        if "trust_env" not in kwargs:
            kwargs["trust_env"] = True
        # Create the underlying AsyncHTTPTransport with all proxy/SSL config
        self._transport = httpx.AsyncHTTPTransport(**kwargs)

    async def __aenter__(self):
        await self._transport.__aenter__()
        return self

    async def __aexit__(self, *args):
        return await self._transport.__aexit__(*args)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """
        Sends an HTTP request asynchronously, possibly with retries.

        Args:
            request: The request to perform.

        Returns:
            The final response.
        """
        logger.debug("handle_async_request started request=%s", request)

        retry = request.extensions.get(RETRY_EXTENSION) or self.retry
        if retry.is_retryable_method(request.method):
            send_method = partial(self._transport.handle_async_request)
            response = await self._retry_operation_async(request, send_method, retry)
        else:
            response = await self._transport.handle_async_request(request)

        logger.debug(
            "handle_async_request finished request=%s response=%s", request, response
        )
        return response

    async def _retry_operation_async(
        self,
        request: httpx.Request,
        send_method: partial,
        retry: Optional[Retry] = None,
    ) -> httpx.Response:
        """Execute an async request with retry logic."""
        retry = retry or self.retry
        response: Union[httpx.Response, httpx.HTTPError, None] = None

        while True:
            if response is not None:
                logger.debug(
                    "_retry_operation_async retrying response=%s retry=%s",
                    response,
                    retry,
                )
                # Close the response stream before sleeping so httpcore releases
                # the connection back to the pool. Headers are already buffered
                # in memory, so retry.asleep() can still read Retry-After.
                if isinstance(response, httpx.Response):
                    await response.aclose()
                retry = retry.increment()
                await retry.asleep(response)

            # Check before EVERY attempt (first + retries).
            # On the first attempt this catches automation re-runs where the policy
            # was already created by a previous run.
            # On retries, the preceding sleep gives the index time to propagate an
            # entity that was committed server-side before a gateway timeout.
            if self._client:
                duplicate_response = await check_for_duplicate_policy_async(
                    self._client, request
                )
                if duplicate_response:
                    logger.warning(
                        "DUPLICATE PREVENTED: Policy already exists. "
                        "Returning existing policy instead of creating a duplicate."
                    )
                    return duplicate_response

            try:
                response = await send_method(request)
            except httpx.HTTPError as e:
                if retry.is_exhausted() or not retry.is_retryable_exception(e):
                    raise
                response = e
                continue

            if retry.is_exhausted() or not retry.is_retryable_status_code(
                cast(httpx.Response, response).status_code
            ):
                return cast(httpx.Response, response)

    async def aclose(self) -> None:
        """Close the underlying transport."""
        await self._transport.aclose()
