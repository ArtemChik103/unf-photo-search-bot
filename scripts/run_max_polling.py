"""Standalone Long Polling runner for MAX Messenger Bot API (no public HTTPS webhook required)."""

import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.core.config import get_settings
from app.db.session import AsyncSessionLocal
from app.services.gigachat_client import GigaChatClient
from app.services.max_client import MaxBotClient
from app.services.max_handler import process_max_update
from app.services.onec_client import OneCClient
from app.services.vision_provider import EasyOCRVisionProvider, FallbackVisionProvider

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("max_polling")


async def run_polling() -> None:
    settings = get_settings()
    max_client = MaxBotClient(settings)
    if not max_client.is_configured:
        raise RuntimeError("MAX_BOT_TOKEN is not set in .env")

    vision_provider = FallbackVisionProvider(
        primary=GigaChatClient(settings),
        fallback=EasyOCRVisionProvider(settings),
        fallback_enabled=settings.vision_fallback_enabled,
    )
    onec = OneCClient(settings)
    me = await max_client.get_me()
    marker: int | None = None
    logger.info("Connected MAX Bot @%s (user_id=%s). Starting long polling...", me.get("username"), me.get("user_id"))

    while True:
        try:
            data = await max_client.get_updates(marker=marker, timeout=settings.max_poll_timeout_seconds)
            if "marker" in data and data["marker"] is not None:
                marker = int(data["marker"])
            for upd in data.get("updates") or []:
                async with AsyncSessionLocal() as session:
                    res = await process_max_update(
                        upd,
                        session=session,
                        vision_provider=vision_provider,
                        onec=onec,
                        max_client=max_client,
                        settings=settings,
                    )
                    logger.info("Processed MAX update: %s", res.get("mode") or res.get("status"))
            await asyncio.sleep(0.35)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Polling error: %s", exc)
            await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(run_polling())
