"""
核心模块
"""
from .task_manager import TaskManager
from .task_queue import TaskQueue, QueuedTask
from .gpu_scheduler import GPUTaskScheduler, WorkerTask, ProgressReport, TaskResult
from .worker_process import WorkerCommand, WorkerState, worker_main
from .process_manager import kill_process_tree, is_process_alive

# 保留 TaskExecutor 作为备用（已弃用）
from .task_executor import TaskExecutor

__all__ = [
    "TaskManager",
    "TaskQueue",
    "QueuedTask",
    "GPUTaskScheduler",
    "WorkerTask",
    "ProgressReport",
    "TaskResult",
    "WorkerCommand",
    "WorkerState",
    "worker_main",
    "kill_process_tree",
    "is_process_alive",
    "TaskExecutor",  # 已弃用，保留兼容性
]
