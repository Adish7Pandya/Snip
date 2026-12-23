import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.queue import declare_topology
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.google_login import router as google_router
from app.routers.links import router as links_router
from app.routers.notifications import router as notifications_router
from app.routers.redirect import router as redirect_router
from app.routers.reports import router as reports_router
from app.routers.screens import router as screens_router
from app.routers.shares import router as shares_router
from app.routers.workspaces import router as workspaces_router
from app.services.clicks import flush_click_buffer

logger = logging.getLogger(__name__)


async def buffer_flush_loop():
    while True:
        try:
            # Send clicks that were held back while RabbitMQ was down.
            await asyncio.to_thread(flush_click_buffer)
        except Exception:
            logger.exception("Buffered click re-publish failed")
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    try:
        # Create the queues at startup so the first request never hits a missing queue.
        await asyncio.to_thread(declare_topology)
    except Exception:
        logger.exception("RabbitMQ topology declaration failed at startup")
    # Start the click re-publish loop next to the API.
    flush_task = asyncio.create_task(buffer_flush_loop())
    try:
        yield
    finally:
        # Stop the loop cleanly when the API shuts down.
        flush_task.cancel()
        try:
            await flush_task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=lifespan)
# Plug every group of routes into the app.
app.include_router(auth_router)
app.include_router(google_router)
app.include_router(admin_router)
app.include_router(workspaces_router)
app.include_router(links_router)
app.include_router(shares_router)
app.include_router(reports_router)
app.include_router(notifications_router)
# Read-only endpoints for the UI screens; must stay above the catch-all redirect.
app.include_router(screens_router)
app.include_router(redirect_router)
