"""HTTP for collectors: known hosts only, one request at a time, limited in time, rate and size."""

import asyncio
from collections.abc import Mapping
from typing import Self

import httpx

from app.collectors.base import TransientFetchError
from app.collectors.pipeline import Sleep, with_retries

TIMEOUT = httpx.Timeout(30, connect=10)
MIN_INTERVAL_SECONDS = 1.0
MAX_BYTES = 20_000_000


class HostNotAllowed(Exception):
    """The URL is not HTTPS or its host is not on the source's list."""


class ResponseRejected(Exception):
    """An answer that asking again will not improve."""


class UnexpectedFormat(Exception):
    """The page or the file no longer looks the way its collector knows it."""


class SourceClient:
    """Follows no redirects, so an allowed host cannot send the collector somewhere else."""

    def __init__(
        self,
        allowed_hosts: list[str],
        *,
        sleep: Sleep = asyncio.sleep,
        transport: httpx.AsyncBaseTransport | None = None,
        interval: float = MIN_INTERVAL_SECONDS,
    ) -> None:
        self.allowed_hosts = frozenset(allowed_hosts)
        self.retries = 0
        self._sleep = sleep
        self._interval = interval
        self._started = False
        self._client = httpx.AsyncClient(timeout=TIMEOUT, transport=transport)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._client.aclose()

    async def get(self, url: str, params: Mapping[str, str] | None = None) -> bytes:
        return await self._request("GET", url, params=params)

    async def post(self, url: str, data: Mapping[str, str]) -> bytes:
        return await self._request("POST", url, data=data)

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: Mapping[str, str] | None = None,
        data: Mapping[str, str] | None = None,
    ) -> bytes:
        target = httpx.URL(url)
        if target.scheme != "https" or target.host not in self.allowed_hosts:
            raise HostNotAllowed(target.host)

        async def send() -> bytes:
            if self._started:
                await self._sleep(self._interval)
            self._started = True
            try:
                async with self._client.stream(method, url, params=params, data=data) as response:
                    if response.status_code == 429 or response.status_code >= 500:
                        raise TransientFetchError(response.status_code)
                    if response.status_code != 200:
                        raise ResponseRejected(response.status_code)
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise ResponseRejected("too large")
                    return bytes(body)
            except httpx.TransportError as exc:
                raise TransientFetchError(type(exc).__name__) from exc

        body, retries = await with_retries(send, self._sleep)
        self.retries += retries
        return body
