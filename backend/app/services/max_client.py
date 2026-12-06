import asyncio
from typing import Any
import httpx

from app.core.config import Settings
from app.core.errors import AppError
from app.schemas.catalog import ProductCard, RecognizedProduct

MAX_TEXT_LENGTH = 4000


def format_max_reply_text(recognition: RecognizedProduct, items: list[ProductCard]) -> str:
    """Build a concise user-facing response for MAX chat (plain lines without Markdown lists)."""
    lines: list[str] = []
    if recognition.name or recognition.category:
        lines.append(f"Распознано: {recognition.name or recognition.category}")
    if recognition.article:
        lines.append(f"Артикул (с фото): {recognition.article}")
    if recognition.color:
        lines.append(f"Цвет: {recognition.color}")

    if not items:
        lines.append("")
        lines.append("Подходящих товаров в 1С:УНФ не найдено.")
        return "\n".join(lines).strip()[:MAX_TEXT_LENGTH]

    lines.append("")
    lines.append(f"Найдено в 1С:УНФ ({len(items)}):")
    for idx, item in enumerate(items, start=1):
        lines.append(
            f"{idx}) {item.name}\n"
            f"Артикул: {item.article or '—'} | Категория: {item.category or '—'}\n"
            f"Цена: {item.price:.0f} {item.currency} | Остаток: {item.stock:g} {item.unit}"
        )
    return "\n".join(lines).strip()[:MAX_TEXT_LENGTH]


class MaxBotClient:
    """Async client for MAX Messenger Bot API (https://platform-api2.max.ru)."""

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._external_client = http_client

    @property
    def is_configured(self) -> bool:
        return bool(self._settings.max_bot_token)

    def _get_client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        verify: str | bool = self._settings.max_root_ca_path.strip() or True
        return httpx.AsyncClient(timeout=20.0, verify=verify)

    async def download_attachment(self, url: str) -> tuple[bytes, str]:
        close_client = self._external_client is None
        client = self._get_client()
        headers = {}
        if self._settings.max_bot_token:
            headers["Authorization"] = self._settings.max_bot_token
        try:
            resp = await client.get(url, headers=headers, follow_redirects=True)
            if resp.status_code != 200:
                raise AppError(
                    f"Failed to download MAX attachment ({resp.status_code})",
                    code="max_download_error",
                    status_code=502,
                )
            return resp.content, resp.headers.get("content-type", "image/jpeg")
        except httpx.HTTPError as exc:
            raise AppError(f"MAX attachment download error: {exc}", code="max_download_error", status_code=502) from exc
        finally:
            if close_client:
                await client.aclose()

    async def upload_image(
        self,
        image_bytes: bytes,
        filename: str = "product.png",
        mime_type: str = "image/png",
    ) -> str:
        """Upload an image via MAX two-step upload flow (`POST /uploads?type=image`)."""
        if not self.is_configured:
            raise AppError("MAX_BOT_TOKEN is not set", code="max_not_configured", status_code=500)

        close_client = self._external_client is None
        client = self._get_client()
        try:
            init_resp = await client.post(
                f"{self._settings.max_api_base_url.rstrip('/')}/uploads",
                params={"type": "image"},
                headers={"Authorization": self._settings.max_bot_token},
            )
            if init_resp.status_code >= 400:
                raise AppError(
                    f"MAX /uploads init failed ({init_resp.status_code}): {init_resp.text[:300]}",
                    code="max_upload_error",
                    status_code=502,
                )
            init_data = init_resp.json()
            upload_url = init_data.get("url")
            if not upload_url:
                raise AppError("MAX /uploads response missing url", code="max_upload_error", status_code=502)

            up_resp = await client.post(
                upload_url,
                files={"data": (filename, image_bytes, mime_type)},
            )
            if up_resp.status_code >= 400:
                raise AppError(
                    f"MAX binary upload failed ({up_resp.status_code}): {up_resp.text[:300]}",
                    code="max_upload_error",
                    status_code=502,
                )
            token = up_resp.json().get("token") or init_data.get("token")
            if not token:
                raise AppError("MAX upload response missing token", code="max_upload_error", status_code=502)
            return str(token)
        except httpx.HTTPError as exc:
            raise AppError(f"MAX upload network error: {exc}", code="max_upload_error", status_code=502) from exc
        finally:
            if close_client:
                await client.aclose()

    async def get_updates(self, marker: int | None = None, timeout: int = 30) -> dict[str, Any]:
        if not self.is_configured:
            return {"updates": [], "marker": marker}

        safe_timeout = max(0, min(int(timeout), 90))
        close_client = self._external_client is None
        client = self._get_client()
        params: dict[str, Any] = {"timeout": safe_timeout, "limit": 100}
        if marker is not None:
            params["marker"] = marker
        try:
            resp = await client.get(
                f"{self._settings.max_api_base_url.rstrip('/')}/updates",
                params=params,
                headers={"Authorization": self._settings.max_bot_token},
                timeout=float(safe_timeout) + 10.0,
            )
            if resp.status_code >= 400:
                raise AppError(
                    f"MAX get_updates failed ({resp.status_code}): {resp.text[:300]}",
                    code="max_updates_error",
                    status_code=502,
                )
            return resp.json()
        except httpx.HTTPError as exc:
            raise AppError(f"MAX get_updates network error: {exc}", code="max_updates_error", status_code=502) from exc
        finally:
            if close_client:
                await client.aclose()

    async def send_message(
        self,
        chat_id: str | int,
        text: str,
        attachments: list[dict[str, Any]] | None = None,
        text_format: str | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured:
            return {"skipped": True, "reason": "MAX_BOT_TOKEN is not set"}

        close_client = self._external_client is None
        client = self._get_client()
        payload: dict[str, Any] = {"text": text[:MAX_TEXT_LENGTH]}
        if attachments:
            payload["attachments"] = attachments
        if text_format:
            payload["format"] = text_format

        try:
            for attempt in range(4):
                resp = await client.post(
                    f"{self._settings.max_api_base_url.rstrip('/')}/messages",
                    params={"chat_id": str(chat_id)},
                    headers={"Authorization": self._settings.max_bot_token},
                    json=payload,
                )
                if resp.status_code == 400 and "attachment.not.ready" in resp.text and attempt < 3:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                if resp.status_code >= 400:
                    raise AppError(
                        f"MAX send_message failed ({resp.status_code}): {resp.text[:300]}",
                        code="max_send_error",
                        status_code=502,
                    )
                return resp.json() if resp.content else {"ok": True}
            raise AppError("MAX send_message failed: attachment.not.ready", code="max_send_error", status_code=502)
        except httpx.HTTPError as exc:
            raise AppError(f"MAX API network error: {exc}", code="max_send_error", status_code=502) from exc
        finally:
            if close_client:
                await client.aclose()
