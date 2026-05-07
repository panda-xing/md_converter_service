# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A FastAPI-based document conversion service that converts Office documents (Word/PPT) and PDFs to Markdown. The service uses MinerU for PDF-to-Markdown conversion and Microsoft Office COM/LibreOffice for Office-to-PDF conversion.

## Commands

### Run the server
```bash
python run_server.py
```
Server runs on port 8003 by default.

### Run with uvicorn directly
```bash
uvicorn converter_service.main:app --host 0.0.0.0 --port 8000
```

### Install dependencies
```bash
pip install -r requirements.txt
```

## Architecture

### Core Components

- **TaskManager** ([core/task_manager.py](core/task_manager.py)): Singleton that orchestrates task lifecycle. Manages task creation, execution, and result packaging.
- **TaskQueue** ([core/task_queue.py](core/task_queue.py)): FIFO queue ensuring MinerU executes serially (MinerU doesn't support parallel processing).
- **TaskExecutor** ([core/task_executor.py](core/task_executor.py)): Executes file conversion tasks with two-step pipeline: Office→PDF→Markdown.
- **CacheManager** ([cache/cache_manager.py](cache/cache_manager.py)): SQLite-based caching system for files and tasks. Uses MD5 for file deduplication.

### Conversion Pipeline

1. **Upload**: Files uploaded via `/api/upload`, stored in `storage/uploads/{task_id}/`
2. **Queue**: Tasks queued in TaskQueue, processed serially
3. **Conversion**:
   - Office files → PDF (via Office COM or LibreOffice)
   - PDF → Markdown (via MinerU executable)
4. **Packaging**: Results zipped in `storage/results/{task_id}/`
5. **Cleanup**: Temporary files removed after completion

### API Endpoints

- `POST /api/upload` - Upload files and create conversion task
- `GET /api/task/{task_id}` - Get task details
- `GET /api/task/{task_id}/progress` - Get conversion progress
- `GET /api/task/{task_id}/download` - Download result ZIP
- `POST /api/task/{task_id}/cancel` - Cancel a task
- `GET /api/cache/stats` - Get cache statistics

### Supported File Types

- **Word**: .doc, .docx, .docm, .dot, .dotx, .dotm
- **PPT**: .ppt, .pptx, .pptm, .pot, .potx, .potm, .pps, .ppsx, .ppsm
- **PDF**: .pdf
- **Archives**: .zip, .rar, .7z (extracts and processes convertible files inside)

### Key Configuration ([config.py](config.py))

Configuration via environment variables or `.env` file:
- `MINERU_EXE`: Path to MinerU executable (defaults to conda env path)
- `MINERU_TIMEOUT`: PDF conversion timeout (default: 1800s)
- `OFFICE_METHOD`: Conversion method - `auto`, `office`, or `libreoffice`
- `CACHE_EXPIRE_HOURS`: Cache retention period (default: 72h)

### Progress Tracking

MinerU progress is parsed from stdout logs via `MinerUProgressParser` in [converters/pdf_to_md.py](converters/pdf_to_md.py). Stages: init → predict → MFD → MFR → OCR → complete.

## Development Notes

### Singleton Pattern

TaskManager uses singleton pattern. Access via `TaskManager()` - the same instance is returned across all API routes.

### Async Processing

The service uses async/await throughout. MinerU subprocess runs via `asyncio.create_subprocess_exec` for non-blocking I/O.

### Windows-specific

- Office COM conversion only works on Windows
- `run_server.py` sets `multiprocessing.set_start_method('spawn')` required for Windows

### Adding New Converters

1. Create converter class in `converters/` implementing the conversion logic
2. Add progress callback support for real-time progress updates
3. Register in `converters/__init__.py`
4. Integrate into `TaskExecutor.execute_file_task()`
