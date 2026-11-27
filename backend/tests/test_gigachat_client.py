import json
import httpx
import pytest

from app.core.config import Settings
from app.core.errors import GigaChatError
from app.services.gigachat_client import GigaChatClient


@pytest.mark.asyncio
async def test_gigachat_recognize_parses_fenced_json_and_caches_token():
    oauth_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal oauth_calls
        if str(request.url).endswith("/oauth"):
            oauth_calls += 1
            return httpx.Response(200, json={"access_token": "tok-123", "expires_at": 9999999999000})
        if str(request.url).endswith("/files"):
            assert request.headers["Authorization"] == "Bearer tok-123"
            return httpx.Response(200, json={"id": "file-abc"})
        if str(request.url).endswith("/chat/completions"):
            content = """```json
            {
              "category": "Электроинструменты",
              "name": "Шуруповерт Bosch GSR 120-LI",
              "color": "Синий",
              "characteristics": ["12V", "30 Нм"],
              "article": "DRL-BOS-12V",
              "packaging_text": "Bosch GSR 120-LI",
              "search_queries": ["шуруповерт Bosch", "DRL-BOS-12V"]
            }
            ```"""
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    settings = Settings(gigachat_auth_key="dGVzdDp0ZXN0")
    async with httpx.AsyncClient(transport=transport) as http_client:
        client = GigaChatClient(settings, http_client=http_client)
        res1 = await client.recognize_product(b"fake-png-bytes", "drill.png", "image/png")
        res2 = await client.recognize_product(b"fake-png-bytes", "drill.png", "image/png")

    assert oauth_calls == 1
    assert res1.category == "Электроинструменты"
    assert res1.article == "DRL-BOS-12V"
    assert res1.color == "Синий"
    assert res1.characteristics == ["12V", "30 Нм"]
    assert res2.name == "Шуруповерт Bosch GSR 120-LI"


@pytest.mark.asyncio
async def test_gigachat_empty_image_raises_validation_error():
    settings = Settings(gigachat_auth_key="dGVzdDp0ZXN0")
    client = GigaChatClient(settings)
    with pytest.raises(GigaChatError) as exc_info:
        await client.recognize_product(b"", "empty.png", "image/png")
    assert exc_info.value.code == "empty_image"
