from io import BytesIO
from pathlib import Path
import httpx
from PIL import Image, ImageFilter
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.routes import get_max_client, get_onec_client, get_vision_provider
from app.core.config import Settings
from app.core.errors import GigaChatError
from app.db.models import Base, SearchLog, User
from app.db.session import get_db_session
from app.main import create_app
from app.schemas.catalog import ProductCard, RecognizedProduct, TextSearchResponse
from app.services.max_client import MaxBotClient
from app.services.onec_client import OneCClient
from app.services.vision_provider import BaseVisionProvider, EasyOCRVisionProvider, FallbackVisionProvider


def _make_png_bytes(width: int = 120, height: int = 120, color: tuple[int, int, int] = (240, 240, 240)) -> bytes:
    img = Image.new("RGB", (width, height), color)
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_blurred_sample_bytes() -> bytes:
    sample_path = Path(__file__).resolve().parents[2] / "assets" / "products" / "LOGI-M330-BLK.png"
    with Image.open(sample_path) as img:
        blurred = img.convert("RGB").filter(ImageFilter.GaussianBlur(radius=12))
        buf = BytesIO()
        blurred.save(buf, format="PNG")
        return buf.getvalue()


class StubVision(BaseVisionProvider):
    provider_name = "gigachat"

    def __init__(self, result: RecognizedProduct | None = None, exc: Exception | None = None) -> None:
        self._result = result
        self._exc = exc

    async def recognize_product(self, image_bytes: bytes, filename: str = "x.png", mime_type: str = "image/png") -> RecognizedProduct:
        if self._exc is not None:
            raise self._exc
        assert self._result is not None
        return self._result


class StubOneC(OneCClient):
    def __init__(self, settings: Settings, *, image_ok: bool = True) -> None:
        super().__init__(settings)
        self._image_ok = image_ok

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

    async def get_item_image(self, item_id: str) -> tuple[bytes, str]:
        if not self._image_ok:
            raise RuntimeError("image missing in 1C")
        return _make_png_bytes(64, 64, (20, 40, 80)), "image/png"


@pytest.mark.asyncio
async def test_max_webhook_uploads_product_image_persists_user_and_metrics(tmp_path):
    db_file = tmp_path / "max_attach.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    sent_payloads: list[dict] = []
    sample_bytes = (Path(__file__).resolve().parents[2] / "assets" / "products" / "LOGI-M330-BLK.png").read_bytes()

    def max_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://cdn.max.ru/photo.jpg":
            return httpx.Response(200, content=sample_bytes, headers={"content-type": "image/png"})
        if request.url.path == "/uploads":
            return httpx.Response(200, json={"url": "https://iu.oneme.ru/upload.do?id=42"})
        if str(request.url).startswith("https://iu.oneme.ru/upload.do"):
            return httpx.Response(200, json={"token": "uploaded-card-tok"})
        if request.url.path == "/messages":
            import json

            sent_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"message": {"body": {"mid": "m-42"}}})
        return httpx.Response(404)

    settings = Settings(max_bot_token="tok-live-sim", vision_fallback_enabled=True)
    app = create_app()

    async def override_db():
        async with session_maker() as s:
            yield s

    failing_primary = StubVision(exc=GigaChatError("GigaChat 503", status_code=502))
    fallback_ocr = EasyOCRVisionProvider(ocr_fn=lambda _b: ["ART: LOGI-MЗЗО-BLK", "Беспроводная мышь Logitech M330"])
    composite_vision = FallbackVisionProvider(primary=failing_primary, fallback=fallback_ocr, fallback_enabled=True)

    async with httpx.AsyncClient(transport=httpx.MockTransport(max_handler)) as max_http:
        app.dependency_overrides[get_db_session] = override_db
        app.dependency_overrides[get_vision_provider] = lambda: composite_vision
        app.dependency_overrides[get_onec_client] = lambda: StubOneC(settings, image_ok=True)
        app.dependency_overrides[get_max_client] = lambda: MaxBotClient(settings, http_client=max_http)

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post(
                "/api/v1/webhook/max",
                json={
                    "update_type": "message_created",
                    "message": {
                        "sender": {"user_id": 777, "username": "ivan_store", "first_name": "Иван", "last_name": "Петров"},
                        "recipient": {"chat_id": 888},
                        "body": {"attachments": [{"type": "image", "payload": {"url": "https://cdn.max.ru/photo.jpg"}}]},
                    },
                },
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "ok"
            assert body["mode"] == "photo"
            assert body["attachments_count"] == 1
            assert body["vision_provider"] == "easyocr_fallback"
            assert len(sent_payloads) == 1
            assert sent_payloads[0]["attachments"] == [{"type": "image", "payload": {"token": "uploaded-card-tok"}}]
            assert "LOGI-M330-BLK" in sent_payloads[0]["text"]

            logs_resp = await client.get("/api/v1/logs")
            assert logs_resp.status_code == 200
            log_item = logs_resp.json()[0]
            assert log_item["user_id"] is not None
            assert len(log_item["image_hash"]) == 64
            assert log_item["execution_time_ms"] >= 0
            assert log_item["vision_provider"] == "easyocr_fallback"
            assert "LOGI-MЗЗО-BLK" in log_item["raw_ocr_text"]

    async with session_maker() as s:
        user = (await s.execute(select(User).where(User.max_user_id == "777"))).scalar_one()
        assert user.username == "ivan_store"
        assert user.first_name == "Иван"
        log_row = (await s.execute(select(SearchLog))).scalar_one()
        assert log_row.user_id == user.id

    await engine.dispose()


@pytest.mark.asyncio
async def test_edge_cases_blurry_blank_unrecognized_and_unsupported_attachment(tmp_path):
    db_file = tmp_path / "edge.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file.as_posix()}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    settings = Settings(max_bot_token="tok-edge", vision_fallback_enabled=False)
    app = create_app()
    sent_messages: list[str] = []

    blurred_bytes = _make_blurred_sample_bytes()
    blank_bytes = _make_png_bytes(10, 10, (255, 255, 255))

    def max_handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://cdn.max.ru/blurry.png":
            return httpx.Response(200, content=blurred_bytes, headers={"content-type": "image/png"})
        if request.url.path == "/messages":
            import json

            sent_messages.append(json.loads(request.content.decode("utf-8"))["text"])
            return httpx.Response(200, json={"message": {"body": {"mid": "m-edge"}}})
        return httpx.Response(404)

    async def override_db():
        async with session_maker() as s:
            yield s

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_vision_provider] = lambda: StubVision(result=RecognizedProduct())
    app.dependency_overrides[get_onec_client] = lambda: StubOneC(settings, image_ok=False)

    async with httpx.AsyncClient(transport=httpx.MockTransport(max_handler)) as max_http:
        app.dependency_overrides[get_max_client] = lambda: MaxBotClient(settings, http_client=max_http)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Blurry photo via REST API -> 422
            res_blur = await client.post("/api/v1/search/photo", files={"file": ("blur.png", blurred_bytes, "image/png")})
            assert res_blur.status_code == 422
            assert res_blur.json()["error"] == "blurry_image"

            # 2. Too small / blank photo via REST API -> 422
            res_tiny = await client.post("/api/v1/search/photo", files={"file": ("tiny.png", blank_bytes, "image/png")})
            assert res_tiny.status_code == 422
            assert res_tiny.json()["error"] == "invalid_image_quality"

            # 3. Unrecognized synthetic bytes -> 422
            res_unrec = await client.post("/api/v1/search/photo", files={"file": ("unk.png", b"not-an-image", "image/png")})
            assert res_unrec.status_code == 422
            assert res_unrec.json()["error"] == "unrecognized_image"

            # 4. Blurry photo via MAX webhook -> 200 with polite hint sent to user
            wh_blur = await client.post(
                "/api/v1/webhook/max",
                json={
                    "update_type": "message_created",
                    "message": {
                        "sender": {"user_id": 505},
                        "recipient": {"chat_id": 606},
                        "body": {"attachments": [{"type": "image", "payload": {"url": "https://cdn.max.ru/blurry.png"}}]},
                    },
                },
            )
            assert wh_blur.status_code == 200
            assert wh_blur.json()["status"] == "unrecognized"
            assert "размытое" in wh_blur.json()["reply_text"]

            # 5. Unsupported attachment type (sticker) -> friendly guidance
            wh_sticker = await client.post(
                "/api/v1/webhook/max",
                json={
                    "update_type": "message_created",
                    "message": {
                        "sender": {"user_id": 505},
                        "recipient": {"chat_id": 606},
                        "body": {"attachments": [{"type": "sticker", "payload": {"code": "hi"}}]},
                    },
                },
            )
            assert wh_sticker.status_code == 200
            assert wh_sticker.json()["status"] == "unsupported_attachment"
            assert len(sent_messages) == 2

    await engine.dispose()


@pytest.mark.asyncio
async def test_onec_and_max_clients_retry_on_transient_errors():
    onec_attempts = 0
    max_attempts = 0

    def onec_handler(request: httpx.Request) -> httpx.Response:
        nonlocal onec_attempts
        onec_attempts += 1
        if onec_attempts == 1:
            return httpx.Response(503, text="1C busy")
        return httpx.Response(200, json={"query": "мышь", "category": "", "total": 0, "items": []})

    def max_handler(request: httpx.Request) -> httpx.Response:
        nonlocal max_attempts
        max_attempts += 1
        if max_attempts == 1:
            return httpx.Response(429, json={"code": "rate_limit"})
        return httpx.Response(200, json={"updates": [], "marker": 10})

    settings = Settings(max_bot_token="tok-retry", onec_retry_attempts=2, max_retry_attempts=2)
    async with httpx.AsyncClient(transport=httpx.MockTransport(onec_handler)) as onec_http:
        onec = OneCClient(settings, http_client=onec_http)
        res = await onec.search(q="мышь")
        assert onec_attempts == 2
        assert res.total == 0

    async with httpx.AsyncClient(transport=httpx.MockTransport(max_handler)) as max_http:
        max_client = MaxBotClient(settings, http_client=max_http)
        updates = await max_client.get_updates(marker=5)
        assert max_attempts == 2
        assert updates["marker"] == 10


@pytest.mark.asyncio
async def test_max_client_get_me_and_ssl_context():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/me"
        assert request.headers["Authorization"] == "tok-me"
        return httpx.Response(200, json={"user_id": 611496011, "username": "se15108981_bot", "is_bot": True})

    settings = Settings(max_bot_token="tok-me")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = MaxBotClient(settings, http_client=http_client)
        me = await client.get_me()
        assert me["username"] == "se15108981_bot"
        ctx = client._build_ssl_context()
        assert ctx is not None


@pytest.mark.asyncio
async def test_max_client_upload_image_parses_photos_map():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/uploads":
            return httpx.Response(200, json={"url": "https://iu.oneme.ru/uploadImage?r=abc"})
        if str(request.url).startswith("https://iu.oneme.ru/uploadImage"):
            return httpx.Response(200, json={"photos": {"0": {"token": "tok-from-photos-map"}}})
        return httpx.Response(404)

    settings = Settings(max_bot_token="tok-up")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = MaxBotClient(settings, http_client=http_client)
        token = await client.upload_image(b"pngdata", "item.png", "image/png")
        assert token == "tok-from-photos-map"
