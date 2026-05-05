"""
缓存数据模型
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel
from enum import Enum


class CacheStatus(str, Enum):
    """缓存状态"""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FileCache(BaseModel):
    """文件缓存模型"""
    file_md5: str
    original_filename: str
    file_ext: Optional[str] = None
    file_size: Optional[int] = None
    status: CacheStatus = CacheStatus.PENDING
    progress: int = 0
    result_path: Optional[str] = None
    result_zip: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    hit_count: int = 0
    last_accessed_at: Optional[datetime] = None


class TaskCache(BaseModel):
    """任务缓存模型"""
    task_id: str
    task_md5: Optional[str] = None
    status: CacheStatus = CacheStatus.PENDING
    total_files: int = 0
    completed_files: int = 0
    overall_progress: int = 0
    result_zip_path: Optional[str] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    source_type: Optional[str] = None
    source_name: Optional[str] = None


class TaskFile(BaseModel):
    """任务-文件关联模型"""
    id: Optional[int] = None
    task_id: str
    file_md5: str
    filename: str
    file_ext: Optional[str] = None
    file_size: Optional[int] = None
    is_cached: bool = False
    status: CacheStatus = CacheStatus.PENDING
    progress: int = 0
    created_at: Optional[datetime] = None
