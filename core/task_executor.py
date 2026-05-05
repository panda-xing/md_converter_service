"""
任务执行器
负责执行文件转换任务
"""
import os
import asyncio
from pathlib import Path
from typing import Optional, Callable, Dict
from datetime import datetime

from ..config import settings
from ..models import TaskStatus, FileTaskInfo
from ..converters import convert_office_to_pdf, convert_pdf_to_md_async
from ..cache import CacheManager


class TaskExecutor:
    """任务执行器"""

    def __init__(self, cache_manager: CacheManager = None):
        self.cache_manager = cache_manager or CacheManager()
        self.current_task_id: Optional[str] = None
        self.current_file_md5: Optional[str] = None
        self._is_running = False

    @property
    def is_busy(self) -> bool:
        """是否正在执行任务"""
        return self._is_running

    async def execute_file_task(
        self,
        task_id: str,
        file_info: FileTaskInfo,
        input_path: str,
        output_dir: str,
        progress_callback: Callable[[str, str, int, str], None] = None
    ) -> tuple[bool, str]:
        """
        执行单个文件转换任务

        Args:
            task_id: 任务ID
            file_info: 文件信息
            input_path: 输入文件路径
            output_dir: 输出目录
            progress_callback: 进度回调 (task_id, file_md5, progress, step)

        Returns:
            (成功与否, 输出目录路径或错误信息)
        """
        self.current_task_id = task_id
        self.current_file_md5 = file_info.file_md5
        self._is_running = True

        try:
            ext = file_info.file_ext.lower()
            pdf_path = None

            # 步骤1: 如果是 Office 文档，先转 PDF
            if ext in settings.WORD_EXTS or ext in settings.PPT_EXTS:
                pdf_path = os.path.join(output_dir, f"{Path(input_path).stem}.pdf")

                def office_progress(progress: int, step: str):
                    # Office 转换占总进度的 20%
                    overall_progress = int(progress * 0.2)
                    if progress_callback:
                        progress_callback(task_id, file_info.file_md5, overall_progress, step)

                success = convert_office_to_pdf(input_path, pdf_path, office_progress)
                if not success:
                    return False, "Office 文档转 PDF 失败"
            else:
                pdf_path = input_path

            # 步骤2: PDF 转 Markdown
            md_output_dir = os.path.join(output_dir, Path(input_path).stem)
            os.makedirs(md_output_dir, exist_ok=True)

            def mineru_progress(progress: int, step: str):
                # PDF转MD占总进度的 80%，从 20% 开始
                overall_progress = 20 + int(progress * 0.8)
                if progress_callback:
                    progress_callback(task_id, file_info.file_md5, overall_progress, step)

            success, result = await convert_pdf_to_md_async(pdf_path, md_output_dir, mineru_progress)

            if success:
                return True, md_output_dir
            else:
                return False, result

        except Exception as e:
            return False, f"执行出错: {str(e)}"
        finally:
            self._is_running = False
            self.current_task_id = None
            self.current_file_md5 = None

    def cancel_current_task(self):
        """取消当前任务"""
        # 在实际实现中，需要杀死 MinerU 进程
        # 这里简化处理
        self._is_running = False
