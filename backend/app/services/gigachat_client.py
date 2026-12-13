import asyncio
import base64
from io import BytesIO
import json
import re
import time
import uuid
import httpx
from PIL import Image, UnidentifiedImageError

from app.core.config import Settings
from app.core.errors import GigaChatError
from app.schemas.catalog import RecognizedProduct
from app.services.vision_provider import BaseVisionProvider

VISION_PROMPT = """Ты ассистент магазина и склада. Внимательно изучи изображение товара и верни ТОЛЬКО валидный JSON (без пояснений и markdown) со следующими полями:
{
  "category": "категория товара на русском",
  "name": "предполагаемое наименование и модель товара",
  "color": "основной цвет товара на русском",
  "characteristics": ["характеристика 1", "характеристика 2"],
  "article": "артикул или код модели с упаковки/этикетки, если виден, иначе пустая строка",
  "packaging_text": "весь читаемый текст, надписи и бренды с товара или упаковки",
  "search_queries": ["короткий запрос 1", "короткий запрос 2", "короткий запрос 3"]
}"""


def _normalize_image_for_gigachat(
    image_bytes: bytes,
    filename: str,
    mime_type: str,
) -> tuple[bytes, str, str]:
    """Convert unsupported formats (e.g. WEBP from MAX CDN) to PNG for GigaChat /files."""
    try:
        with Image.open(BytesIO(image_bytes)) as img:
            fmt = (img.format or "").upper()
            if fmt == "JPEG":
                stem = filename.rsplit(".", 1)[0] or "product"
                return image_bytes, f"{stem}.jpg", "image/jpeg"
            if fmt == "PNG":
                stem = filename.rsplit(".", 1)[0] or "product"
                return image_bytes, f"{stem}.png", "image/png"
            buf = BytesIO()
            converted = img.convert("RGBA" if img.mode in {"RGBA", "LA", "P"} else "RGB")
            converted.save(buf, format="PNG")
            stem = filename.rsplit(".", 1)[0] or "product"
            return buf.getvalue(), f"{stem}.png", "image/png"
    except (UnidentifiedImageError, OSError):
        return image_bytes, filename, mime_type


def _extract_json_object(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


class GigaChatClient(BaseVisionProvider):
    """Async client for Sber GigaChat OAuth 2.0 + Vision API."""

    provider_name = "gigachat"

    def __init__(self, settings: Settings, http_client: httpx.AsyncClient | None = None) -> None:
        self._settings = settings
        self._external_client = http_client
        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._lock = asyncio.Lock()

    def _build_auth_header(self) -> str:
        if self._settings.gigachat_auth_key:
            return f"Basic {self._settings.gigachat_auth_key.strip()}"
        if self._settings.gigachat_client_id and self._settings.gigachat_client_secret:
            raw = f"{self._settings.gigachat_client_id}:{self._settings.gigachat_client_secret}".encode("utf-8")
            return f"Basic {base64.b64encode(raw).decode('ascii')}"
        raise GigaChatError("GigaChat credentials are not configured", code="gigachat_not_configured", status_code=500)

    def _get_client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        return httpx.AsyncClient(
            verify=self._settings.gigachat_verify_ssl,
            timeout=self._settings.gigachat_timeout_seconds,
        )

    async def _fetch_token(self, force_refresh: bool = False) -> str:
        async with self._lock:
            if not force_refresh and self._token and time.time() < self._token_expires_at - 30:
                return self._token

            headers = {
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "RqUID": str(uuid.uuid4()),
                "Authorization": self._build_auth_header(),
            }
            data = {"scope": self._settings.gigachat_scope}

            close_client = self._external_client is None
            client = self._get_client()
            try:
                resp = await client.post(self._settings.gigachat_oauth_url, headers=headers, data=data)
            except httpx.HTTPError as exc:
                raise GigaChatError(f"GigaChat OAuth connection error: {exc}") from exc
            finally:
                if close_client:
                    await client.aclose()

            if resp.status_code != 200:
                raise GigaChatError(f"GigaChat OAuth failed ({resp.status_code}): {resp.text[:300]}")

            payload = resp.json()
            token = payload.get("access_token")
            if not token:
                raise GigaChatError("GigaChat OAuth response missing access_token")

            expires_at_ms = payload.get("expires_at")
            self._token = token
            self._token_expires_at = (expires_at_ms / 1000.0) if expires_at_ms else (time.time() + 1500)
            return token

    async def _upload_file(self, client: httpx.AsyncClient, token: str, image_bytes: bytes, filename: str, mime_type: str) -> str:
        resp = await client.post(
            f"{self._settings.gigachat_api_url}/files",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (filename, image_bytes, mime_type)},
            data={"purpose": "general"},
        )
        if resp.status_code == 401:
            raise PermissionError("token_expired")
        if resp.status_code != 200:
            raise GigaChatError(f"GigaChat file upload failed ({resp.status_code}): {resp.text[:300]}")
        file_id = resp.json().get("id")
        if not file_id:
            raise GigaChatError("GigaChat file upload response missing id")
        return file_id

    async def recognize_product(
        self,
        image_bytes: bytes,
        filename: str = "product.png",
        mime_type: str = "image/png",
    ) -> RecognizedProduct:
        """Upload image to GigaChat and parse structured product attributes JSON."""
        if not image_bytes:
            raise GigaChatError("Empty image payload", code="empty_image", status_code=400)

        upload_bytes, upload_name, upload_mime = _normalize_image_for_gigachat(
            image_bytes, filename, mime_type
        )

        close_client = self._external_client is None
        client = self._get_client()
        max_attempts = max(1, int(self._settings.vision_retry_attempts))
        last_error: Exception | None = None
        chat_resp: httpx.Response | None = None
        try:
            for retry_idx in range(max_attempts):
                try:
                    for attempt in range(2):
                        token = await self._fetch_token(force_refresh=(attempt > 0 or retry_idx > 0))
                        try:
                            file_id = await self._upload_file(
                                client, token, upload_bytes, upload_name, upload_mime
                            )
                            chat_resp = await client.post(
                                f"{self._settings.gigachat_api_url}/chat/completions",
                                headers={
                                    "Authorization": f"Bearer {token}",
                                    "Content-Type": "application/json",
                                },
                                json={
                                    "model": self._settings.gigachat_model,
                                    "messages": [
                                        {
                                            "role": "user",
                                            "content": VISION_PROMPT,
                                            "attachments": [file_id],
                                        }
                                    ],
                                    "temperature": 0.1,
                                    "max_tokens": 512,
                                },
                            )
                            if chat_resp.status_code == 401 and attempt == 0:
                                continue
                            if chat_resp.status_code in {429, 500, 502, 503, 504}:
                                raise GigaChatError(
                                    f"GigaChat temporary error ({chat_resp.status_code}): {chat_resp.text[:300]}"
                                )
                            if chat_resp.status_code != 200:
                                raise GigaChatError(
                                    f"GigaChat chat completion failed ({chat_resp.status_code}): {chat_resp.text[:300]}"
                                )
                            break
                        except PermissionError:
                            if attempt == 0:
                                continue
                            raise GigaChatError("GigaChat authentication failed after token refresh")
                    break
                except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                    last_error = exc
                    if retry_idx + 1 < max_attempts:
                        await asyncio.sleep(0.4 * (retry_idx + 1))
                        continue
                    raise GigaChatError(f"GigaChat API network error: {exc}") from exc
                except GigaChatError as exc:
                    last_error = exc
                    if retry_idx + 1 < max_attempts and any(
                        code_str in exc.message for code_str in ("(429)", "(500)", "(502)", "(503)", "(504)", "OAuth connection error")
                    ):
                        await asyncio.sleep(0.4 * (retry_idx + 1))
                        continue
                    raise
        except httpx.HTTPError as exc:
            raise GigaChatError(f"GigaChat API network error: {exc}") from exc
        finally:
            if close_client:
                await client.aclose()

        if chat_resp is None:
            raise GigaChatError(f"GigaChat did not return a response: {last_error}")

        content = (
            chat_resp.json()
            .get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        if not content:
            raise GigaChatError("GigaChat returned an empty completion")

        try:
            parsed = _extract_json_object(content)
        except Exception:
            return RecognizedProduct(
                name=content[:120],
                packaging_text=content[:500],
                search_queries=[content[:80]],
                raw_response=content,
                provider=self.provider_name,
            )

        chars = parsed.get("characteristics") or []
        if isinstance(chars, str):
            chars = [c.strip() for c in chars.split(",") if c.strip()]
        queries = parsed.get("search_queries") or []
        if isinstance(queries, str):
            queries = [q.strip() for q in queries.split(",") if q.strip()]

        return RecognizedProduct(
            category=str(parsed.get("category") or "").strip(),
            name=str(parsed.get("name") or "").strip(),
            color=str(parsed.get("color") or "").strip(),
            characteristics=[str(c).strip() for c in chars if str(c).strip()],
            article=str(parsed.get("article") or "").strip(),
            packaging_text=str(parsed.get("packaging_text") or "").strip(),
            search_queries=[str(q).strip() for q in queries if str(q).strip()],
            raw_response=content,
            provider=self.provider_name,
        )
