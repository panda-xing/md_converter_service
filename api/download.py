"""
下载接口
"""
import os
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..core import TaskManager
from ..models import TaskStatus

router = APIRouter()
task_manager = TaskManager()


@router.get("/task/{task_id}/download")
async def download_result(task_id: str):
    """
    下载转换结果

    返回包含所有转换结果的 ZIP 压缩包
    """
    task_info = task_manager.get_task(task_id)
    if not task_info:
        raise HTTPException(status_code=404, detail="任务不存在")

    if task_info.status != TaskStatus.COMPLETED:
        raise HTTPException(
            status_code=400,
            detail=f"任务尚未完成，当前状态: {task_info.status}"
        )

    if not task_info.result_zip or not os.path.exists(task_info.result_zip):
        raise HTTPException(status_code=404, detail="结果文件不存在")

    return FileResponse(
        path=task_info.result_zip,
        filename=f"{task_id}.zip",
        media_type="application/zip"
    )
