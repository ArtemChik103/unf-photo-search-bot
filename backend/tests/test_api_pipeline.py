import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.routes import get_gigachat_client, get_max_client, get_onec_client
from app.core.config import Settings, load_env
from app.db.models import Base
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.catalog import ProductCard, RecognizedProduct, TextSearchResponse
from app.services.max_client import MaxBotClient


class FakeGigaChat:
    async def recognize_product(self, image_bytes: bytes, filename: str = "x.png", mime_type: str = "image/png") -> RecognizedProduct:
        return RecognizedProduct(
            category="Компьютерная периферия",
            name="Беспроводная мышь Logitech M330",
            color="Черный",
            characteristics=["1000 DPI", "2.4 ГГц"],
            article="LOGI-M330-BLK",
            packaging_text="Logitech M330",
            search_queries=["мышь Logitech", "LOGI-M330-BLK"],
        )


class FakeOneC:
    async def ping(self):
        return {"status": "ok", "service": "1c-unf-bot-api", "items_count": 14}

    async def search(self, q: str = "", category: str = "", limit: int = 5, include_image: bool = True):
        return TextSearchResponse(
            query=q,
            category=category,
            total=1,
            items=[
                ProductCard(
                    id="id-mouse-1",
                    name="Беспроводная мышь Logitech M330 Silent Plus",
                    article="LOGI-M330-BLK",
                    category="Компьютерная периферия",
                    price=1890,
                    currency="RUB",
                    stock=14,
                    score=10,
                    has_image=True,
                )
            ],
        )


class FakeMax(MaxBotClient):
    async def download_attachment(self, url: str) -> tuple[bytes, str]:
        return b"fake-jpeg-bytes", "image/jpeg"


@pytest.mark.asyncio
async def test_photo_search_and_max_webhook_persists_logs(tmp_path):
    db_file = tmp_path / "test.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    app = create_app()

    async def override_db():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_gigachat_client] = lambda: FakeGigaChat()
    app.dependency_overrides[get_onec_client] = lambda: FakeOneC()
    app.dependency_overrides[get_max_client] = lambda: FakeMax(Settings(max_bot_token=""))

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        bad = await client.post("/api/v1/search/photo", files={"file": ("doc.txt", b"hello", "text/plain")})
        assert bad.status_code == 400

        res = await client.post("/api/v1/search/photo", files={"file": ("mouse.png", b"pngdata", "image/png")})
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "SUCCESS"
        assert body["total"] == 1
        assert body["items"][0]["article"] == "LOGI-M330-BLK"

        wh = await client.post(
            "/api/v1/webhook/max",
            json={
                "update_type": "message_created",
                "message": {
                    "sender": {"user_id": 101},
                    "recipient": {"chat_id": 202},
                    "body": {"attachments": [{"type": "image", "payload": {"url": "https://cdn.max.ru/photo.jpg"}}]},
                },
            },
        )
        assert wh.status_code == 200
        assert wh.json()["total"] == 1
        assert "LOGI-M330-BLK" in wh.json()["reply_text"]

        wh_start = await client.post(
            "/api/v1/webhook/max",
            json={
                "update_type": "message_created",
                "message": {
                    "sender": {"user_id": 101},
                    "recipient": {"chat_id": 202},
                    "body": {"text": "/start"},
                },
            },
        )
        assert wh_start.status_code == 200
        assert wh_start.json()["mode"] == "welcome"

        wh_text = await client.post(
            "/api/v1/webhook/max",
            json={
                "update_type": "message_created",
                "message": {
                    "sender": {"user_id": 101},
                    "recipient": {"chat_id": 202},
                    "body": {"text": "мышь"},
                },
            },
        )
        assert wh_text.status_code == 200
        assert wh_text.json()["mode"] == "text"
        assert "LOGI-M330-BLK" in wh_text.json()["reply_text"]

        logs = await client.get("/api/v1/logs")
        assert logs.status_code == 200
        assert len(logs.json()) == 2
        assert logs.json()[0]["source"] == "max"
        assert logs.json()[1]["source"] == "api"

    await engine.dispose()


def test_load_env_helper_runs_cleanly():
    load_env()
    assert Settings().max_api_base_url.startswith("https://platform-api2.max.ru")


@pytest.mark.asyncio
async def test_max_client_upload_and_attachment_not_ready_retry():
    send_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal send_attempts
        if request.url.path == "/uploads":
            assert request.url.params["type"] == "image"
            assert request.headers["Authorization"] == "tok-test"
            return httpx.Response(200, json={"url": "https://iu.oneme.ru/upload.do?id=1"})
        if str(request.url).startswith("https://iu.oneme.ru/upload.do"):
            return httpx.Response(200, json={"token": "img-tok-99"})
        if request.url.path == "/messages":
            send_attempts += 1
            if send_attempts == 1:
                return httpx.Response(
                    400,
                    json={"code": "attachment.not.ready", "message": "Key: errors.process.attachment.file.not.processed"},
                )
            return httpx.Response(200, json={"message": {"body": {"mid": "m1"}}})
        return httpx.Response(404)

    settings = Settings(max_bot_token="tok-test")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = MaxBotClient(settings, http_client=http_client)
        token = await client.upload_image(b"pngbytes", "item.png", "image/png")
        assert token == "img-tok-99"
        res = await client.send_message(
            chat_id=123,
            text="Товар найден",
            attachments=[{"type": "image", "payload": {"token": token}}],
        )
        assert send_attempts == 2
        assert res["message"]["body"]["mid"] == "m1"
