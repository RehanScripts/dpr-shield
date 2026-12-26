"""Background analysis of uploaded files."""
from __future__ import annotations

import json
import logging
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import db
from .ai.reviewer import Reader, commentary
from .analysis import engine
from .analysis.extract import ExtractionError, extract
from .config import settings

log = logging.getLogger(__name__)
_pool: ThreadPoolExecutor | None = None
_readers: OrderedDict[str, Reader] = OrderedDict()


def start() -> None:
    """Start the workers and pick up anything a restart interrupted."""
    global _pool
    _pool = ThreadPoolExecutor(settings.workers, thread_name_prefix="dpr")
    for d in db.all_("SELECT id FROM documents WHERE status IN ('queued','processing')"):
        submit(d["id"])


def stop() -> None:
    if _pool:
        _pool.shutdown(wait=False, cancel_futures=True)


def submit(doc_id: str) -> None:
    db.set_doc(doc_id, status="queued", stage="Waiting", error=None)
    _pool.submit(process, doc_id)


def file_path(doc: dict) -> Path:
    return settings.storage_dir / "files" / f"{doc['id']}{doc['ext']}"


def process(doc_id: str) -> None:
    doc = db.one("SELECT * FROM documents WHERE id=?", doc_id)
    if not doc:
        return
    t = time.time()
    try:
        db.set_doc(doc_id, status="processing", stage="Reading the document")
        content = extract(file_path(doc))
        db.set_doc(doc_id, stage="Checking figures and guideline items")
        result = engine.analyse(content)
        pages = [{"n": p["n"], "text": p["text"], "sentences": p["sentences"], "ocr": p["ocr"]} for p in content["pages"]]
        db.set_doc(doc_id, stage="Writing the summary", pages=pages, result=result)
        reader = Reader(pages)
        notes = commentary(reader, (result["facts"]["title"] or {}).get("value", doc["filename"]))
        db.set_doc(doc_id, commentary=notes, status="done", stage=None, seconds=round(time.time() - t, 1))
    except ExtractionError as exc:
        db.set_doc(doc_id, status="failed", stage=None, error=str(exc))
    except Exception:
        log.exception("Analysis of %s failed", doc_id)
        db.set_doc(doc_id, status="failed", stage=None, error="The analysis stopped because of an internal error. The server log has the details.")


def reader(doc_id: str) -> Reader:
    if doc_id not in _readers:
        row = db.one("SELECT pages FROM documents WHERE id=?", doc_id)
        _readers[doc_id] = Reader(json.loads(row["pages"]))
        while len(_readers) > 8:
            _readers.popitem(last=False)
    _readers.move_to_end(doc_id)
    return _readers[doc_id]


def forget(doc_id: str) -> None:
    _readers.pop(doc_id, None)
