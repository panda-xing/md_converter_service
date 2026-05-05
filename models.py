"""
数据模型
"""
from enum import Enum
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"           # 等待执行
    PROCESSING = "processing"     # 执行中
    COMPLETED = "completed"       # 已完成
    FAILED = "failed"             # 失败
    TIMEOUT = "timeout"           # 超时
    CANCELLED = "cancelled"       # 已取消


class FileTaskInfo(BaseModel):
    """单个文件的任务信息"""
    filename: str
    file_md5: Optional[str] = None
    file_ext: Optional[str] = None
    file_size: Optional[int] = None
    status: TaskStatus = TaskStatus.PENDING
    progress: int = Field(default=0, ge=0, le=100)
    current_step: str = ""
    error_message: Optional[str] = None
    output_folder: Optional[str] = None
    is_cached: bool = False


class TaskInfo(BaseModel):
    """整体任务信息"""
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    created_at: datetime = Field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None
    total_files: int = 0
    completed_files: int = 0
    files: List[FileTaskInfo] = []
    result_zip: Optional[str] = None
    source_name: Optional[str] = None

    @property
    def overall_progress(self) -> int:
        """计算总体进度"""
        if self.total_files == 0:
            return 0
        total_progress = sum(f.progress for f in self.files)
        return int(total_progress / self.total_files)

    @property
    def current_file(self) -> Optional[FileTaskInfo]:
        """获取当前正在处理的文件"""
        for f in self.files:
            if f.status == TaskStatus.PROCESSING:
                return f
        return None


class UploadResponse(BaseModel):
    """上传响应"""
    task_id: str
    message: str
    total_files: int
    cached_files: int


class ProgressResponse(BaseModel):
    """进度响应"""
    task_id: str
    status: TaskStatus
    total_files: int
    completed_files: int
    overall_progress: int
    current_file: Optional[FileTaskInfo] = None


class CacheStats(BaseModel):
    """缓存统计"""
    cached_files: int
    total_hits: int
    cached_tasks: int
    cache_size_mb: float = 0.0
