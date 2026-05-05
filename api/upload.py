"""
上传接口
"""
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import List, Optional

from ..models import UploadResponse
from ..core import TaskManager

router = APIRouter()
task_manager = TaskManager()


@router.post("/upload", response_model=UploadResponse)
async def upload_files(
    files: List[UploadFile] = File(...),
    source_name: Optional[str] = Form(None)
):
    """
    上传文件创建转换任务

    支持上传多个文件或压缩包，支持的文件类型：
    - Word: .doc, .docx, .docm, .dot, .dotx, .dotm
    - PPT: .ppt, .pptx, .pptm, .pot, .potx, .potm, .pps, .ppsx, .ppsm
    - PDF: .pdf
    - 压缩包: .zip, .rar, .7z
    """
    if not files:
        raise HTTPException(status_code=400, detail="请上传至少一个文件")

    # 读取文件内容
    file_list = []
    for upload_file in files:
        content = await upload_file.read()
        file_list.append((upload_file.filename, content))

    # 创建任务
    try:
        task_id = await task_manager.create_task(
            files=file_list,
            source_name=source_name or files[0].filename
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    task_info = task_manager.get_task(task_id)
    cached_count = sum(1 for f in task_info.files if f.is_cached)

    return UploadResponse(
        task_id=task_id,
        message=f"任务已创建，共 {task_info.total_files} 个文件待处理",
        total_files=task_info.total_files,
        cached_files=cached_count
    )
