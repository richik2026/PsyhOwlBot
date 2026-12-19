import asyncio
import logging
import os
import socket

from aiohttp import ClientSession, ClientTimeout, TCPConnector

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode

from app.bot.router import router
from app.bot.middlewares.database import DatabaseMiddleware
from app.scheduler.service import daily_reports_loop


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def check_telegram_network():
    try:
        addresses = await asyncio.to_thread(
            socket.getaddrinfo,
            "api.telegram.org",
            443
        )

        logger.info(
            "Telegram DNS OK: %s addresses",
            len(addresses)
        )

        for address in addresses:
            logger.info(
                "Telegram address: %s",
                address[4][0]
            )

    except Exception as e:
        logger.warning(
            "Telegram DNS check failed: %s",
            e
        )


async def probe_telegram_https(family, label):
    """Check outbound HTTPS without using or logging the bot token."""
    try:
        timeout = ClientTimeout(total=12, connect=8, sock_read=8)
        async with ClientSession(
            connector=TCPConnector(family=family),
            timeout=timeout,
        ) as probe:
            async with probe.get(
                "https://api.telegram.org/", allow_redirects=False
            ) as response:
                logger.info("Telegram HTTPS %s: HTTP %s", label, response.status)
                return True
    except Exception as exc:
        logger.warning("Telegram HTTPS %s failed: %s", label, type(exc).__name__)
        return False


async def choose_telegram_family():
    ipv4_ok, ipv6_ok = await asyncio.gather(
        probe_telegram_https(socket.AF_INET, "IPv4"),
        probe_telegram_https(socket.AF_INET6, "IPv6"),
    )
    if ipv4_ok:
        return socket.AF_INET, "IPv4"
    if ipv6_ok:
        return socket.AF_INET6, "IPv6"
    return socket.AF_UNSPEC, "automatic (both probes failed)"


async def check_telegram_connection(bot: Bot):
    try:
        me = await bot.get_me()

        logger.info(
            "Telegram API OK: @%s (%s)",
            me.username,
            me.id
        )

        return True

    except Exception as e:
        logger.exception(
            "Telegram API check failed: %s",
            e
        )

        return False


async def main() -> None:
    token = os.getenv("BOT_TOKEN")

    if not token:
        raise RuntimeError(
            "BOT_TOKEN environment variable is required"
        )


    proxy = os.getenv("TELEGRAM_PROXY")


    if proxy:
        logger.info(
            "Telegram proxy enabled"
        )

        session = AiohttpSession(
            proxy=proxy,
            timeout=90.0
        )

    else:
        family, label = await choose_telegram_family()
        session = AiohttpSession(timeout=90.0)
        # aiogram constructs the connector lazily from these settings.
        if family != socket.AF_UNSPEC and isinstance(getattr(session, "_connector_init", None), dict):
            session._connector_init["family"] = family
            logger.info("Telegram transport: %s", label)
        else:
            logger.info("Telegram transport: automatic; HTTPS probe result: %s", label)


    await check_telegram_network()


    bot = Bot(
        token=token,
        session=session,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML
        ),
    )


    logger.info(
        "BOT STARTING. Token length: %s",
        len(token)
    )


    # Проверяем Telegram, но не ломаем запуск при временном таймауте
    try:
        await check_telegram_connection(bot)
    except Exception:
        logger.warning(
            "Telegram check failed, continuing startup"
        )


    dp = Dispatcher()


    dp.message.middleware(
        DatabaseMiddleware()
    )

    dp.callback_query.middleware(
        DatabaseMiddleware()
    )


    dp.include_router(router)


    scheduler_task = asyncio.create_task(
        daily_reports_loop(bot)
    )


    try:
        logger.info(
            "POLLING STARTED"
        )

        await dp.start_polling(
            bot,
            polling_timeout=60
        )


    except Exception:
        logger.exception(
            "Polling crashed"
        )
        raise


    finally:
        scheduler_task.cancel()

        try:
            await scheduler_task

        except asyncio.CancelledError:
            pass


        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
