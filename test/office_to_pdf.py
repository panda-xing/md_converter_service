"""
PPT/Word 转 PDF 无损转换脚本
支持两种方式：
1. Windows + Microsoft Office (COM接口，推荐)
2. LibreOffice (跨平台)
"""

import os
import sys
import re
import subprocess
from pathlib import Path

# ==================== 配置参数 ====================
INPUT_DIR = r"test"      # 输入目录
OUTPUT_DIR = r"pdf"               # 输出目录
METHOD = "auto"                   # 转换方式: auto, office, libreoffice
# ================================================


def convert_with_office_com(input_path: str, output_path: str) -> bool:
    """使用 Microsoft Office COM 接口转换 (仅Windows)"""
    if sys.platform != 'win32':
        return False

    try:
        import win32com.client
    except ImportError:
        print("请安装: pip install pywin32")
        return False

    input_path = os.path.abspath(input_path)

    ext = Path(input_path).suffix.lower()
    word_exts = ['.doc', '.docx', '.docm', '.dot', '.dotx', '.dotm']
    ppt_exts = ['.ppt', '.pptx', '.pptm', '.pot', '.potx', '.potm', '.pps', '.ppsx', '.ppsm']

    try:
        if ext in word_exts:
            word = win32com.client.Dispatch('Word.Application')
            word.Visible = False
            doc = word.Documents.Open(input_path)
            doc.SaveAs(output_path, FileFormat=17)  # wdFormatPDF
            doc.Close()
            word.Quit()
            return True

        elif ext in ppt_exts:
            ppt = win32com.client.Dispatch('PowerPoint.Application')
            presentation = ppt.Presentations.Open(input_path, WithWindow=False)
            presentation.SaveAs(output_path, FileFormat=32)  # ppSaveAsPDF
            presentation.Close()
            ppt.Quit()
            return True

    except Exception as e:
        print(f"  转换失败: {e}")
        return False

    return False


def convert_with_libreoffice(input_path: str, output_path: str) -> bool:
    """使用 LibreOffice 命令行转换"""
    libreoffice_paths = [
        'libreoffice', 'soffice',
        r'C:\Program Files\LibreOffice\program\soffice.exe',
        r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
        '/usr/bin/libreoffice', '/usr/bin/soffice',
        '/Applications/LibreOffice.app/Contents/MacOS/soffice',
    ]

    libreoffice_cmd = None
    for path in libreoffice_paths:
        if os.path.exists(path):
            libreoffice_cmd = path
            break
        try:
            subprocess.run(['where', path], capture_output=True, check=True)
            libreoffice_cmd = path
            break
        except:
            continue

    if not libreoffice_cmd:
        print("  未找到LibreOffice")
        return False

    try:
        output_dir = os.path.dirname(output_path)
        cmd = [libreoffice_cmd, '--headless', '--convert-to', 'pdf',
               '--outdir', output_dir, os.path.abspath(input_path)]
        subprocess.run(cmd, capture_output=True, text=True, timeout=120)

        # LibreOffice输出的是原文件名，需要重命名
        original_output = os.path.join(output_dir, Path(input_path).stem + '.pdf')
        if original_output != output_path and os.path.exists(original_output):
            os.rename(original_output, output_path)

        return os.path.exists(output_path)
    except Exception as e:
        print(f"  转换失败: {e}")
        return False


def extract_week_prefix(directory: str) -> str:
    """从目录名提取 week+数字 前缀，如 'week1基本介绍' → 'week1'"""
    dir_name = Path(directory).name
    match = re.match(r'(week\d+)', dir_name, re.IGNORECASE)
    return match.group(1) if match else ''


def convert_file(input_path: str, output_path: str, method: str) -> bool:
    """转换单个文件"""
    if method == 'office':
        return convert_with_office_com(input_path, output_path)
    elif method == 'libreoffice':
        return convert_with_libreoffice(input_path, output_path)
    else:  # auto
        if sys.platform == 'win32' and convert_with_office_com(input_path, output_path):
            return True
        return convert_with_libreoffice(input_path, output_path)


def find_convertible_files(directory: str) -> list:
    """递归查找所有可转换的文件"""
    valid_exts = {'.doc', '.docx', '.docm', '.dot', '.dotx', '.dotm',
                  '.ppt', '.pptx', '.pptm', '.pot', '.potx', '.potm',
                  '.pps', '.ppsx', '.ppsm'}

    files = []
    for root, _, filenames in os.walk(directory):
        for f in filenames:
            if Path(f).suffix.lower() in valid_exts:
                files.append(os.path.join(root, f))
    return files


def main():
    input_dir = os.path.abspath(INPUT_DIR)
    output_dir = os.path.abspath(OUTPUT_DIR)

    if not os.path.isdir(input_dir):
        print(f"输入目录不存在: {input_dir}")
        return

    os.makedirs(output_dir, exist_ok=True)

    # 提取week前缀
    prefix = extract_week_prefix(input_dir)

    files = find_convertible_files(input_dir)
    if not files:
        print("未找到可转换的文件")
        return

    print(f"找到 {len(files)} 个文件待转换")
    if prefix:
        print(f"输出文件前缀: {prefix}_\n")
    else:
        print()

    success = 0
    for f in files:
        stem = Path(f).stem
        if prefix:
            output_name = f"{prefix}_{stem}.pdf"
        else:
            output_name = f"{stem}.pdf"
        output_path = os.path.join(output_dir, output_name)

        print(f"转换: {Path(f).name} → {output_name}")
        if convert_file(f, output_path, METHOD):
            print(f"  ✓ 成功")
            success += 1
        else:
            print(f"  ✗ 失败")

    print(f"\n完成: {success}/{len(files)} 个文件转换成功")
    print(f"输出目录: {output_dir}")


if __name__ == '__main__':
    main()