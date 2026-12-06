from pathlib import Path
import httpx
import pytest

from app.core.config import Settings
from app.core.errors import GigaChatError
from app.schemas.catalog import ProductCard, RecognizedProduct
from app.services.gigachat_client import GigaChatClient
from app.services.reranker import rerank_products
from app.services.tag_normalizer import (
    build_query_candidates,
    extract_article_candidates,
    normalize_category,
    normalize_color,
    normalize_recognition,
    tokenize,
)
from app.services.vision_provider import (
    BaseVisionProvider,
    EasyOCRVisionProvider,
    FallbackVisionProvider,
)


class FailingPrimaryProvider(BaseVisionProvider):
    provider_name = "gigachat"

    def __init__(self, exc: Exception) -> None:
        self._exc = exc

    async def recognize_product(self, image_bytes: bytes, filename: str = "p.png", mime_type: str = "image/png") -> RecognizedProduct:
        raise self._exc


class EmptyPrimaryProvider(BaseVisionProvider):
    provider_name = "gigachat"

    async def recognize_product(self, image_bytes: bytes, filename: str = "p.png", mime_type: str = "image/png") -> RecognizedProduct:
        return RecognizedProduct(provider="gigachat")


def test_tag_normalizer_filters_noise_and_normalizes_attributes():
    assert tokenize("Новое фото товара: Беспроводная мышь Logitech для офиса!") == [
        "беспроводная",
        "мышь",
        "logitech",
        "офиса",
    ]
    assert normalize_color("Чёрная (матовая)") == "черный"
    assert normalize_color("Black") == "черный"
    assert normalize_color("неизвестно") == ""
    assert normalize_category("Категория: Периферия") == "Компьютерная периферия"
    assert extract_article_candidates("ART: LOGI-MЗЗО-BLK") == ["LOGI-M330-BLK"]

    rec = normalize_recognition(
        RecognizedProduct(
            category="периферия",
            name="  Беспроводная   мышь  Logitech M330  ",
            color="чёрный",
            characteristics=["1000 DPI", "товар", "1000 dpi", "Беспроводная 2.4 ГГц"],
            article="нет",
            packaging_text="ART: LOGI-MЗЗО-BLK Silent Plus",
            search_queries=["фото", "мышь Logitech", "Мышь   Logitech"],
        )
    )
    assert rec.category == "Компьютерная периферия"
    assert rec.color == "черный"
    assert rec.article == "LOGI-M330-BLK"
    assert rec.characteristics == ["1000 DPI", "Беспроводная 2.4 ГГц"]
    assert rec.search_queries[0] == "LOGI-M330-BLK"

    candidates = build_query_candidates(rec)
    assert candidates[0] == ("LOGI-M330-BLK", "")
    assert any(cat == "Компьютерная периферия" for _q, cat in candidates)


def test_reranker_prioritizes_article_color_category_and_stock():
    rec = RecognizedProduct(
        category="Компьютерная периферия",
        name="Беспроводная мышь Logitech M330",
        color="черный",
        characteristics=["1000 DPI", "беспроводная"],
        article="LOGI-M330-BLK",
    )
    weak_high_1c_score = ProductCard(
        id="item-wrong",
        name="Коврик для мыши офисный",
        article="PAD-001",
        category="Аксессуары",
        color="синий",
        stock=0,
        score=12.0,
    )
    exact_match = ProductCard(
        id="item-right",
        name="Беспроводная мышь Logitech M330 Silent Plus",
        article="LOGI-M330-BLK",
        category="Компьютерная периферия",
        characteristics=["Черный, 1000 DPI, беспроводная"],
        stock=10,
        score=8.0,
    )

    ranked = rerank_products([weak_high_1c_score, exact_match], rec, limit=5)
    assert ranked[0].id == "item-right"
    assert ranked[0].score > ranked[1].score


@pytest.mark.asyncio
async def test_easyocr_provider_with_injected_ocr_and_fallback_strategy():
    easy = EasyOCRVisionProvider(
        ocr_fn=lambda _b: [
            "ART: LOGI-MЗЗО-BLK",
            "Беспроводная мышь Logitech M330 Silent Plus",
            "Black",
        ]
    )
    direct = await easy.recognize_product(b"dummy-image-bytes")
    assert direct.provider == "easyocr"
    assert direct.article == "LOGI-M330-BLK"
    assert direct.color == "черный"
    assert "LOGI-MЗЗО-BLK" in direct.raw_ocr_text

    fallback_on_error = FallbackVisionProvider(
        primary=FailingPrimaryProvider(GigaChatError("GigaChat unavailable", status_code=502)),
        fallback=easy,
        fallback_enabled=True,
    )
    res_err = await fallback_on_error.recognize_product(b"dummy-image-bytes")
    assert res_err.provider == "easyocr_fallback"
    assert res_err.article == "LOGI-M330-BLK"

    fallback_on_empty = FallbackVisionProvider(
        primary=EmptyPrimaryProvider(),
        fallback=easy,
        fallback_enabled=True,
    )
    res_empty = await fallback_on_empty.recognize_product(b"dummy-image-bytes")
    assert res_empty.provider == "easyocr"
    assert res_empty.article == "LOGI-M330-BLK"

    no_fallback_on_400 = FallbackVisionProvider(
        primary=FailingPrimaryProvider(GigaChatError("Empty image", code="empty_image", status_code=400)),
        fallback=easy,
        fallback_enabled=True,
    )
    with pytest.raises(GigaChatError):
        await no_fallback_on_400.recognize_product(b"dummy-image-bytes")


@pytest.mark.asyncio
async def test_easyocr_provider_real_sample_image():
    sample_path = Path(__file__).resolve().parents[2] / "assets" / "products" / "LOGI-M330-BLK.png"
    assert sample_path.exists()
    provider = EasyOCRVisionProvider(Settings(easyocr_languages="ru,en", easyocr_gpu=False))
    rec = await provider.recognize_product(sample_path.read_bytes(), filename=sample_path.name)
    assert rec.provider == "easyocr"
    assert rec.article == "LOGI-M330-BLK"
    assert "Logitech" in rec.raw_ocr_text


@pytest.mark.asyncio
async def test_gigachat_retries_on_transient_503():
    chat_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal chat_attempts
        if str(request.url).endswith("/oauth"):
            return httpx.Response(200, json={"access_token": "tok-retry", "expires_at": 9999999999000})
        if str(request.url).endswith("/files"):
            return httpx.Response(200, json={"id": "file-retry"})
        if str(request.url).endswith("/chat/completions"):
            chat_attempts += 1
            if chat_attempts == 1:
                return httpx.Response(503, text="temporarily busy")
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": '{"name": "Термос Stanley", "article": "TRM-STL-500"}'}}]},
            )
        return httpx.Response(404)

    settings = Settings(gigachat_auth_key="dGVzdDp0ZXN0", vision_retry_attempts=2)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = GigaChatClient(settings, http_client=http_client)
        res = await client.recognize_product(b"fake-png", "thermos.png", "image/png")
    assert chat_attempts == 2
    assert res.article == "TRM-STL-500"
    assert res.provider == "gigachat"
