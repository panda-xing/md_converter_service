"""
缓存管理器
使用 SQLite 存储文件和任务缓存
"""
import hashlib
import sqlite3
import os
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict
from contextlib import contextmanager


class CacheManager:
    """缓存管理器"""

    def __init__(self, db_path: str = None):
        from ..config import settings
        self.db_path = db_path or settings.DB_PATH
        self._init_db()

    @contextmanager
    def _get_conn(self):
        """获取数据库连接"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        """初始化数据库表"""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._get_conn() as conn:
            conn.executescript("""
                -- 文件缓存表
                CREATE TABLE IF NOT EXISTS file_cache (
                    file_md5 VARCHAR(32) PRIMARY KEY,
                    original_filename VARCHAR(255) NOT NULL,
                    file_ext VARCHAR(10),
                    file_size BIGINT,
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    progress INT DEFAULT 0,
                    result_path VARCHAR(500),
                    result_zip VARCHAR(500),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    completed_at DATETIME,
                    error_message TEXT,
                    hit_count INT DEFAULT 0,
                    last_accessed_at DATETIME
                );

                -- 任务缓存表
                CREATE TABLE IF NOT EXISTS task_cache (
                    task_id VARCHAR(36) PRIMARY KEY,
                    task_md5 VARCHAR(32),
                    status VARCHAR(20) NOT NULL DEFAULT 'pending',
                    total_files INT DEFAULT 0,
                    completed_files INT DEFAULT 0,
                    overall_progress INT DEFAULT 0,
                    result_zip_path VARCHAR(500),
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    started_at DATETIME,
                    finished_at DATETIME,
                    source_type VARCHAR(20),
                    source_name VARCHAR(255)
                );

                -- 任务文件关联表
                CREATE TABLE IF NOT EXISTS task_files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id VARCHAR(36) NOT NULL,
                    file_md5 VARCHAR(32) NOT NULL,
                    filename VARCHAR(255) NOT NULL,
                    file_ext VARCHAR(10),
                    file_size BIGINT,
                    is_cached BOOLEAN DEFAULT FALSE,
                    status VARCHAR(20) DEFAULT 'pending',
                    progress INT DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (task_id) REFERENCES task_cache(task_id) ON DELETE CASCADE,
                    FOREIGN KEY (file_md5) REFERENCES file_cache(file_md5) ON DELETE CASCADE
                );

                -- 索引
                CREATE INDEX IF NOT EXISTS idx_file_cache_status ON file_cache(status);
                CREATE INDEX IF NOT EXISTS idx_file_cache_created ON file_cache(created_at);
                CREATE INDEX IF NOT EXISTS idx_task_cache_status ON task_cache(status);
                CREATE INDEX IF NOT EXISTS idx_task_cache_md5 ON task_cache(task_md5);
                CREATE INDEX IF NOT EXISTS idx_task_files_task ON task_files(task_id);
                CREATE INDEX IF NOT EXISTS idx_task_files_md5 ON task_files(file_md5);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_task_files_unique ON task_files(task_id, file_md5);
            """)

    # ========== MD5 计算 ==========

    @staticmethod
    def calculate_md5(file_path: str) -> str:
        """计算文件MD5值"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    @staticmethod
    def calculate_md5_bytes(data: bytes) -> str:
        """计算字节数据MD5值"""
        return hashlib.md5(data).hexdigest()

    @staticmethod
    def calculate_task_md5(md5_list: List[str]) -> str:
        """计算多个MD5的组合MD5（用于任务级缓存）"""
        combined = "".join(sorted(md5_list))
        return hashlib.md5(combined.encode()).hexdigest()

    # ========== 文件缓存操作 ==========

    def check_file_cache(self, file_md5: str) -> Optional[Dict]:
        """检查文件是否已缓存"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM file_cache WHERE file_md5 = ?",
                (file_md5,)
            ).fetchone()
            if row and row["status"] == "completed":
                # 更新命中计数和访问时间
                conn.execute("""
                    UPDATE file_cache
                    SET hit_count = hit_count + 1,
                        last_accessed_at = ?
                    WHERE file_md5 = ?
                """, (datetime.now(), file_md5))
                return dict(row)
        return None

    def create_file_cache(self, file_md5: str, filename: str,
                          file_ext: str, file_size: int) -> None:
        """创建文件缓存记录"""
        with self._get_conn() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO file_cache
                (file_md5, original_filename, file_ext, file_size, status)
                VALUES (?, ?, ?, ?, 'pending')
            """, (file_md5, filename, file_ext, file_size))

    def update_file_progress(self, file_md5: str, progress: int,
                             status: str = None) -> None:
        """更新文件转换进度"""
        with self._get_conn() as conn:
            if status:
                conn.execute("""
                    UPDATE file_cache
                    SET progress = ?, status = ?, updated_at = ?
                    WHERE file_md5 = ?
                """, (progress, status, datetime.now(), file_md5))
            else:
                conn.execute("""
                    UPDATE file_cache
                    SET progress = ?, updated_at = ?
                    WHERE file_md5 = ?
                """, (progress, datetime.now(), file_md5))

    def complete_file_cache(self, file_md5: str, result_path: str,
                            result_zip: str) -> None:
        """标记文件缓存完成"""
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE file_cache
                SET status = 'completed', progress = 100,
                    result_path = ?, result_zip = ?,
                    completed_at = ?, updated_at = ?
                WHERE file_md5 = ?
            """, (result_path, result_zip, datetime.now(), datetime.now(), file_md5))

    def fail_file_cache(self, file_md5: str, error_message: str) -> None:
        """标记文件缓存失败"""
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE file_cache
                SET status = 'failed', error_message = ?, updated_at = ?
                WHERE file_md5 = ?
            """, (error_message, datetime.now(), file_md5))

    # ========== 任务缓存操作 ==========

    def check_task_cache(self, task_md5: str) -> Optional[Dict]:
        """检查任务是否已缓存"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM task_cache WHERE task_md5 = ? AND status = 'completed'",
                (task_md5,)
            ).fetchone()
            return dict(row) if row else None

    def create_task_cache(self, task_id: str, task_md5: str,
                          total_files: int, source_type: str,
                          source_name: str) -> None:
        """创建任务缓存记录"""
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO task_cache
                (task_id, task_md5, total_files, source_type, source_name)
                VALUES (?, ?, ?, ?, ?)
            """, (task_id, task_md5, total_files, source_type, source_name))

    def update_task_progress(self, task_id: str, completed_files: int,
                             overall_progress: int, status: str = None) -> None:
        """更新任务进度"""
        with self._get_conn() as conn:
            # 检查是否需要设置 started_at
            existing = conn.execute(
                "SELECT started_at FROM task_cache WHERE task_id = ?", (task_id,)
            ).fetchone()

            if status == "processing" and existing and not existing["started_at"]:
                conn.execute("""
                    UPDATE task_cache
                    SET completed_files = ?, overall_progress = ?,
                        status = ?, started_at = ?
                    WHERE task_id = ?
                """, (completed_files, overall_progress, status, datetime.now(), task_id))
            elif status:
                conn.execute("""
                    UPDATE task_cache
                    SET completed_files = ?, overall_progress = ?, status = ?
                    WHERE task_id = ?
                """, (completed_files, overall_progress, status, task_id))
            else:
                conn.execute("""
                    UPDATE task_cache
                    SET completed_files = ?, overall_progress = ?
                    WHERE task_id = ?
                """, (completed_files, overall_progress, task_id))

    def complete_task_cache(self, task_id: str, result_zip_path: str) -> None:
        """标记任务完成"""
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE task_cache
                SET status = 'completed', overall_progress = 100,
                    result_zip_path = ?, finished_at = ?
                WHERE task_id = ?
            """, (result_zip_path, datetime.now(), task_id))

    def get_task_cache(self, task_id: str) -> Optional[Dict]:
        """获取任务缓存"""
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM task_cache WHERE task_id = ?", (task_id,)
            ).fetchone()
            return dict(row) if row else None

    # ========== 任务文件关联操作 ==========

    def add_task_file(self, task_id: str, file_md5: str, filename: str,
                      file_ext: str, file_size: int, is_cached: bool = False) -> None:
        """添加任务文件关联"""
        with self._get_conn() as conn:
            conn.execute("""
                INSERT OR IGNORE INTO task_files
                (task_id, file_md5, filename, file_ext, file_size, is_cached)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (task_id, file_md5, filename, file_ext, file_size, is_cached))

    def get_task_files(self, task_id: str) -> List[Dict]:
        """获取任务的所有文件"""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM task_files WHERE task_id = ?", (task_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def update_task_file_status(self, task_id: str, file_md5: str,
                                 status: str, progress: int) -> None:
        """更新任务中单个文件的状态"""
        with self._get_conn() as conn:
            conn.execute("""
                UPDATE task_files
                SET status = ?, progress = ?
                WHERE task_id = ? AND file_md5 = ?
            """, (status, progress, task_id, file_md5))

    def get_cached_files_for_task(self, task_id: str) -> List[Dict]:
        """获取任务中使用缓存的文件"""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM task_files WHERE task_id = ? AND is_cached = TRUE",
                (task_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    # ========== 批量检查 ==========

    def check_files_cache_batch(self, file_md5_list: List[str]) -> Dict[str, Dict]:
        """批量检查文件缓存状态"""
        result = {}
        with self._get_conn() as conn:
            placeholders = ",".join("?" * len(file_md5_list))
            rows = conn.execute(
                f"SELECT * FROM file_cache WHERE file_md5 IN ({placeholders})",
                file_md5_list
            ).fetchall()
            for row in rows:
                if row["status"] == "completed":
                    result[row["file_md5"]] = dict(row)
                    # 更新命中计数
                    conn.execute("""
                        UPDATE file_cache
                        SET hit_count = hit_count + 1, last_accessed_at = ?
                        WHERE file_md5 = ?
                    """, (datetime.now(), row["file_md5"]))
        return result

    # ========== 缓存统计与清理 ==========

    def get_cache_stats(self) -> Dict:
        """获取缓存统计信息"""
        with self._get_conn() as conn:
            file_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM file_cache WHERE status = 'completed'"
            ).fetchone()["cnt"]
            total_hits = conn.execute(
                "SELECT SUM(hit_count) as total FROM file_cache"
            ).fetchone()["total"] or 0
            task_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM task_cache WHERE status = 'completed'"
            ).fetchone()["cnt"]
            return {
                "cached_files": file_count,
                "total_hits": total_hits,
                "cached_tasks": task_count
            }

    def clean_expired_cache(self, expire_hours: int = 72) -> Dict:
        """清理过期缓存"""
        with self._get_conn() as conn:
            # 清理过期的文件缓存
            file_result = conn.execute("""
                DELETE FROM file_cache
                WHERE created_at < datetime('now', ? || ' hours')
            """, (f"-{expire_hours}",))
            file_deleted = file_result.rowcount

            # 清理过期的任务缓存
            task_result = conn.execute("""
                DELETE FROM task_cache
                WHERE created_at < datetime('now', ? || ' hours')
            """, (f"-{expire_hours}",))
            task_deleted = task_result.rowcount

            return {
                "deleted_files": file_deleted,
                "deleted_tasks": task_deleted
            }
