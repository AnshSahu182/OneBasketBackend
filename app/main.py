from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import close_db, connect_db, db_state
from app.routes.admin_routes import router as admin_router
from app.routes.announcement_routes import router as announcements_router
from app.routes.auth_routes import router as auth_router
from app.routes.complaint_routes import router as complaints_router
from app.routes.order_routes import router as orders_router
from app.routes.product_routes import router as products_router
from app.routes.user_routes import router as users_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await connect_db()
    yield
    await close_db()


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.APP_DEBUG,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(users_router)
app.include_router(announcements_router)
app.include_router(complaints_router)
app.include_router(products_router)
app.include_router(orders_router)


@app.api_route("/health", methods=["GET", "HEAD"], tags=["Health"])
async def health_check():
    db_status = "disconnected"
    if db_state.db is not None:
        try:
            await db_state.db.command("ping")
            db_status = "connected"
        except Exception:
            db_status = "disconnected"

    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "environment": settings.APP_ENV,
        "database": db_status,
    }
