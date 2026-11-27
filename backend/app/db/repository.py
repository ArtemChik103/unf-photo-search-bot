from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import SearchLog, SearchResult
from app.schemas.catalog import ProductCard, RecognizedProduct


class SearchRepository:
    """Async repository for persisting search logs and matched 1C items."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_pending_log(
        self,
        *,
        source: str,
        image_filename: str | None = None,
        external_user_id: str | None = None,
        external_chat_id: str | None = None,
    ) -> SearchLog:
        log = SearchLog(
            source=source,
            status="PENDING",
            image_filename=image_filename,
            external_user_id=external_user_id,
            external_chat_id=external_chat_id,
        )
        self._session.add(log)
        await self._session.commit()
        await self._session.refresh(log)
        return log

    async def mark_success(
        self,
        log_id: int,
        *,
        recognition: RecognizedProduct,
        query_used: str,
        items: list[ProductCard],
    ) -> SearchLog:
        log = await self._session.get(SearchLog, log_id)
        if log is None:
            raise ValueError(f"SearchLog {log_id} not found")

        log.status = "SUCCESS"
        log.recognized_json = recognition.model_dump_json()
        log.query_used = query_used[:512]
        log.total_found = len(items)

        for rank, item in enumerate(items, start=1):
            self._session.add(
                SearchResult(
                    search_log_id=log.id,
                    onec_item_id=item.id,
                    article=item.article,
                    name=item.name,
                    category=item.category,
                    price=item.price,
                    currency=item.currency,
                    stock=item.stock,
                    score=item.score,
                    rank=rank,
                )
            )
        await self._session.commit()
        await self._session.refresh(log)
        return log

    async def mark_failed(self, log_id: int, error_message: str) -> None:
        log = await self._session.get(SearchLog, log_id)
        if log is None:
            return
        log.status = "FAILED"
        log.error_message = error_message[:2000]
        await self._session.commit()

    async def list_recent_logs(self, limit: int = 20) -> list[SearchLog]:
        stmt = (
            select(SearchLog)
            .options(selectinload(SearchLog.results))
            .order_by(SearchLog.id.desc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
