"""
执行 MinerU 命令的脚本
实时显示命令行进度
"""

import os
import glob
import subprocess
from pathlib import Path

# ==================== 配置参数 ====================
MINERU_EXE = r"C:\ProgramData\miniconda3\envs\mineru\Scripts\mineru.exe"  # mineru可执行文件

# 输入文件/模式列表，支持：
# - 具体文件: r"pdf\week1_xxx.pdf"
# - 通配符模式: r"pdf\week1*.pdf" 或 r"pdf\week1*"
INPUT_PATTERNS = [
    # r"pdf\week1*",      # 匹配所有 week1 开头的文件
    # r"pdf\week2*.pdf",  # 匹配 week2 开头的 pdf
    # r"pdf\week3*.pdf",       # 匹配所有 pdf
    r"pdf\test.pdf"
]

OUTPUT_DIR = r"docs"    # 输出目录
# ================================================


def resolve_files(patterns: list) -> list:
    """解析文件模式，返回匹配的PDF文件列表"""
    files = []
    for pattern in patterns:
        pattern = os.path.abspath(pattern)

        # 如果没有扩展名，自动添加 .pdf
        if not Path(pattern).suffix:
            pattern = pattern + "*.pdf"
        elif Path(pattern).suffix == '.*':
            pattern = str(Path(pattern).with_suffix('.pdf'))

        matched = glob.glob(pattern)
        files.extend(sorted(matched))

    # 去重并排序
    return sorted(set(files))


def run_mineru(input_file: str, output_dir: str) -> bool:
    """执行mineru命令并实时显示进度"""
    input_file = os.path.abspath(input_file)
    output_dir = os.path.abspath(output_dir)

    if not os.path.exists(input_file):
        print(f"文件不存在: {input_file}")
        return False

    os.makedirs(output_dir, exist_ok=True)

    # 执行mineru命令
    cmd = [MINERU_EXE, "-p", input_file, "-o", output_dir]
    print(f"执行命令: {' '.join(cmd)}\n")
    print("=" * 50)

    try:
        # 使用 Popen 实时输出
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            bufsize=1,  # 行缓冲
            universal_newlines=True
        )

        # 实时读取并打印输出
        for line in process.stdout:
            print(line, end='')

        process.wait()

        if process.returncode == 0:
            print("=" * 50)
            print(f"✓ 完成: {Path(input_file).name}")
            return True
        else:
            print(f"✗ 失败，退出码: {process.returncode}")
            return False

    except FileNotFoundError:
        print(f"未找到mineru: {MINERU_EXE}")
        return False
    except Exception as e:
        print(f"执行出错: {e}")
        return False


def main():
    files = resolve_files(INPUT_PATTERNS)

    if not files:
        print("未找到匹配的文件")
        print(f"搜索模式: {INPUT_PATTERNS}")
        return

    print(f"找到 {len(files)} 个文件:")
    for f in files:
        print(f"  - {Path(f).name}")
    print()

    success = 0
    for i, input_file in enumerate(files, 1):
        print(f"[{i}/{len(files)}] 处理: {Path(input_file).name}\n")
        if run_mineru(input_file, OUTPUT_DIR):
            success += 1

    print(f"\n{'=' * 50}")
    print(f"全部完成: {success}/{len(files)} 个文件处理成功")
    print(f"输出目录: {os.path.abspath(OUTPUT_DIR)}")


if __name__ == '__main__':
    main()
