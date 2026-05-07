"""
缓存清理脚本
清除所有缓存数据，包括：
- 数据库缓存记录
- 文件缓存目录
- 任务结果目录
- 临时文件目录
"""
import os
import shutil
import sqlite3
from pathlib import Path


def get_storage_paths():
    """获取存储路径"""
    base_dir = Path(__file__).parent
    storage_dir = base_dir / "storage"
    return {
        "cache_db": storage_dir / "cache.db",
        "cache_dir": storage_dir / "cache",
        "results_dir": storage_dir / "results",
        "tasks_dir": storage_dir / "tasks",
        "uploads_dir": storage_dir / "uploads",
    }


def clear_database(db_path: Path) -> dict:
    """清除数据库缓存"""
    if not db_path.exists():
        return {"status": "skipped", "message": "数据库不存在"}

    try:
        conn = sqlite3.connect(str(db_path))
        cursor = conn.cursor()

        # 获取清除前的统计
        cursor.execute("SELECT COUNT(*) FROM file_cache")
        file_count = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM task_cache")
        task_count = cursor.fetchone()[0]

        # 清除所有缓存表
        cursor.execute("DELETE FROM file_cache")
        cursor.execute("DELETE FROM task_cache")
        cursor.execute("DELETE FROM task_files")

        conn.commit()
        conn.close()

        return {
            "status": "success",
            "message": f"已清除 {file_count} 个文件缓存, {task_count} 个任务缓存"
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def clear_directory(dir_path: Path, name: str) -> dict:
    """清除目录"""
    if not dir_path.exists():
        return {"status": "skipped", "message": f"{name} 目录不存在"}

    try:
        # 计算目录大小
        total_size = 0
        file_count = 0
        for root, dirs, files in os.walk(dir_path):
            for f in files:
                file_path = os.path.join(root, f)
                total_size += os.path.getsize(file_path)
                file_count += 1

        # 清除目录内容（保留目录本身）
        for item in dir_path.iterdir():
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()

        size_mb = total_size / (1024 * 1024)
        return {
            "status": "success",
            "message": f"已清除 {file_count} 个文件, 释放 {size_mb:.2f} MB"
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


def format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} TB"


def main():
    """主函数"""
    print("=" * 60)
    print("缓存清理工具")
    print("=" * 60)

    paths = get_storage_paths()
    results = {}
    total_freed = 0

    # 1. 清除数据库缓存
    print("\n[1/5] 清除数据库缓存...")
    result = clear_database(paths["cache_db"])
    results["数据库"] = result
    print(f"  {result['message']}")

    # 2. 清除文件缓存目录
    print("\n[2/5] 清除文件缓存目录...")
    result = clear_directory(paths["cache_dir"], "cache")
    results["文件缓存"] = result
    print(f"  {result['message']}")

    # 3. 清除结果目录
    print("\n[3/5] 清除结果目录...")
    result = clear_directory(paths["results_dir"], "results")
    results["结果"] = result
    print(f"  {result['message']}")

    # 4. 清除临时任务目录
    print("\n[4/5] 清除临时任务目录...")
    result = clear_directory(paths["tasks_dir"], "tasks")
    results["临时任务"] = result
    print(f"  {result['message']}")

    # 5. 清除上传目录
    print("\n[5/5] 清除上传目录...")
    result = clear_directory(paths["uploads_dir"], "uploads")
    results["上传"] = result
    print(f"  {result['message']}")

    # 统计结果
    print("\n" + "=" * 60)
    print("清理完成")
    print("=" * 60)

    success_count = sum(1 for r in results.values() if r["status"] == "success")
    error_count = sum(1 for r in results.values() if r["status"] == "error")

    print(f"\n成功: {success_count}, 错误: {error_count}")

    for name, result in results.items():
        status_icon = "[OK]" if result["status"] == "success" else "[X]" if result["status"] == "error" else "[-]"
        print(f"  {status_icon} {name}: {result['message']}")


if __name__ == "__main__":
    main()
