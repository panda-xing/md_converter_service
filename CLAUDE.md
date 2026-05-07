# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A FastAPI-based document conversion service that converts Office documents (Word/PPT) and PDFs to Markdown. The service uses MinerU for PDF-to-Markdown conversion and Microsoft Office COM/LibreOffice for Office-to-PDF conversion.

Uses independent subprocess (multiprocessing) for GPU task execution to ensure reliable GPU resource release.

## Commands

### Run the server
```bash
python run_server.py
```
Server runs on port 8003 by default.

### Install dependencies
```bash
pip install -r requirements.txt
```

### Clear cache
```bash
python clear_cache.py
```

### Run tests
```bash
python test/test_api.py
```

## Architecture

### Core Components

- **TaskManager** ([core/task_manager.py](core/task_manager.py)): Singleton that orchestrates task lifecycle. Uses GPUTaskScheduler for task execution.
- **GPUTaskScheduler** ([core/gpu_scheduler.py](core/gpu_scheduler.py)): Manages Worker process, handles task submission, progress monitoring, and task cancellation.
- **Worker Process** ([core/worker_process.py](core/worker_process.py)): Independent subprocess that executes file conversion. Ensures GPU resources are released when process exits.
- **TaskQueue** ([core/task_queue.py](core/task_queue.py)): FIFO queue ensuring tasks execute serially.
- **CacheManager** ([cache/cache_manager.py](cache/cache_manager.py)): SQLite-based caching system. Results stored in `storage/cache/{file_md5}/`.
- **ProcessManager** ([core/process_manager.py](core/process_manager.py)): Cross-platform process tree management for task cancellation.

### Conversion Pipeline

1. **Upload**: Files uploaded via `/api/upload`, stored in `storage/uploads/{task_id}/`
2. **Queue**: Tasks queued in TaskQueue, processed serially
3. **Conversion** (in Worker subprocess):
   - Office files → PDF (via Office COM or LibreOffice)
   - PDF → Markdown (via MinerU executable)
4. **Caching**: Results saved to `storage/cache/{file_md5}/` for deduplication
5. **Packaging**: Results zipped in `storage/results/{task_id}/`
6. **Cleanup**: Temporary files removed after completion

### API Endpoints

- `POST /api/upload` - Upload files and create conversion task
- `GET /api/task/{task_id}` - Get task details
- `GET /api/task/{task_id}/progress` - Get conversion progress
- `GET /api/task/{task_id}/download` - Download result ZIP
- `POST /api/task/{task_id}/cancel` - Cancel a task (kills worker process)
- `GET /api/cache/stats` - Get cache statistics

### Supported File Types

- **Word**: .doc, .docx, .docm, .dot, .dotx, .dotm
- **PPT**: .ppt, .pptx, .pptm, .pot, .potx, .potm, .pps, .ppsx, .ppsm
- **PDF**: .pdf
- **Archives**: .zip, .rar, .7z (extracts and processes convertible files inside)

### Key Configuration ([config.py](config.py))

Configuration via environment variables or `.env` file:
- `MINERU_EXE`: Path to MinerU executable
- `MINERU_TIMEOUT`: PDF conversion timeout (default: 1800s)
- `OFFICE_METHOD`: Conversion method - `auto`, `office`, or `libreoffice`
- `CACHE_EXPIRE_HOURS`: Cache retention period (default: 72h)

### Storage Directories

- `storage/cache/` - Persistent file cache (by MD5)
- `storage/results/` - Task result ZIPs
- `storage/tasks/` - Temporary task files (cleaned after completion)
- `storage/uploads/` - Uploaded files (cleaned after processing)

## Development Notes

### Import Style

Use absolute imports (`from converter_service.xxx import`) instead of relative imports (`from ..xxx import`). This ensures modules load correctly in Worker subprocess.

### Task Cancellation

When a task is cancelled:
1. Send `CANCEL` command via control queue
2. If worker doesn't respond in 0.5s, kill process tree via `taskkill /F /T /PID` (Windows)
3. Restart worker process

### Singleton Pattern

TaskManager uses singleton pattern. Access via `TaskManager()` - the same instance is returned across all API routes.

### Windows-specific

- Office COM conversion only works on Windows
- `run_server.py` sets `multiprocessing.set_start_method('spawn')` required for Windows

### Adding New Converters

1. Create converter class in `converters/` with progress callback support
2. Register in `converters/__init__.py`
3. Integrate into `worker_process._execute_task()`
