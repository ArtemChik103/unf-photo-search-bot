"""Shared handler for incoming MAX Messenger updates (used by both Webhook and Long Polling)."""

import base64
import logging
from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, UnrecognizedImageError
from app.db.repository import UserRepository
from app.schemas.catalog import ProductCard
from app.services.max_client import (
    MAX_MEDIA_ATTACHMENTS,
    MaxBotClient,
    format_max_reply_text,
    format_max_text_search_reply,
)
from app.services.onec_client import OneCClient
from app.services.search_pipeline import ProductSearchPipeline
from app.services.vision_provider import BaseVisionProvider

logger = logging.getLogger(__name__)

WELCOME_TEXT = (
    "Здравствуйте! Я бот поиска товаров в 1С:УНФ по фотографии.\n"
    "Отправьте фото товара (или напишите название/артикул), и я найду подходящие позиции с ценой и остатками."
)

UNSUPPORTED_ATTACHMENT_TEXT = (
    "Я умею искать товары только по фотографии (изображению) или по текстовому названию / артикулу.\n"
    "Отправьте фото товара при хорошем освещении или введите запрос текстом."
)


def extract_max_user_info(payload: dict[str, Any]) -> dict[str, str | None]:
    """Extract MAX user profile fields from message.sender or top-level user object."""
    message = payload.get("message") or {}
    sender = message.get("sender") or payload.get("user") or {}
    raw_uid = sender.get("user_id") or payload.get("user_id")
    return {
        "max_user_id": str(raw_uid) if raw_uid is not None else None,
        "username": str(sender["username"]).strip() if sender.get("username") else None,
        "first_name": str(sender["first_name"]).strip() if sender.get("first_name") else None,
        "last_name": str(sender["last_name"]).strip() if sender.get("last_name") else None,
    }


def extract_max_message_parts(payload: dict[str, Any]) -> tuple[str | None, str, str | None, str | None, list[str]]:
    """Return (image_url, text, chat_id, user_id, attachment_types) from a MAX update payload."""
    message = payload.get("message") or {}
    recipient = message.get("recipient") or {}
    sender = message.get("sender") or payload.get("user") or {}
    body = message.get("body") or {}

    chat_id = recipient.get("chat_id") or payload.get("chat_id")
    user_id = sender.get("user_id") or payload.get("user_id")
    text = str(body.get("text") or "").strip()

    image_url: str | None = None
    attachment_types: list[str] = []
    for att in body.get("attachments") or []:
        att_type = str(att.get("type") or "").strip()
        if att_type:
            attachment_types.append(att_type)
        if att_type == "image" and image_url is None:
            att_payload = att.get("payload") or {}
            url = att_payload.get("url") or att.get("url")
            if url:
                image_url = str(url)

    return (
        image_url,
        text,
        str(chat_id) if chat_id is not None else None,
        str(user_id) if user_id is not None else None,
        attachment_types,
    )


async def _prepare_product_attachments(
    items: list[ProductCard],
    *,
    onec: OneCClient,
    max_client: MaxBotClient,
    max_images: int = 3,
) -> list[dict[str, Any]]:
    """Fetch product images from 1C and upload them to MAX to attach to the reply message."""
    if not items or not max_client.is_configured:
        return []

    cap = max(1, min(max_images, MAX_MEDIA_ATTACHMENTS))
    attachments: list[dict[str, Any]] = []
    for item in items:
        if len(attachments) >= cap:
            break
        if not item.has_image and not item.image_base64:
            continue
        try:
            if item.image_base64:
                img_bytes = base64.b64decode(item.image_base64)
                ext = (item.image_ext or "png").lstrip(".")
                media_type = f"image/{'jpeg' if ext in {'jpg', 'jpeg'} else ext}"
            else:
                img_bytes, media_type = await onec.get_item_image(item.id)
                ext = media_type.split("/")[-1].split(";")[0].strip() or "png"
            if not img_bytes:
                continue
            token = await max_client.upload_image(
                img_bytes,
                filename=f"{item.article or item.id}.{ext}",
                mime_type=media_type,
            )
            attachments.append({"type": "image", "payload": {"token": token}})
        except Exception as exc:
            logger.warning("Skipping MAX image attachment for 1C item %s: %s", item.id, exc)
    return attachments


async def _safe_send(
    max_client: MaxBotClient,
    chat_id: str | None,
    text: str,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not (chat_id and max_client.is_configured):
        return {"skipped": True}
    try:
        return await max_client.send_message(chat_id=chat_id, text=text, attachments=attachments or None)
    except AppError as exc:
        logger.warning("Failed to deliver message to MAX chat %s: %s", chat_id, exc.message)
        return {"ok": False, "error": exc.code, "detail": exc.message}


async def process_max_update(
    payload: dict[str, Any],
    *,
    session: AsyncSession,
    onec: OneCClient,
    max_client: MaxBotClient,
    vision_provider: BaseVisionProvider | Any | None = None,
    gigachat: Any | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Process one MAX update (photo search, text search, /start, or edge-case hints)."""
    provider = vision_provider or gigachat
    image_url, text, chat_id, user_id, attachment_types = extract_max_message_parts(payload)

    db_user_id: int | None = None
    user_info = extract_max_user_info(payload)
    if user_info["max_user_id"]:
        try:
            user = await UserRepository(session).upsert_max_user(
                max_user_id=user_info["max_user_id"],
                username=user_info["username"],
                first_name=user_info["first_name"],
                last_name=user_info["last_name"],
            )
            db_user_id = user.id
        except Exception as exc:
            logger.warning("Failed to upsert MAX user %s: %s", user_info["max_user_id"], exc)

    if image_url:
        if provider is None:
            raise ValueError("vision_provider or gigachat must be provided for photo updates")
        try:
            image_bytes, mime_type = await max_client.download_attachment(image_url)
            pipeline = ProductSearchPipeline(
                vision_provider=provider,
                onec=onec,
                session=session,
                settings=settings,
            )
            search_res = await pipeline.search_by_photo(
                image_bytes=image_bytes,
                filename="max_photo.jpg",
                mime_type=mime_type.split(";")[0].strip() or "image/jpeg",
                limit=5,
                include_image=False,
                source="max",
                external_user_id=user_id,
                external_chat_id=chat_id,
                user_id=db_user_id,
            )
            reply_text = format_max_reply_text(search_res.recognition, search_res.items)
            attachments = await _prepare_product_attachments(
                search_res.items,
                onec=onec,
                max_client=max_client,
                max_images=3,
            )
            send_result = await _safe_send(max_client, chat_id, reply_text, attachments=attachments)
            return {
                "status": "ok",
                "mode": "photo",
                "log_id": search_res.log_id,
                "total": search_res.total,
                "vision_provider": search_res.vision_provider,
                "attachments_count": len(attachments),
                "reply_text": reply_text,
                "max_send": send_result,
            }
        except UnrecognizedImageError as exc:
            reply_text = f"⚠️ {exc.message}"
            send_result = await _safe_send(max_client, chat_id, reply_text)
            return {
                "status": "unrecognized",
                "mode": "photo",
                "error_code": exc.code,
                "reply_text": reply_text,
                "max_send": send_result,
            }
        except AppError as exc:
            logger.warning("Handled error during MAX photo search: %s", exc.message)
            reply_text = (
                "Не удалось обработать фотографию из-за временного сбоя сервиса распознавания или 1С:УНФ.\n"
                "Повторите попытку чуть позже или отправьте название / артикул товара текстом."
            )
            send_result = await _safe_send(max_client, chat_id, reply_text)
            return {
                "status": "error",
                "mode": "photo",
                "error_code": exc.code,
                "reply_text": reply_text,
                "max_send": send_result,
            }

    if text in {"/start", "/help"} or payload.get("update_type") == "bot_started":
        send_result = await _safe_send(max_client, chat_id, WELCOME_TEXT)
        return {"status": "ok", "mode": "welcome", "reply_text": WELCOME_TEXT, "max_send": send_result}

    if text:
        try:
            res = await onec.search(q=text, limit=5, include_image=False)
            reply_text = format_max_text_search_reply(text, res.items)
            attachments = await _prepare_product_attachments(
                res.items,
                onec=onec,
                max_client=max_client,
                max_images=3,
            )
            send_result = await _safe_send(max_client, chat_id, reply_text, attachments=attachments)
            return {
                "status": "ok",
                "mode": "text",
                "total": res.total,
                "attachments_count": len(attachments),
                "reply_text": reply_text,
                "max_send": send_result,
            }
        except AppError as exc:
            logger.warning("Handled error during MAX text search: %s", exc.message)
            reply_text = "Сервис каталога 1С:УНФ временно недоступен. Попробуйте повторить запрос позже."
            send_result = await _safe_send(max_client, chat_id, reply_text)
            return {
                "status": "error",
                "mode": "text",
                "error_code": exc.code,
                "reply_text": reply_text,
                "max_send": send_result,
            }

    if attachment_types:
        send_result = await _safe_send(max_client, chat_id, UNSUPPORTED_ATTACHMENT_TEXT)
        return {
            "status": "unsupported_attachment",
            "attachment_types": attachment_types,
            "reply_text": UNSUPPORTED_ATTACHMENT_TEXT,
            "max_send": send_result,
        }

    return {"status": "ignored", "reason": "no_supported_content"}
