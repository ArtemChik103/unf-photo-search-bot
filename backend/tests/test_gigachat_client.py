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


@pytest.mark.asyncio
async def test_gigachat_converts_webp_to_png_before_upload():
    from io import BytesIO
    from PIL import Image

    webp_buf = BytesIO()
    Image.new("RGB", (40, 40), (10, 20, 30)).save(webp_buf, format="WEBP")
    uploaded_bytes = b""

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal uploaded_bytes
        if str(request.url).endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "tok-webp", "expires_at": 9999999999000})
        if str(request.url).endswith("/files"):
            uploaded_bytes = request.content
            assert b"image/png" in uploaded_bytes
            return httpx.Response(200, json={"id": "file-webp"})
        if str(request.url).endswith("/chat/completions"):
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"name": "Мышь", "article": "LOGI-M330-BLK"}'}}]},
            )
        return httpx.Response(404)

    settings = Settings(gigachat_auth_key="dGVzdDp0ZXN0")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = GigaChatClient(settings, http_client=http_client)
        res = await client.recognize_product(webp_buf.getvalue(), "max_photo.jpg", "image/webp")
    assert res.article == "LOGI-M330-BLK"
    assert b"\x89PNG" in uploaded_bytes
