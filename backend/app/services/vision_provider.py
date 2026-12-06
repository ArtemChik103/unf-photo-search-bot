"""Strategy pattern for Vision providers (GigaChat primary + EasyOCR local fallback)."""

from abc import ABC, abstractmethod
import asyncio
from io import BytesIO
import logging
import re
from threading import Lock
from typing import Any, Callable

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

from app.core.config import Settings
from app.core.errors import VisionError
from app.schemas.catalog import RecognizedProduct
from app.services.tag_normalizer import (
    COLOR_SYNONYMS,
    extract_article_candidates,
    normalize_recognition,
    normalize_text,
    tokenize,
)

logger = logging.getLogger(__name__)

_READER_CACHE: dict[tuple[tuple[str, ...], bool], Any] = {}
_READER_LOCK = Lock()


class BaseVisionProvider(ABC):
    """Abstract Strategy interface for product image recognition providers."""

    provider_name: str = "base"

    @abstractmethod
    async def recognize_product(
        self,
        image_bytes: bytes,
        filename: str = "product.png",
        mime_type: str = "image/png",
    ) -> RecognizedProduct:
        """Analyze product image bytes and return structured RecognizedProduct attributes."""


def inspect_image_quality(
    image_bytes: bytes,
    *,
    min_side_px: int = 24,
    blur_edge_std_threshold: float = 3.0,
) -> dict[str, Any]:
    """Inspect image dimensions, blankness, and edge sharpness using Pillow."""
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            width, height = img.size
            if min(width, height) < min_side_px:
                return {
                    "decodable": True,
                    "too_small": True,
                    "blank": False,
                    "blurry": False,
                    "width": width,
                    "height": height,
                    "reason": "image_too_small",
                }
            gray = img.convert("L")
            luma_std = float(ImageStat.Stat(gray).stddev[0])
            if luma_std < 1.5:
                return {
                    "decodable": True,
                    "too_small": False,
                    "blank": True,
                    "blurry": True,
                    "width": width,
                    "height": height,
                    "luma_std": round(luma_std, 2),
                    "edge_std": 0.0,
                    "reason": "blank_image",
                }
            edges = gray.filter(ImageFilter.FIND_EDGES).crop((2, 2, width - 2, height - 2))
            edge_std = float(ImageStat.Stat(edges).stddev[0])
            is_blurry = blur_edge_std_threshold > 0 and edge_std < blur_edge_std_threshold
            return {
                "decodable": True,
                "too_small": False,
                "blank": False,
                "blurry": is_blurry,
                "width": width,
                "height": height,
                "luma_std": round(luma_std, 2),
                "edge_std": round(edge_std, 2),
                "reason": "blurry_image" if is_blurry else "ok",
            }
    except (UnidentifiedImageError, OSError):
        return {
            "decodable": False,
            "too_small": False,
            "blank": False,
            "blurry": False,
            "reason": "not_decodable",
        }


def has_usable_recognition(recognition: RecognizedProduct) -> bool:
    """Return True if recognition contains at least one meaningful search attribute."""
    return any(
        [
            bool(recognition.article.strip()),
            bool(recognition.name.strip()),
            bool(recognition.category.strip()),
            bool(recognition.search_queries),
            bool(recognition.packaging_text.strip()),
            bool(recognition.raw_ocr_text.strip()),
        ]
    )


def _get_easyocr_reader(languages: tuple[str, ...], gpu: bool) -> Any:
    key = (languages, gpu)
    with _READER_LOCK:
        reader = _READER_CACHE.get(key)
        if reader is None:
            import easyocr  # Lazy import so tests/startup without OCR stay fast

            reader = easyocr.Reader(list(languages), gpu=gpu, verbose=False)
            _READER_CACHE[key] = reader
        return reader


def _detect_color_from_text(text: str) -> str:
    norm = normalize_text(text)
    for tok in norm.split():
        if tok in COLOR_SYNONYMS:
            return COLOR_SYNONYMS[tok]
    return ""


class EasyOCRVisionProvider(BaseVisionProvider):
    """Local CPU/GPU fallback vision provider powered by EasyOCR."""

    provider_name = "easyocr"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        languages: list[str] | None = None,
        gpu: bool | None = None,
        ocr_fn: Callable[[bytes], list[str]] | None = None,
    ) -> None:
        self._settings = settings or Settings()
        raw_langs = languages or [
            lang.strip() for lang in self._settings.easyocr_languages.split(",") if lang.strip()
        ]
        self._languages = tuple(raw_langs or ["ru", "en"])
        self._gpu = self._settings.easyocr_gpu if gpu is None else gpu
        self._ocr_fn = ocr_fn

    def _run_ocr_sync(self, image_bytes: bytes) -> list[str]:
        if self._ocr_fn is not None:
            return [str(line).strip() for line in self._ocr_fn(image_bytes) if str(line).strip()]

        import numpy as np

        try:
            with Image.open(BytesIO(image_bytes)) as img:
                rgb = img.convert("RGB")
                arr = np.asarray(rgb)
        except (UnidentifiedImageError, OSError) as exc:
            raise VisionError(
                "Не удалось прочитать изображение для локального OCR.",
                code="invalid_image",
                status_code=400,
            ) from exc

        reader = _get_easyocr_reader(self._languages, self._gpu)
        results = reader.readtext(arr, detail=0)
        return [str(line).strip() for line in results if str(line).strip()]

    async def recognize_product(
        self,
        image_bytes: bytes,
        filename: str = "product.png",
        mime_type: str = "image/png",
    ) -> RecognizedProduct:
        if not image_bytes:
            raise VisionError("Empty image payload", code="empty_image", status_code=400)

        lines = await asyncio.to_thread(self._run_ocr_sync, image_bytes)
        raw_ocr_text = " | ".join(lines)

        articles = extract_article_candidates(raw_ocr_text)
        article = articles[0] if articles else ""
        color = _detect_color_from_text(raw_ocr_text)

        non_article_lines = [
            line
            for line in lines
            if not re.match(r"^(?:ART|АРТ|SKU|CODE)\s*[:#№]?", line.strip(), flags=re.IGNORECASE)
        ]
        name = max(non_article_lines, key=len) if non_article_lines else (lines[0] if lines else "")

        queries: list[str] = []
        if article:
            queries.append(article)
        for line in non_article_lines:
            tokens = tokenize(line, remove_stop_words=True)
            if tokens:
                queries.append(" ".join(tokens[:4]))

        recognition = RecognizedProduct(
            name=name[:160],
            color=color,
            article=article,
            packaging_text=raw_ocr_text[:500],
            search_queries=queries,
            raw_response=raw_ocr_text,
            raw_ocr_text=raw_ocr_text,
            provider=self.provider_name,
        )
        return normalize_recognition(recognition)


class FallbackVisionProvider(BaseVisionProvider):
    """Composite Strategy: runs primary provider and falls back to EasyOCR on failure or empty result."""

    provider_name = "fallback"

    def __init__(
        self,
        primary: BaseVisionProvider,
        fallback: BaseVisionProvider | None = None,
        *,
        fallback_enabled: bool = True,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._fallback_enabled = fallback_enabled

    async def recognize_product(
        self,
        image_bytes: bytes,
        filename: str = "product.png",
        mime_type: str = "image/png",
    ) -> RecognizedProduct:
        if not image_bytes:
            raise VisionError("Empty image payload", code="empty_image", status_code=400)

        primary_error: Exception | None = None
        try:
            primary_res = await self._primary.recognize_product(
                image_bytes=image_bytes,
                filename=filename,
                mime_type=mime_type,
            )
            if not primary_res.provider:
                primary_res = primary_res.model_copy(
                    update={"provider": getattr(self._primary, "provider_name", "primary")}
                )
            if has_usable_recognition(primary_res) or not (self._fallback_enabled and self._fallback):
                return primary_res
            logger.warning("Primary vision provider returned empty attributes; trying fallback provider.")
        except VisionError as exc:
            if exc.status_code == 400 or not (self._fallback_enabled and self._fallback):
                raise
            primary_error = exc
            logger.warning("Primary vision provider failed (%s); falling back to %s", exc, self._fallback.provider_name)
        except Exception as exc:
            if not (self._fallback_enabled and self._fallback):
                raise
            primary_error = exc
            logger.warning("Primary vision provider error (%s); falling back to %s", exc, self._fallback.provider_name)

        assert self._fallback is not None
        try:
            fb_res = await self._fallback.recognize_product(
                image_bytes=image_bytes,
                filename=filename,
                mime_type=mime_type,
            )
            fb_name = fb_res.provider or self._fallback.provider_name
            if primary_error is not None:
                fb_name = f"{fb_name}_fallback"
            return fb_res.model_copy(update={"provider": fb_name})
        except Exception as fb_exc:
            if primary_error is not None:
                raise VisionError(
                    f"Основной и резервный модули распознавания недоступны: {primary_error}; {fb_exc}",
                    code="vision_unavailable",
                    status_code=502,
                ) from fb_exc
            raise
