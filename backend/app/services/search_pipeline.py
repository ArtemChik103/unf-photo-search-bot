from sqlalchemy.ext.asyncio import AsyncSession

from app.db.repository import SearchRepository
from app.schemas.catalog import PhotoSearchResponse, ProductCard, RecognizedProduct
from app.services.gigachat_client import GigaChatClient
from app.services.onec_client import OneCClient


def _build_query_candidates(recognition: RecognizedProduct) -> list[tuple[str, str]]:
    """Build ordered (q, category) search pairs from GigaChat structured output."""
    candidates: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(q: str, cat: str = "") -> None:
        key = (q.strip().lower(), cat.strip().lower())
        if (q.strip() or cat.strip()) and key not in seen:
            seen.add(key)
            candidates.append((q.strip(), cat.strip()))

    if recognition.article:
        add(recognition.article, "")
    if recognition.name:
        add(recognition.name, recognition.category)
        add(recognition.name, "")
    for q in recognition.search_queries:
        add(q, "")
    if recognition.characteristics:
        add(" ".join(recognition.characteristics[:3]), "")
    if recognition.category:
        add("", recognition.category)
    return candidates


class ProductSearchPipeline:
    """Coordinates DB audit logging, GigaChat vision analysis, and 1C:UNF catalog lookup."""

    def __init__(self, gigachat: GigaChatClient, onec: OneCClient, session: AsyncSession) -> None:
        self._gigachat = gigachat
        self._onec = onec
        self._repo = SearchRepository(session)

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
    ) -> PhotoSearchResponse:
        log = await self._repo.create_pending_log(
            source=source,
            image_filename=filename,
            external_user_id=external_user_id,
            external_chat_id=external_chat_id,
        )

        try:
            recognition = await self._gigachat.recognize_product(
                image_bytes=image_bytes,
                filename=filename,
                mime_type=mime_type,
            )

            candidates = _build_query_candidates(recognition)
            merged: dict[str, ProductCard] = {}
            used_queries: list[str] = []

            for q, cat in candidates[:4]:
                res = await self._onec.search(
                    q=q,
                    category=cat,
                    limit=limit,
                    include_image=include_image,
                )
                label = f"{q} [{cat}]".strip() if cat else q
                if label:
                    used_queries.append(label)
                for item in res.items:
                    existing = merged.get(item.id)
                    if existing is None or item.score > existing.score:
                        merged[item.id] = item
                # If exact article matched with high score, stop early
                if recognition.article and any(
                    item.article.lower() == recognition.article.lower() for item in res.items
                ):
                    break

            ranked = sorted(merged.values(), key=lambda x: x.score, reverse=True)[:limit]
            query_used = " | ".join(used_queries) or recognition.name or recognition.category

            await self._repo.mark_success(
                log.id,
                recognition=recognition,
                query_used=query_used,
                items=ranked,
            )
            return PhotoSearchResponse(
                log_id=log.id,
                status="SUCCESS",
                query_used=query_used,
                recognition=recognition,
                total=len(ranked),
                items=ranked,
            )
        except Exception as exc:
            await self._repo.mark_failed(log.id, str(exc))
            raise
