import asyncio
from typing import Any
import httpx

from app.core.config import Settings
from app.core.errors import NotFoundError, OneCServiceError
from app.schemas.catalog import ProductCard, TextSearchResponse


class OneCClient:
    """Async HTTP client for 1C:UNF BotCatalog HTTP service."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._external_client = http_client

    def _auth(self) -> tuple[str, str] | None:
        if self._settings.onec_username:
            return (self._settings.onec_username, self._settings.onec_password)
        return None

    def _get_client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        return httpx.AsyncClient(
            base_url=self._settings.onec_base_url.rstrip("/"),
            auth=self._auth(),
            timeout=self._settings.onec_timeout_seconds,
        )

    async def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        close_client = self._external_client is None
        client = self._get_client()
        url = path if self._external_client is None else f"{self._settings.onec_base_url.rstrip('/')}{path}"
        max_attempts = max(1, int(self._settings.onec_retry_attempts))
        try:
            for attempt in range(max_attempts):
                try:
                    resp = await client.request(method, url, **kwargs)
                    if resp.status_code in {502, 503, 504} and attempt + 1 < max_attempts:
                        await asyncio.sleep(0.3 * (attempt + 1))
                        continue
                    return resp
                except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                    if attempt + 1 < max_attempts:
                        await asyncio.sleep(0.3 * (attempt + 1))
                        continue
                    raise OneCServiceError(f"1C HTTP service unreachable: {exc}") from exc
                except httpx.HTTPError as exc:
                    raise OneCServiceError(f"1C HTTP service unreachable: {exc}") from exc
            raise OneCServiceError("1C HTTP service request failed after retries")
        finally:
            if close_client:
                await client.aclose()

    async def ping(self) -> dict[str, Any]:
        resp = await self._request("GET", "/v1/ping")
        if resp.status_code != 200:
            raise OneCServiceError(f"1C /v1/ping returned {resp.status_code}: {resp.text[:300]}")
        return resp.json()

    async def search(
        self,
        q: str = "",
        category: str = "",
        limit: int = 5,
        include_image: bool = True,
    ) -> TextSearchResponse:
        params = {
            "q": q,
            "category": category,
            "limit": limit,
            "include_image": "true" if include_image else "false",
        }
        resp = await self._request("GET", "/v1/search", params=params)
        if resp.status_code != 200:
            raise OneCServiceError(f"1C /v1/search returned {resp.status_code}: {resp.text[:300]}")
        payload = resp.json()
        return TextSearchResponse(
            query=payload.get("query", q),
            category=payload.get("category", category),
            total=payload.get("total", len(payload.get("items", []))),
            items=[ProductCard.model_validate(item) for item in payload.get("items", [])],
        )

    async def get_item(self, item_id: str, include_image: bool = True) -> ProductCard:
        params = {"include_image": "true" if include_image else "false"}
        resp = await self._request("GET", f"/v1/item/{item_id}", params=params)
        if resp.status_code == 404:
            raise NotFoundError(f"Product {item_id} not found in 1C", code="item_not_found")
        if resp.status_code != 200:
            raise OneCServiceError(f"1C /v1/item returned {resp.status_code}: {resp.text[:300]}")
        return ProductCard.model_validate(resp.json())

    async def get_item_image(self, item_id: str) -> tuple[bytes, str]:
        resp = await self._request("GET", f"/v1/item/{item_id}/image")
        if resp.status_code == 404:
            raise NotFoundError(f"Image for product {item_id} not found in 1C", code="image_not_found")
        if resp.status_code != 200:
            raise OneCServiceError(f"1C /v1/item/image returned {resp.status_code}: {resp.text[:300]}")
        content_type = resp.headers.get("content-type", "image/png")
        return resp.content, content_type
