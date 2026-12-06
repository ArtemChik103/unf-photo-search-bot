from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import SearchLog, SearchResult, User
from app.schemas.catalog import ProductCard, RecognizedProduct


class UserRepository:
    """Async repository for managing MAX user profiles."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_max_user_id(self, max_user_id: str) -> User | None:
        stmt = select(User).where(User.max_user_id == str(max_user_id))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def upsert_max_user(
        self,
        *,
        max_user_id: str,
        username: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> User:
        uid = str(max_user_id).strip()
        user = await self.get_by_max_user_id(uid)
        if user is None:
            user = User(
                max_user_id=uid,
                username=username,
                first_name=first_name,
                last_name=last_name,
            )
            self._session.add(user)
        else:
            if username is not None:
                user.username = username
            if first_name is not None:
                user.first_name = first_name
            if last_name is not None:
                user.last_name = last_name
        await self._session.commit()
        await self._session.refresh(user)
        return user


class SearchRepository:
    """Async repository for persisting search logs and matched 1C items."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_pending_log(
        self,
        *,
        source: str,
        image_filename: str | None = None,
        image_hash: str | None = None,
        external_user_id: str | None = None,
        external_chat_id: str | None = None,
        user_id: int | None = None,
    ) -> SearchLog:
        log = SearchLog(
            user_id=user_id,
            source=source,
            status="PENDING",
            image_filename=image_filename,
            image_hash=image_hash,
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
        execution_time_ms: int | None = None,
        raw_ocr_text: str | None = None,
        vision_provider: str | None = None,
    ) -> SearchLog:
        log = await self._session.get(SearchLog, log_id)
        if log is None:
            raise ValueError(f"SearchLog {log_id} not found")

        log.status = "SUCCESS"
        log.recognized_json = recognition.model_dump_json()
        log.query_used = query_used[:512]
        log.total_found = len(items)
        log.execution_time_ms = execution_time_ms
        log.raw_ocr_text = (raw_ocr_text if raw_ocr_text is not None else recognition.raw_ocr_text) or None
        log.vision_provider = (vision_provider or recognition.provider or None)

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

    async def mark_failed(
        self,
        log_id: int,
        error_message: str,
        *,
        execution_time_ms: int | None = None,
        raw_ocr_text: str | None = None,
        vision_provider: str | None = None,
    ) -> None:
        log = await self._session.get(SearchLog, log_id)
        if log is None:
            return
        log.status = "FAILED"
        log.error_message = error_message[:2000]
        if execution_time_ms is not None:
            log.execution_time_ms = execution_time_ms
        if raw_ocr_text:
            log.raw_ocr_text = raw_ocr_text
        if vision_provider:
            log.vision_provider = vision_provider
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
