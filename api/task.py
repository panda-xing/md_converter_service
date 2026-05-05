"""
任务查询接口
"""
from fastapi import APIRouter, HTTPException

from ..models import TaskInfo, ProgressResponse, TaskStatus
from ..core import TaskManager

router = APIRouter()
task_manager = TaskManager()


@router.get("/task/{task_id}", response_model=TaskInfo)
async def get_task(task_id: str):
    """
    获取任务详情

    返回任务的完整信息，包括所有文件的处理状态
    """
    task_info = task_manager.get_task(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在")

    return task_info


@router.get("/task/{task_id}/progress", response_model=ProgressResponse)
async def get_progress(task_id: str):
    """
    获取任务进度

    返回任务的整体进度和当前正在处理的文件信息
    """
    progress = task_manager.get_progress(task_id)
    if not progress:
        raise HTTPException(status_code=404, detail="任务不存在")

    return progress


@router.get("/task/{task_id}/status")
async def get_status(task_id: str):
    """
    获取任务状态

    返回简化的状态信息
    """
    task_info = task_manager.get_task(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在")

    return {
        "task_id": task_id,
        "status": task_info.status,
        "progress": task_info.overall_progress,
        "queue_position": task_manager.get_queue_position(task_id)
    }


@router.post("/task/{task_id}/cancel")
async def cancel_task(task_id: str):
    """
    取消任务

    取消正在执行或排队中的任务
    """
    success = task_manager.cancel_task(task_id)
    if not success:
        raise HTTPException(
            status_code=400,
            detail="无法取消任务（任务不存在或已完成）"
        )

    return {"success": True, "message": "任务已取消"}
