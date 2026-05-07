"""
GPU 任务调度器
管理 Worker 进程，确保 GPU 任务串行执行
"""
import os
import sys
import time
import multiprocessing as mp
from multiprocessing import Queue, Process
from typing import Optional, Callable, Dict
import threading

from .worker_process import (
    WorkerCommand, WorkerTask,
    ProgressReport, TaskResult, worker_main
)
from .process_manager import kill_process_tree, is_process_alive


class GPUTaskScheduler:
    """
    GPU 任务调度器

    职责：
    1. 管理 Worker 进程的生命周期
    2. 监听进度队列，更新任务状态
    3. 支持任务取消（杀死进程）
    4. 确保串行执行 GPU 任务
    """

    def __init__(self, config: dict = None, progress_handler: Callable = None):
        """
        初始化调度器

        Args:
            config: 配置字典
            progress_handler: 进度处理回调函数
        """
        self.config = config or {}
        self.progress_handler = progress_handler

        # 进程间通信队列
        self.task_queue: Optional[Queue] = None
        self.progress_queue: Optional[Queue] = None
        self.control_queue: Optional[Queue] = None

        # Worker 进程
        self.worker_process: Optional[Process] = None

        # 状态
        self._running = False
        self._progress_thread: Optional[threading.Thread] = None

        # 当前任务状态
        self.current_task_id: Optional[str] = None
        self.current_file_md5: Optional[str] = None

        # 任务结果缓存
        self._task_results: Dict[str, TaskResult] = {}

        # 完成事件字典（用于等待任务完成）
        self._completion_events: Dict[str, threading.Event] = {}

    @property
    def is_busy(self) -> bool:
        """是否正在执行任务"""
        return self.current_task_id is not None

    def start(self):
        """启动调度器和 Worker 进程"""
        if self._running:
            return

        # 创建队列
        self.task_queue = Queue()
        self.progress_queue = Queue()
        self.control_queue = Queue()

        # 启动 Worker 进程
        self._start_worker()

        # 启动进度监听线程
        self._running = True
        self._progress_thread = threading.Thread(
            target=self._listen_progress,
            daemon=True,
            name="progress-listener"
        )
        self._progress_thread.start()

        print(f"[Scheduler] 已启动，Worker PID: {self.worker_process.pid if self.worker_process else 'N/A'}")

    def stop(self):
        """停止调度器和 Worker 进程"""
        if not self._running:
            return

        print("[Scheduler] 正在停止...")
        self._running = False

        # 发送关闭命令
        try:
            self.control_queue.put(WorkerCommand.SHUTDOWN)
        except Exception:
            pass

        # 等待进程结束
        if self.worker_process:
            self.worker_process.join(timeout=5)
            if self.worker_process.is_alive():
                print("[Scheduler] 强制终止 Worker 进程")
                self._kill_worker()

        # 清理队列
        for q in [self.task_queue, self.progress_queue, self.control_queue]:
            if q:
                try:
                    q.close()
                except Exception:
                    pass

        print("[Scheduler] 已停止")

    def submit_task(self, task: WorkerTask, wait: bool = False, timeout: float = None) -> bool:
        """
        提交任务到队列

        Args:
            task: 任务数据
            wait: 是否等待任务完成
            timeout: 等待超时时间

        Returns:
            是否成功提交
        """
        if not self._running:
            print("[Scheduler] 调度器未启动")
            return False

        # 创建完成事件
        completion_event = threading.Event()
        self._completion_events[task.file_md5] = completion_event

        try:
            self.task_queue.put(task)
            print(f"[Scheduler] 任务已提交: {task.task_id}/{task.file_md5}")

            if wait:
                # 等待任务完成
                completed = completion_event.wait(timeout=timeout or 3600)
                if not completed:
                    print(f"[Scheduler] 任务等待超时: {task.file_md5}")
                    return False

            return True
        except Exception as e:
            print(f"[Scheduler] 提交任务失败: {e}")
            return False

    def cancel_current_task(self) -> bool:
        """
        取消当前正在执行的任务

        Returns:
            是否成功取消
        """
        if not self.current_task_id:
            print("[Scheduler] 没有正在执行的任务")
            return False

        print(f"[Scheduler] 正在取消任务: {self.current_task_id}")

        # 发送取消命令
        try:
            self.control_queue.put(WorkerCommand.CANCEL)
        except Exception:
            pass

        # 给进程一点时间响应
        time.sleep(0.5)

        # 如果进程仍在运行，强制杀死并重启
        if self.worker_process and self.worker_process.is_alive():
            print("[Scheduler] 强制终止 Worker 进程")
            self._kill_worker()
            self._restart_worker()

        # 清理状态
        file_md5 = self.current_file_md5
        self.current_task_id = None
        self.current_file_md5 = None

        # 设置完成事件（取消也算完成）
        if file_md5 and file_md5 in self._completion_events:
            self._completion_events[file_md5].set()

        return True

    def get_task_result(self, file_md5: str) -> Optional[TaskResult]:
        """
        获取任务结果

        Args:
            file_md5: 文件 MD5

        Returns:
            任务结果，如果不存在返回 None
        """
        return self._task_results.get(file_md5)

    def _start_worker(self):
        """启动 Worker 进程"""
        # 准备配置字典
        config_dict = {
            'cuda_device': self.config.get('CUDA_VISIBLE_DEVICES', '0'),
            'word_exts': list(self.config.get('WORD_EXTS', [])),
            'ppt_exts': list(self.config.get('PPT_EXTS', [])),
            'mineru_exe': self.config.get('MINERU_EXE', ''),
            'mineru_timeout': self.config.get('MINERU_TIMEOUT', 1800),
            'office_timeout': self.config.get('OFFICE_TIMEOUT', 300),
        }

        self.worker_process = Process(
            target=worker_main,
            args=(self.task_queue, self.progress_queue, self.control_queue, config_dict),
            name="converter-worker"
        )
        self.worker_process.start()
        print(f"[Scheduler] Worker 进程已启动 PID: {self.worker_process.pid}")

    def _kill_worker(self):
        """杀死 Worker 进程"""
        if not self.worker_process:
            return

        pid = self.worker_process.pid
        if not pid:
            return

        # 使用进程树杀死
        kill_process_tree(pid, timeout=5)

        # 等待进程结束
        self.worker_process.join(timeout=3)

    def _restart_worker(self):
        """重启 Worker 进程"""
        print("[Scheduler] 正在重启 Worker 进程...")

        # 创建新队列
        self.task_queue = Queue()
        self.progress_queue = Queue()
        self.control_queue = Queue()

        # 启动新进程
        self._start_worker()

        print("[Scheduler] Worker 进程已重启")

    def _listen_progress(self):
        """监听进度队列（后台线程）"""
        while self._running:
            try:
                msg = self.progress_queue.get(timeout=1.0)

                if isinstance(msg, ProgressReport):
                    self.current_task_id = msg.task_id
                    self.current_file_md5 = msg.file_md5

                    # 调用进度处理回调
                    if self.progress_handler:
                        try:
                            self.progress_handler(msg)
                        except Exception as e:
                            print(f"[Scheduler] 进度处理异常: {e}")

                elif isinstance(msg, TaskResult):
                    # 缓存任务结果
                    self._task_results[msg.file_md5] = msg

                    # 清理当前任务状态
                    if self.current_file_md5 == msg.file_md5:
                        self.current_task_id = None
                        self.current_file_md5 = None

                    # 设置完成事件
                    if msg.file_md5 in self._completion_events:
                        self._completion_events[msg.file_md5].set()
                        del self._completion_events[msg.file_md5]

                    # 调用进度处理回调
                    if self.progress_handler:
                        try:
                            self.progress_handler(msg)
                        except Exception as e:
                            print(f"[Scheduler] 结果处理异常: {e}")

                    print(f"[Scheduler] 任务完成: {msg.task_id}/{msg.file_md5}, 成功: {msg.success}")

            except Exception:
                # 队列为空或其他异常，继续循环
                continue

    def __enter__(self):
        """上下文管理器入口"""
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """上下文管理器出口"""
        self.stop()
        return False
