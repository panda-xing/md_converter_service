"""
API 模块
"""
from fastapi import APIRouter
from .upload import router as upload_router
from .task import router as task_router
from .download import router as download_router
from .cache import router as cache_router

api_router = APIRouter()
api_router.include_router(upload_router, tags=["upload"])
api_router.include_router(task_router, tags=["task"])
api_router.include_router(download_router, tags=["download"])
api_router.include_router(cache_router, tags=["cache"])

__all__ = ["api_router"]
