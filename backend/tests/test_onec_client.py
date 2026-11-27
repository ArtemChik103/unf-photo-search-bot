import httpx
import pytest

from app.core.config import Settings
from app.core.errors import NotFoundError, OneCServiceError
from app.services.onec_client import OneCClient


@pytest.mark.asyncio
async def test_onec_client_search_and_item_and_image():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/v1/ping"):
            return httpx.Response(200, json={"status": "ok", "items_count": 14})
        if request.url.path.endswith("/v1/search"):
            return httpx.Response(
                200,
                json={
                    "query": "мышь",
                    "category": "",
                    "total": 1,
                    "items": [
                        {
                            "id": "uuid-1",
                            "code": "001",
                            "name": "Беспроводная мышь Logitech M330",
                            "article": "LOGI-M330-BLK",
                            "category": "Компьютерная периферия",
                            "price": 1890,
                            "currency": "RUB",
                            "stock": 14,
                            "score": 8,
                            "has_image": True,
                        }
                    ],
                },
            )
        if request.url.path.endswith("/v1/item/missing"):
            return httpx.Response(404, json={"error": "item_not_found"})
        if request.url.path.endswith("/v1/item/uuid-1/image"):
            return httpx.Response(200, content=b"\x89PNG\r\n\x1a\n", headers={"content-type": "image/png"})
        return httpx.Response(500, text="unexpected")

    settings = Settings(onec_base_url="http://localhost:8081/unf_bot/hs/bot_api")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OneCClient(settings, http_client=http_client)
        ping = await client.ping()
        assert ping["items_count"] == 14

        search = await client.search(q="мышь")
        assert search.total == 1
        assert search.items[0].article == "LOGI-M330-BLK"

        img, ctype = await client.get_item_image("uuid-1")
        assert ctype == "image/png"
        assert img.startswith(b"\x89PNG")

        with pytest.raises(NotFoundError):
            await client.get_item("missing")


@pytest.mark.asyncio
async def test_onec_client_raises_on_500():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    settings = Settings(onec_base_url="http://localhost:8081/unf_bot/hs/bot_api")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = OneCClient(settings, http_client=http_client)
        with pytest.raises(OneCServiceError):
            await client.ping()
