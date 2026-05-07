"""
任务管理器
负责任务的创建、执行、查询和取消
使用 GPUTaskScheduler 管理独立子进程执行
"""
import os
import uuid
import asyncio
import shutil
from datetime import datetime
from typing import Optional, Dict, List
from pathlib import Path

from ..config import settings
from ..models import TaskInfo, TaskStatus, FileTaskInfo, ProgressResponse
from ..cache import CacheManager
from ..utils import FileHandler, FileInfo
from .task_queue import TaskQueue, QueuedTask
from .gpu_scheduler import GPUTaskScheduler, WorkerTask, ProgressReport, TaskResult


class TaskManager:
    """任务管理器 - 单例模式"""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self._initialized = True
        self.tasks: Dict[str, TaskInfo] = {}
        self.cache_manager = CacheManager()
        self.file_handler = FileHandler()
        self.task_queue = TaskQueue()

        # 使用 GPUTaskScheduler 替代 TaskExecutor
        self.scheduler = GPUTaskScheduler(
            config={
                'CUDA_VISIBLE_DEVICES': '0',
                'WORD_EXTS': settings.WORD_EXTS,
                'PPT_EXTS': settings.PPT_EXTS,
                'MINERU_EXE': settings.MINERU_EXE,
                'MINERU_TIMEOUT': settings.MINERU_TIMEOUT,
                'OFFICE_TIMEOUT': settings.OFFICE_TIMEOUT,
            },
            progress_handler=self._handle_progress
        )
        self._running = False

    async def start(self):
        """启动任务管理器"""
        if self._running:
            return
        self._running = True

        # 启动调度器
        self.scheduler.start()

        asyncio.create_task(self._process_queue())

    async def _process_queue(self):
        """处理队列中的任务"""
        while self._running:
            # 检查调度器是否空闲
            if self.scheduler.is_busy:
                await asyncio.sleep(0.5)
                continue

            task_item = self.task_queue.dequeue()
            if task_item:
                await self._execute_task(task_item)
            else:
                await asyncio.sleep(0.5)

    def _handle_progress(self, msg):
        """
        处理进度消息

        Args:
            msg: ProgressReport 或 TaskResult
        """
        if isinstance(msg, ProgressReport):
            task_info = self.tasks.get(msg.task_id)
            if task_info:
                for f in task_info.files:
                    if f.file_md5 == msg.file_md5:
                        f.progress = msg.progress
                        f.current_step = msg.step
                        f.status = TaskStatus.PROCESSING
                        break

                # 更新数据库
                self.cache_manager.update_task_file_status(
                    msg.task_id, msg.file_md5, msg.status, msg.progress
                )
                self.cache_manager.update_file_progress(
                    msg.file_md5, msg.progress, msg.status
                )

        elif isinstance(msg, TaskResult):
            task_info = self.tasks.get(msg.task_id)
            if task_info:
                for f in task_info.files:
                    if f.file_md5 == msg.file_md5:
                        if msg.success and msg.output_path:
                            # 将结果保存到缓存目录
                            cache_dir = os.path.join(settings.CACHE_PATH, msg.file_md5)
                            if os.path.exists(cache_dir):
                                shutil.rmtree(cache_dir)
                            shutil.copytree(msg.output_path, cache_dir)

                            f.status = TaskStatus.COMPLETED
                            f.progress = 100
                            f.current_step = "完成"
                            f.output_folder = msg.output_path

                            # 更新缓存，使用持久化的缓存目录路径
                            self.cache_manager.complete_file_cache(
                                msg.file_md5, cache_dir, ""
                            )
                        else:
                            f.status = TaskStatus.FAILED
                            f.error_message = msg.error_message
                            self.cache_manager.fail_file_cache(
                                msg.file_md5, msg.error_message
                            )

                        # 更新数据库
                        self.cache_manager.update_task_file_status(
                            msg.task_id, msg.file_md5,
                            "completed" if msg.success else "failed",
                            100 if msg.success else 0
                        )
                        break

                # 更新任务进度
                completed_count = sum(1 for f in task_info.files
                                     if f.status == TaskStatus.COMPLETED)
                task_info.completed_files = completed_count
                self.cache_manager.update_task_progress(
                    msg.task_id, completed_count, task_info.overall_progress
                )

    async def _execute_task(self, task_item: QueuedTask):
        """执行任务"""
        task_id = task_item.task_id
        task_info = self.tasks.get(task_id)
        if not task_info:
            return

        task_info.status = TaskStatus.PROCESSING
        task_info.started_at = datetime.now()

        # 更新缓存状态
        self.cache_manager.update_task_progress(
            task_id, 0, 0, "processing"
        )

        output_base = os.path.join(settings.TASK_PATH, task_id)
        os.makedirs(output_base, exist_ok=True)

        # 处理每个文件
        for file_info, input_path in zip(task_item.files, task_item.input_paths):
            # 检查任务是否已取消
            if task_info.status == TaskStatus.CANCELLED:
                break

            file_info.status = TaskStatus.PROCESSING
            file_info.current_step = "准备处理"

            # 更新数据库
            self.cache_manager.update_task_file_status(
                task_id, file_info.file_md5, "processing", 0
            )

            # 如果是缓存的文件，跳过转换
            if file_info.is_cached:
                # output_folder 已在 create_task 中设置
                file_info.status = TaskStatus.COMPLETED
                file_info.progress = 100
                file_info.current_step = "使用缓存"
                # completed_files 已在 create_task 中计算，无需增加
                continue

            # 提交任务到调度器
            worker_task = WorkerTask(
                task_id=task_id,
                file_md5=file_info.file_md5,
                input_path=input_path,
                output_dir=output_base,
                file_ext=file_info.file_ext
            )

            # 提交任务并等待完成
            self.scheduler.submit_task(worker_task)

            # 等待该文件处理完成
            while True:
                await asyncio.sleep(0.3)

                # 检查是否已完成
                result = self.scheduler.get_task_result(file_info.file_md5)
                if result:
                    break

                # 检查是否取消
                if task_info.status == TaskStatus.CANCELLED:
                    self.scheduler.cancel_current_task()
                    break

                # 检查文件状态是否已更新（通过进度回调）
                if file_info.status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                    break

            # 更新任务进度
            task_info.completed_files = sum(
                1 for f in task_info.files
                if f.status == TaskStatus.COMPLETED
            )
            self.cache_manager.update_task_progress(
                task_id, task_info.completed_files, task_info.overall_progress
            )

        # 所有文件处理完成
        if task_info.status != TaskStatus.CANCELLED:
            if task_info.completed_files == task_info.total_files:
                task_info.status = TaskStatus.COMPLETED
            elif task_info.completed_files > 0:
                task_info.status = TaskStatus.COMPLETED  # 部分成功也算完成
            else:
                task_info.status = TaskStatus.FAILED

        task_info.finished_at = datetime.now()

        # 打包结果
        if task_info.completed_files > 0:
            result_zip = await self._pack_results(task_id, output_base)
            if result_zip:
                task_info.result_zip = result_zip
                self.cache_manager.complete_task_cache(task_id, result_zip)

        # 清理临时文件
        self._cleanup_task_files(task_id)

    async def _pack_results(self, task_id: str, output_base: str) -> str:
        """打包结果文件"""
        result_dir = os.path.join(settings.RESULT_PATH, task_id)
        os.makedirs(result_dir, exist_ok=True)
        zip_path = os.path.join(result_dir, f"{task_id}.zip")

        # 创建临时目录存放所有输出
        temp_dir = os.path.join(settings.TASK_PATH, f"{task_id}_pack")
        os.makedirs(temp_dir, exist_ok=True)

        has_output = False
        used_names = {}  # 用于避免同名冲突

        for file_info in self.tasks[task_id].files:
            if file_info.status == TaskStatus.COMPLETED and file_info.output_folder:
                if os.path.exists(file_info.output_folder):
                    # 获取原始文件名（不含扩展名）
                    base_name = Path(file_info.filename).stem
                    # 处理同名冲突
                    if base_name in used_names:
                        used_names[base_name] += 1
                        dest_name = f"{base_name}_{used_names[base_name]}"
                    else:
                        used_names[base_name] = 0
                        dest_name = base_name

                    dest = os.path.join(temp_dir, dest_name)
                    shutil.copytree(file_info.output_folder, dest)
                    has_output = True

        # 打包
        if has_output:
            self.file_handler.create_zip(temp_dir, zip_path)

        # 清理临时目录
        if os.path.exists(temp_dir):
            shutil.rmtree(temp_dir)

        return zip_path if os.path.exists(zip_path) else None

    def _cleanup_task_files(self, task_id: str):
        """清理任务临时文件"""
        task_dir = os.path.join(settings.TASK_PATH, task_id)
        if os.path.exists(task_dir):
            shutil.rmtree(task_dir)

    async def create_task(self, files: List[tuple], source_name: str = None) -> str:
        """
        创建新任务

        Args:
            files: 文件列表 [(filename, file_content), ...]
            source_name: 来源名称

        Returns:
            任务ID
        """
        task_id = str(uuid.uuid4())
        upload_dir = os.path.join(settings.UPLOAD_PATH, task_id)
        os.makedirs(upload_dir, exist_ok=True)

        # 保存文件并计算MD5
        file_infos: List[FileTaskInfo] = []
        input_paths: List[str] = []
        md5_list = []

        for filename, content in files:
            # 保存文件
            file_path = os.path.join(upload_dir, filename)
            with open(file_path, 'wb') as f:
                f.write(content)

            # 计算MD5
            file_md5 = self.cache_manager.calculate_md5_bytes(content)

            # 检查是否为压缩包
            if self.file_handler.is_archive(filename):
                # 解压
                extract_dir = os.path.join(upload_dir, f"extracted_{filename}")
                extracted_files = self.file_handler.extract_archive(file_path, extract_dir)

                # 筛选可转换文件
                for ef in extracted_files:
                    if self.file_handler.is_convertible(ef):
                        ef_md5 = self.cache_manager.calculate_md5(ef)
                        ef_info = FileTaskInfo(
                            filename=os.path.basename(ef),
                            file_md5=ef_md5,
                            file_ext=self.file_handler.get_file_ext(ef),
                            file_size=os.path.getsize(ef)
                        )
                        file_infos.append(ef_info)
                        input_paths.append(ef)
                        md5_list.append(ef_md5)
            else:
                # 单个文件
                if self.file_handler.is_convertible(filename):
                    file_info = FileTaskInfo(
                        filename=filename,
                        file_md5=file_md5,
                        file_ext=self.file_handler.get_file_ext(filename),
                        file_size=len(content)
                    )
                    file_infos.append(file_info)
                    input_paths.append(file_path)
                    md5_list.append(file_md5)

        if not file_infos:
            raise ValueError("没有可转换的文件")

        # 检查缓存命中
        cached_files = self.cache_manager.check_files_cache_batch(md5_list)
        for file_info in file_infos:
            if file_info.file_md5 in cached_files:
                cached_data = cached_files[file_info.file_md5]
                # 使用持久化的缓存目录路径
                cache_dir = os.path.join(settings.CACHE_PATH, file_info.file_md5)
                if os.path.exists(cache_dir):
                    file_info.is_cached = True
                    file_info.status = TaskStatus.COMPLETED
                    file_info.progress = 100
                    file_info.output_folder = cache_dir
                    file_info.current_step = "使用缓存"
                else:
                    # 缓存目录不存在，需要重新处理
                    file_info.is_cached = False
                    self.cache_manager.create_file_cache(
                        file_info.file_md5,
                        file_info.filename,
                        file_info.file_ext,
                        file_info.file_size
                    )
            else:
                # 创建缓存记录
                self.cache_manager.create_file_cache(
                    file_info.file_md5,
                    file_info.filename,
                    file_info.file_ext,
                    file_info.file_size
                )

        # 创建任务信息
        task_info = TaskInfo(
            task_id=task_id,
            total_files=len(file_infos),
            completed_files=sum(1 for f in file_infos if f.is_cached),
            files=file_infos,
            source_name=source_name
        )
        self.tasks[task_id] = task_info

        # 创建缓存记录
        task_md5 = self.cache_manager.calculate_task_md5(md5_list)
        source_type = "archive" if len(files) == 1 and self.file_handler.is_archive(files[0][0]) else "files"
        self.cache_manager.create_task_cache(
            task_id, task_md5, len(file_infos), source_type, source_name or ""
        )

        # 添加文件关联
        for file_info in file_infos:
            self.cache_manager.add_task_file(
                task_id,
                file_info.file_md5,
                file_info.filename,
                file_info.file_ext,
                file_info.file_size,
                file_info.is_cached
            )

        # 加入队列
        task_item = QueuedTask(
            task_id=task_id,
            files=file_infos,
            input_paths=input_paths,
            output_dir=os.path.join(settings.TASK_PATH, task_id)
        )
        self.task_queue.enqueue(task_item)

        return task_id

    def get_task(self, task_id: str) -> Optional[TaskInfo]:
        """获取任务信息"""
        return self.tasks.get(task_id)

    def get_progress(self, task_id: str) -> Optional[ProgressResponse]:
        """获取任务进度"""
        task_info = self.tasks.get(task_id)
        if not task_info:
            return None

        return ProgressResponse(
            task_id=task_id,
            status=task_info.status,
            total_files=task_info.total_files,
            completed_files=task_info.completed_files,
            overall_progress=task_info.overall_progress,
            current_file=task_info.current_file
        )

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        task_info = self.tasks.get(task_id)
        if not task_info:
            return False

        if task_info.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
            return False

        # 从队列移除
        self.task_queue.remove(task_id)

        # 取消当前执行的任务
        if self.scheduler.current_task_id == task_id:
            self.scheduler.cancel_current_task()

        task_info.status = TaskStatus.CANCELLED
        task_info.finished_at = datetime.now()

        return True

    def get_queue_position(self, task_id: str) -> int:
        """获取任务在队列中的位置"""
        return self.task_queue.get_position(task_id)

    def shutdown(self):
        """关闭任务管理器"""
        self._running = False
        self.scheduler.stop()
