import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from psycopg import Error as PsycopgError
from psycopg_pool import PoolTimeout

from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.google_login import router as google_router
from app.routers.links import router as links_router
from app.routers.redirect import router as redirect_router
from app.routers.shares import router as shares_router
from app.routers.workspaces import router as workspaces_router
from app.services.cleanup import cleanup_old_rows

logger = logging.getLogger(__name__)


async def cleanup_loop():
    while True:
        try:
            await asyncio.to_thread(cleanup_old_rows)
        except (PsycopgError, PoolTimeout):
            logger.exception("Scheduled cleanup failed")
        await asyncio.sleep(600)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(cleanup_loop())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(lifespan=lifespan)
app.include_router(auth_router)
app.include_router(google_router)
app.include_router(admin_router)
app.include_router(workspaces_router)
app.include_router(links_router)
app.include_router(shares_router)
app.include_router(redirect_router)
