import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .db import init_db
from .errors import AppError, app_error_handler
from .routers import courses, health, insights, materials, practice

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Recall API", lifespan=lifespan)
app.add_exception_handler(AppError, app_error_handler)
for r in (health.router, courses.router, materials.router, practice.router, insights.router):
    app.include_router(r)
