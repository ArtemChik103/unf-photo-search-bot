"""Orchestrates image quality validation, vision recognition, tag normalization, 1C search, Python reranking, and DB logging."""

import hashlib
import time
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import UnrecognizedImageError
from app.db.repository import SearchRepository
from app.schemas.catalog import PhotoSearchResponse, ProductCard, RecognizedProduct
from app.services.onec_client import OneCClient
from app.services.reranker import rerank_products
from app.services.tag_normalizer import build_query_candidates, normalize_recognition
from app.services.vision_provider import (
    BaseVisionProvider,
    has_usable_recognition,
    inspect_image_quality,
)


def _build_query_candidates(recognition: RecognizedProduct) -> list[tuple[str, str]]:
    """Backward-compatible wrapper around tag_normalizer.build_query_candidates."""
    return build_query_candidates(recognition)


class ProductSearchPipeline:
    """Coordinates DB audit logging, vision analysis (with fallback), 1C:UNF lookup, and reranking."""

    def __init__(
        self,
        *,
        onec: OneCClient,
        session: AsyncSession,
        vision_provider: BaseVisionProvider | Any | None = None,
        gigachat: Any | None = None,
        settings: Settings | None = None,
    ) -> None:
        provider = vision_provider or gigachat
        if provider is None:
            raise ValueError("Either vision_provider or gigachat must be provided")
        self._vision = provider
        self._onec = onec
        self._repo = SearchRepository(session)
        self._settings = settings or Settings()

    async def search_by_photo(
        self,
        *,
        image_bytes: bytes,
        filename: str,
        mime_type: str,
        limit: int = 5,
        include_image: bool = True,
        source: str = "api",
        external_user_id: str | None = None,
        external_chat_id: str | None = None,
        user_id: int | None = None,
    ) -> PhotoSearchResponse:
        started = time.perf_counter()
        image_hash = hashlib.sha256(image_bytes).hexdigest() if image_bytes else ""

        log = await self._repo.create_pending_log(
            source=source,
            image_filename=filename,
            image_hash=image_hash or None,
            external_user_id=external_user_id,
            external_chat_id=external_chat_id,
            user_id=user_id,
        )

        last_ocr_text: str | None = None
        last_provider: str | None = None

        try:
            quality = inspect_image_quality(
                image_bytes,
                min_side_px=self._settings.min_image_side_px,
                blur_edge_std_threshold=self._settings.blur_edge_std_threshold,
            )
            if quality.get("decodable"):
                if quality.get("too_small") or quality.get("blank"):
                    raise UnrecognizedImageError(
                        "Изображение слишком маленькое или пустое. Отправьте чёткое фото товара крупным планом.",
                        code="invalid_image_quality",
                    )
                if quality.get("blurry"):
                    raise UnrecognizedImageError(
                        "Фото слишком размытое, не удалось распознать детали товара. "
                        "Сделайте более чёткий снимок при хорошем освещении или введите название/артикул текстом.",
                        code="blurry_image",
                    )

            raw_recognition = await self._vision.recognize_product(
                image_bytes=image_bytes,
                filename=filename,
                mime_type=mime_type,
            )
            recognition = normalize_recognition(raw_recognition)
            last_ocr_text = recognition.raw_ocr_text or None
            last_provider = recognition.provider or getattr(self._vision, "provider_name", None)

            if not has_usable_recognition(recognition):
                raise UnrecognizedImageError(
                    "Не удалось распознать товар или текст на изображении. "
                    "Попробуйте сфотографировать этикетку/упаковку ближе или отправьте артикул текстом.",
                    code="unrecognized_image",
                )

            candidates = build_query_candidates(recognition)
            merged: dict[str, ProductCard] = {}
            used_queries: list[str] = []

            fetch_limit = max(limit, 8)
            for q, cat in candidates[:4]:
                res = await self._onec.search(
                    q=q,
                    category=cat,
                    limit=fetch_limit,
                    include_image=include_image,
                )
                label = f"{q} [{cat}]".strip() if cat else q
                if label:
                    used_queries.append(label)
                for item in res.items:
                    existing = merged.get(item.id)
                    if existing is None or item.score > existing.score:
                        merged[item.id] = item
                if recognition.article and any(
                    item.article.lower() == recognition.article.lower() for item in res.items
                ):
                    break

            ranked = rerank_products(list(merged.values()), recognition, limit=limit)
            query_used = " | ".join(used_queries) or recognition.name or recognition.category
            elapsed_ms = int((time.perf_counter() - started) * 1000)

            await self._repo.mark_success(
                log.id,
                recognition=recognition,
                query_used=query_used,
                items=ranked,
                execution_time_ms=elapsed_ms,
                raw_ocr_text=recognition.raw_ocr_text,
                vision_provider=last_provider,
            )
            return PhotoSearchResponse(
                log_id=log.id,
                status="SUCCESS",
                query_used=query_used,
                image_hash=image_hash,
                execution_time_ms=elapsed_ms,
                vision_provider=last_provider or "",
                recognition=recognition,
                total=len(ranked),
                items=ranked,
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            await self._repo.mark_failed(
                log.id,
                str(exc),
                execution_time_ms=elapsed_ms,
                raw_ocr_text=last_ocr_text,
                vision_provider=last_provider,
            )
            raise
