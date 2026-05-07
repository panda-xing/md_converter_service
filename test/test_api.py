"""
API 测试脚本
测试文档转换服务的各个接口
"""
import os
import sys
import time
import requests
from pathlib import Path

# 服务地址
BASE_URL = "http://localhost:8003"

def test_health():
    """测试健康检查接口"""
    print("\n" + "=" * 50)
    print("测试健康检查接口")
    print("=" * 50)

    response = requests.get(f"{BASE_URL}/health")
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    return response.status_code == 200


def test_upload_file(file_path: str):
    """测试上传文件接口"""
    print("\n" + "=" * 50)
    print(f"测试上传文件: {file_path}")
    print("=" * 50)

    if not os.path.exists(file_path):
        print(f"文件不存在: {file_path}")
        return None

    with open(file_path, 'rb') as f:
        files = {'files': (os.path.basename(file_path), f)}
        response = requests.post(f"{BASE_URL}/api/upload", files=files)

    print(f"状态码: {response.status_code}")
    result = response.json()
    print(f"响应: {result}")

    if response.status_code == 200:
        return result.get('task_id')
    return None


def test_upload_multiple(file_paths: list):
    """测试上传多个文件"""
    print("\n" + "=" * 50)
    print(f"测试上传多个文件: {len(file_paths)} 个")
    print("=" * 50)

    files = []
    opened_files = []

    for fp in file_paths:
        if os.path.exists(fp):
            f = open(fp, 'rb')
            opened_files.append(f)
            files.append(('files', (os.path.basename(fp), f)))

    if not files:
        print("没有有效文件")
        return None

    response = requests.post(f"{BASE_URL}/api/upload", files=files)

    # 关闭文件
    for f in opened_files:
        f.close()

    print(f"状态码: {response.status_code}")
    result = response.json()
    print(f"响应: {result}")

    if response.status_code == 200:
        return result.get('task_id')
    return None


def test_get_task(task_id: str):
    """测试获取任务详情接口"""
    print("\n" + "=" * 50)
    print(f"测试获取任务详情: {task_id}")
    print("=" * 50)

    response = requests.get(f"{BASE_URL}/api/task/{task_id}")
    print(f"状态码: {response.status_code}")
    result = response.json()
    print(f"状态: {result.get('status')}")
    print(f"总文件数: {result.get('total_files')}")
    print(f"已完成: {result.get('completed_files')}")
    print(f"总体进度: {result.get('overall_progress')}%")

    if result.get('files'):
        print("\n文件列表:")
        for f in result['files']:
            status = f.get('status')
            progress = f.get('progress')
            filename = f.get('filename')
            cached = " (缓存)" if f.get('is_cached') else ""
            print(f"  - {filename}: {status} ({progress}%){cached}")

    return result


def test_get_progress(task_id: str):
    """测试获取进度接口"""
    response = requests.get(f"{BASE_URL}/api/task/{task_id}/progress")
    if response.status_code == 200:
        return response.json()
    return None


def wait_for_task(task_id: str, timeout: int = 600, interval: int = 5):
    """等待任务完成"""
    print(f"\n等待任务完成 (最长 {timeout} 秒)...")

    start_time = time.time()
    while time.time() - start_time < timeout:
        result = test_get_progress(task_id)
        if result:
            status = result.get('status')
            progress = result.get('overall_progress')
            print(f"  进度: {progress}% - 状态: {status}")

            if status in ['completed', 'failed', 'cancelled']:
                return status

        time.sleep(interval)

    return 'timeout'


def test_download(task_id: str, output_dir: str = "./test_output"):
    """测试下载结果接口"""
    print("\n" + "=" * 50)
    print(f"测试下载结果: {task_id}")
    print("=" * 50)

    response = requests.get(f"{BASE_URL}/api/task/{task_id}/download")

    if response.status_code == 200:
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, f"{task_id}.zip")

        with open(output_path, 'wb') as f:
            f.write(response.content)

        print(f"下载成功: {output_path}")
        print(f"文件大小: {len(response.content)} 字节")
        return output_path
    else:
        print(f"下载失败: {response.status_code}")
        print(response.json())
        return None


def test_cache_stats():
    """测试缓存统计接口"""
    print("\n" + "=" * 50)
    print("测试缓存统计接口")
    print("=" * 50)

    response = requests.get(f"{BASE_URL}/api/cache/stats")
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    return response.status_code == 200


def test_cancel_task(task_id: str):
    """测试取消任务接口"""
    print("\n" + "=" * 50)
    print(f"测试取消任务: {task_id}")
    print("=" * 50)

    response = requests.post(f"{BASE_URL}/api/task/{task_id}/cancel")
    print(f"状态码: {response.status_code}")
    print(f"响应: {response.json()}")
    return response.status_code == 200


def main():
    """主测试流程"""
    print("=" * 60)
    print("文档转换服务 API 测试")
    print("=" * 60)

    # 1. 测试健康检查
    if not test_health():
        print("\n服务未启动，请先运行服务:")
        print("  cd converter_service")
        print("  python -m uvicorn main:app --reload")
        return

    # 2. 测试缓存统计
    test_cache_stats()

    # 3. 测试上传单个 PDF 文件
    test_files = []

    # 查找测试文件
    pdf_dir = Path("../pdf")
    if pdf_dir.exists():
        pdf_files = list(pdf_dir.glob("*.pdf"))
        if pdf_files:
            test_files.append(str(pdf_files[0]))

    # 如果没有找到 PDF，使用用户指定的文件
    if not test_files:
        print("\n请输入要测试的文件路径（PDF/Word/PPT）:")
        user_input = input().strip()
        if user_input and os.path.exists(user_input):
            test_files.append(user_input)

    if not test_files:
        print("\n未找到测试文件，跳过上传测试")
        return

    # 4. 上传文件
    task_id = test_upload_file(test_files[0])
    if not task_id:
        print("上传失败")
        return

    # 5. 查询任务状态
    test_get_task(task_id)

    # 6. 等待任务完成
    final_status = wait_for_task(task_id, timeout=300, interval=10)
    print(f"\n最终状态: {final_status}")

    # 7. 再次查询任务详情
    test_get_task(task_id)

    # 8. 下载结果
    if final_status == 'completed':
        test_download(task_id)

    # 9. 测试缓存统计（应该有缓存）
    test_cache_stats()

    # 10. 再次上传相同文件，测试缓存命中
    print("\n" + "=" * 50)
    print("测试缓存命中")
    print("=" * 50)
    task_id2 = test_upload_file(test_files[0])
    if task_id2:
        test_get_task(task_id2)

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)


if __name__ == "__main__":
    # 可以通过命令行参数指定测试文件
    if len(sys.argv) > 1:
        test_file = sys.argv[1]
        if os.path.exists(test_file):
            print(f"测试文件: {test_file}")
            task_id = test_upload_file(test_file)
            if task_id:
                final_status = wait_for_task(task_id, timeout=300, interval=10)
                if final_status == 'completed':
                    test_download(task_id)
    else:
        main()
