"""
缓存管理接口
"""
from fastapi import APIRouter

from ..cache import CacheManager
from ..models import CacheStats

router = APIRouter()
cache_manager = CacheManager()


@router.get("/cache/stats", response_model=CacheStats)
async def get_cache_stats():
    """
    获取缓存统计信息
    """
    stats = cache_manager.get_cache_stats()
    return CacheStats(**stats)


@router.post("/cache/clean")
async def clean_cache(expire_hours: int = 72):
    """
    清理过期缓存

    Args:
        expire_hours: 过期时长（小时），默认72小时
    """
    result = cache_manager.clean_expired_cache(expire_hours)
    return {
        "success": True,
        "deleted_files": result["deleted_files"],
        "deleted_tasks": result["deleted_tasks"]
    }
