"""Shared handler for incoming MAX Messenger updates (used by both Webhook and Long Polling)."""

from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.gigachat_client import GigaChatClient
from app.services.max_client import MaxBotClient, format_max_reply_text
from app.services.onec_client import OneCClient
from app.services.search_pipeline import ProductSearchPipeline

WELCOME_TEXT = (
    "Здравствуйте! Я бот поиска товаров в 1С:УНФ по фотографии.\n"
    "Отправьте фото товара (или напишите название/артикул), и я найду подходящие позиции с ценой и остатками."
)


def extract_max_message_parts(payload: dict[str, Any]) -> tuple[str | None, str, str | None, str | None]:
    """Return (image_url, text, chat_id, user_id) from a MAX update payload."""
    message = payload.get("message") or {}
    recipient = message.get("recipient") or {}
    sender = message.get("sender") or {}
    body = message.get("body") or {}

    chat_id = recipient.get("chat_id") or payload.get("chat_id")
    user_id = sender.get("user_id") or payload.get("user_id")
    text = str(body.get("text") or "").strip()

    image_url: str | None = None
    for att in body.get("attachments") or []:
        if att.get("type") == "image":
            att_payload = att.get("payload") or {}
            url = att_payload.get("url") or att.get("url")
            if url:
                image_url = str(url)
                break

    return (
        image_url,
        text,
        str(chat_id) if chat_id is not None else None,
        str(user_id) if user_id is not None else None,
    )


async def process_max_update(
    payload: dict[str, Any],
    *,
    session: AsyncSession,
    gigachat: GigaChatClient,
    onec: OneCClient,
    max_client: MaxBotClient,
) -> dict[str, Any]:
    """Process one MAX update (photo search, text search, or /start command)."""
    image_url, text, chat_id, user_id = extract_max_message_parts(payload)

    if image_url:
        image_bytes, mime_type = await max_client.download_attachment(image_url)
        pipeline = ProductSearchPipeline(gigachat=gigachat, onec=onec, session=session)
        search_res = await pipeline.search_by_photo(
            image_bytes=image_bytes,
            filename="max_photo.jpg",
            mime_type=mime_type.split(";")[0].strip(),
            limit=5,
            include_image=False,
            source="max",
            external_user_id=user_id,
            external_chat_id=chat_id,
        )
        reply_text = format_max_reply_text(search_res.recognition, search_res.items)
        send_result = {"skipped": True}
        if chat_id and max_client.is_configured:
            send_result = await max_client.send_message(chat_id=chat_id, text=reply_text)
        return {
            "status": "ok",
            "mode": "photo",
            "log_id": search_res.log_id,
            "total": search_res.total,
            "reply_text": reply_text,
            "max_send": send_result,
        }

    if text in {"/start", "/help"} or payload.get("update_type") == "bot_started":
        send_result = {"skipped": True}
        if chat_id and max_client.is_configured:
            send_result = await max_client.send_message(chat_id=chat_id, text=WELCOME_TEXT)
        return {"status": "ok", "mode": "welcome", "reply_text": WELCOME_TEXT, "max_send": send_result}

    if text:
        res = await onec.search(q=text, limit=5, include_image=False)
        if not res.items:
            reply_text = f"По запросу «{text}» в 1С:УНФ ничего не найдено."
        else:
            lines = [f"Результаты поиска по запросу «{text}» ({res.total}):"]
            for idx, item in enumerate(res.items, start=1):
                lines.append(
                    f"{idx}. {item.name}\n"
                    f"   Артикул: {item.article or '—'} | Цена: {item.price:.0f} {item.currency} | Остаток: {item.stock:g} {item.unit}"
                )
            reply_text = "\n".join(lines)
        send_result = {"skipped": True}
        if chat_id and max_client.is_configured:
            send_result = await max_client.send_message(chat_id=chat_id, text=reply_text)
        return {"status": "ok", "mode": "text", "total": res.total, "reply_text": reply_text, "max_send": send_result}

    return {"status": "ignored", "reason": "no_supported_content"}
