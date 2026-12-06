import hmac
from pathlib import Path
from typing import Any
from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import ValidationBadRequestError
from app.db.repository import SearchRepository
from app.db.session import get_db_session
from app.schemas.catalog import (
    HealthResponse,
    PhotoSearchResponse,
    ProductCard,
    SearchLogRead,
    SearchResultLogItem,
    TextSearchResponse,
)
from app.services.gigachat_client import GigaChatClient
from app.services.max_client import MaxBotClient
from app.services.max_handler import process_max_update
from app.services.onec_client import OneCClient
from app.services.search_pipeline import ProductSearchPipeline
from app.services.vision_provider import BaseVisionProvider, EasyOCRVisionProvider, FallbackVisionProvider

router = APIRouter()

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
STATIC_INDEX = Path(__file__).resolve().parent.parent / "static" / "index.html"


def get_onec_client(settings: Settings = Depends(get_settings)) -> OneCClient:
    return OneCClient(settings)


def get_gigachat_client(settings: Settings = Depends(get_settings)) -> GigaChatClient:
    return GigaChatClient(settings)


def get_easyocr_provider(settings: Settings = Depends(get_settings)) -> EasyOCRVisionProvider:
    return EasyOCRVisionProvider(settings)


def get_vision_provider(
    settings: Settings = Depends(get_settings),
    gigachat: GigaChatClient = Depends(get_gigachat_client),
    easyocr: EasyOCRVisionProvider = Depends(get_easyocr_provider),
) -> BaseVisionProvider:
    return FallbackVisionProvider(
        primary=gigachat,
        fallback=easyocr,
        fallback_enabled=settings.vision_fallback_enabled,
    )


def get_max_client(settings: Settings = Depends(get_settings)) -> MaxBotClient:
    return MaxBotClient(settings)


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def demo_ui() -> HTMLResponse:
    return HTMLResponse(content=STATIC_INDEX.read_text(encoding="utf-8"))


@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check(
    session: AsyncSession = Depends(get_db_session),
    onec: OneCClient = Depends(get_onec_client),
) -> HealthResponse:
    db_status = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"error: {exc}"

    try:
        onec_ping = await onec.ping()
    except Exception as exc:
        onec_ping = {"status": "error", "detail": str(exc)}

    overall = "ok" if db_status == "ok" and onec_ping.get("status") == "ok" else "degraded"
    return HealthResponse(status=overall, database=db_status, onec_service=onec_ping)


@router.post("/api/v1/search/photo", response_model=PhotoSearchResponse, tags=["Search"])
async def search_by_photo(
    file: UploadFile = File(...),
    limit: int = Form(5),
    include_image: bool = Form(True),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
    vision_provider: BaseVisionProvider = Depends(get_vision_provider),
    onec: OneCClient = Depends(get_onec_client),
) -> PhotoSearchResponse:
    content_type = (file.content_type or "image/png").split(";")[0].strip().lower()
    if content_type not in ALLOWED_IMAGE_TYPES and not (file.filename or "").lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        raise ValidationBadRequestError(f"Unsupported file type: {content_type}", code="unsupported_media_type")

    image_bytes = await file.read()
    if not image_bytes:
        raise ValidationBadRequestError("Uploaded image file is empty", code="empty_file")

    pipeline = ProductSearchPipeline(
        vision_provider=vision_provider,
        onec=onec,
        session=session,
        settings=settings,
    )
    return await pipeline.search_by_photo(
        image_bytes=image_bytes,
        filename=file.filename or "upload.png",
        mime_type=content_type if content_type in ALLOWED_IMAGE_TYPES else "image/png",
        limit=max(1, min(limit, 20)),
        include_image=include_image,
        source="api",
    )


@router.get("/api/v1/search/text", response_model=TextSearchResponse, tags=["Search"])
async def search_by_text(
    q: str = Query("", description="Text query or article"),
    category: str = Query("", description="Category filter"),
    limit: int = Query(5, ge=1, le=20),
    include_image: bool = Query(True),
    onec: OneCClient = Depends(get_onec_client),
) -> TextSearchResponse:
    return await onec.search(q=q, category=category, limit=limit, include_image=include_image)


@router.get("/api/v1/items/{item_id}", response_model=ProductCard, tags=["Catalog"])
async def get_item(
    item_id: str,
    include_image: bool = Query(True),
    onec: OneCClient = Depends(get_onec_client),
) -> ProductCard:
    return await onec.get_item(item_id=item_id, include_image=include_image)


@router.get("/api/v1/items/{item_id}/image", tags=["Catalog"])
async def get_item_image(
    item_id: str,
    onec: OneCClient = Depends(get_onec_client),
) -> Response:
    content, media_type = await onec.get_item_image(item_id=item_id)
    return Response(content=content, media_type=media_type)


@router.get("/api/v1/logs", response_model=list[SearchLogRead], tags=["Audit"])
async def list_search_logs(
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_db_session),
) -> list[SearchLogRead]:
    repo = SearchRepository(session)
    logs = await repo.list_recent_logs(limit=limit)
    return [
        SearchLogRead(
            id=log.id,
            user_id=log.user_id,
            source=log.source,
            external_user_id=log.external_user_id,
            external_chat_id=log.external_chat_id,
            status=log.status,
            image_filename=log.image_filename,
            image_hash=log.image_hash,
            vision_provider=log.vision_provider,
            raw_ocr_text=log.raw_ocr_text,
            query_used=log.query_used,
            error_message=log.error_message,
            execution_time_ms=log.execution_time_ms,
            total_found=log.total_found,
            created_at=log.created_at,
            results=[
                SearchResultLogItem(
                    onec_item_id=r.onec_item_id,
                    article=r.article,
                    name=r.name,
                    category=r.category,
                    price=r.price,
                    currency=r.currency,
                    stock=r.stock,
                    score=r.score,
                    rank=r.rank,
                )
                for r in log.results
            ],
        )
        for log in logs
    ]


@router.post("/api/v1/webhook/max", tags=["MAX Webhook"])
async def max_webhook(
    request: Request,
    x_max_bot_api_secret: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    session: AsyncSession = Depends(get_db_session),
    vision_provider: BaseVisionProvider = Depends(get_vision_provider),
    onec: OneCClient = Depends(get_onec_client),
    max_client: MaxBotClient = Depends(get_max_client),
) -> dict[str, Any]:
    if settings.max_webhook_secret and (
        not x_max_bot_api_secret
        or not hmac.compare_digest(x_max_bot_api_secret, settings.max_webhook_secret)
    ):
        raise ValidationBadRequestError("Invalid webhook secret", code="invalid_webhook_secret")

    payload = await request.json()
    return await process_max_update(
        payload,
        session=session,
        vision_provider=vision_provider,
        onec=onec,
        max_client=max_client,
        settings=settings,
    )
