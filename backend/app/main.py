"""The web API. It also serves the built frontend, so one process runs the whole app."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote as urlquote

from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import auth, db, jobs, report
from .ai import reviewer
from .analysis import completeness, risk, schemes
from .analysis.extract import SUPPORTED, ocr_available, render_page
from .config import DATA, ROOT, settings

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init()
    auth.seed()
    jobs.start()
    yield
    jobs.stop()


app = FastAPI(title="DPR Shield", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.allowed_origins.split(",") if o.strip()],
                   allow_methods=["*"], allow_headers=["*"])
api = APIRouter(prefix="/api")

SAMPLES = ROOT / "samples"


class Login(BaseModel):
    email: str
    password: str


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class WhatIf(BaseModel):
    changes: list[str] = []


class Decision(BaseModel):
    decision: str = Field(pattern="^(forward|clarify|return)$")
    note: str = Field(min_length=3, max_length=2000)


# ------------------------------------------------------------ general

@api.get("/health")
def health():
    return {"status": "ok", "version": app.version, "demo": bool(settings.demo_users and db.one("SELECT 1 FROM users WHERE email=?", auth.DEMO[1][0]))}


@api.post("/login")
def login(body: Login):
    return auth.login(body.email, body.password)


@api.get("/me")
def me(user=Depends(auth.current)):
    return user


@api.get("/system")
def system(user=Depends(auth.current)):
    bench = DATA / "guard_benchmark.json"
    return {"ai": {"enabled": settings.llm_enabled, "provider": settings.llm_provider if settings.llm_enabled else None,
                   "model": settings.llm_name if settings.llm_enabled else None},
            "ocr": ocr_available(), "max_upload_mb": settings.max_upload_mb,
            "benchmark": json.loads(bench.read_text()) if bench.exists() else None,
            "checklist": {k: completeness.checklist()[k] for k in ("name", "source", "source_url", "as_of", "note")},
            "samples": sorted(p.name for p in SAMPLES.glob("*.pdf")) if SAMPLES.exists() else [],
            "demo_users": settings.demo_users}


@api.get("/schemes")
def scheme_library(user=Depends(auth.current)):
    return schemes.library()


# ------------------------------------------------------------ documents

def _doc(doc_id: str, ready: bool = False) -> dict:
    d = db.one("SELECT * FROM documents WHERE id=?", doc_id)
    if not d:
        raise HTTPException(404, "This document does not exist.")
    if ready and d["status"] != "done":
        raise HTTPException(409, "The analysis has not finished.")
    return d


def _summary(d: dict) -> dict:
    out = {k: d[k] for k in ("id", "filename", "ext", "size", "status", "stage", "error", "uploaded_by", "created_at", "seconds")}
    if d["status"] == "done":
        r = json.loads(d["result"])
        f = r["facts"]
        out |= {"title": (f["title"] or {}).get("value"), "state": f["location"]["state"], "sector": f["sector"],
                "cost": (f["total_cost"] or {}).get("display"), "completeness": r["completeness"]["score"],
                "risk": {"score": r["risk"]["score"], "level": r["risk"]["level"]}, "outcome": r["outcome"],
                "contradictions": sum(c["status"] == "fail" for c in r["consistency"]), "pages": r["pages"]}
        last = db.one("SELECT decision, decided_by, created_at FROM decisions WHERE document_id=? ORDER BY id DESC LIMIT 1", d["id"])
        out["decision"] = last
    return out


@api.get("/documents")
def list_documents(user=Depends(auth.current)):
    return [_summary(d) for d in db.all_("SELECT * FROM documents ORDER BY created_at DESC, rowid DESC")]


def _store(name: str, data: bytes, user: dict) -> dict:
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED:
        raise HTTPException(415, f"{name}: only PDF, DOCX and TXT files can be read.")
    if not data:
        raise HTTPException(422, f"{name} is empty.")
    if (ext == ".pdf" and b"%PDF-" not in data[:1024]) or (ext == ".docx" and data[:2] != b"PK"):
        raise HTTPException(422, f"{name} is not a real {ext[1:].upper()} file. Its contents do not match its name.")
    sha = hashlib.sha256(data).hexdigest()
    same = db.one("SELECT id FROM documents WHERE sha256=? AND status!='failed'", sha)
    if same:
        return {"id": same["id"], "filename": name, "duplicate": True}
    doc_id = uuid.uuid4().hex[:12]
    folder = settings.storage_dir / "files"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{doc_id}{ext}").write_bytes(data)
    db.run("INSERT INTO documents(id,filename,ext,size,sha256,status,uploaded_by,created_at) VALUES(?,?,?,?,?,?,?,?)",
           doc_id, name[:200], ext, len(data), sha, "queued", user["email"], db.now())
    jobs.submit(doc_id)
    return {"id": doc_id, "filename": name, "duplicate": False}


@api.post("/documents", status_code=201)
def upload(file: UploadFile = File(...), user=Depends(auth.need("reviewer"))):
    limit = settings.max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    return _store(Path(file.filename or "document").name, data, user)


@api.post("/samples/{name}", status_code=201)
def add_sample(name: str, user=Depends(auth.need("reviewer"))):
    match = next((p for p in SAMPLES.glob("*.pdf") if p.name == name), None) if SAMPLES.exists() else None
    if not match:
        raise HTTPException(404, "This sample does not exist.")
    return _store(match.name, match.read_bytes(), user)


@api.get("/documents/{doc_id}")
def get_document(doc_id: str, user=Depends(auth.current)):
    d = _doc(doc_id)
    out = _summary(d)
    if d["status"] == "done":
        out |= {"result": json.loads(d["result"]), "commentary": json.loads(d["commentary"]),
                "questions": [{**q, "answer": json.loads(q["answer"])} for q in db.all_("SELECT id,asked_by,question,answer,created_at FROM questions WHERE document_id=? ORDER BY id", doc_id)],
                "decisions": db.all_("SELECT id,decision,note,suggested,decided_by,created_at FROM decisions WHERE document_id=? ORDER BY id DESC", doc_id)}
    return out


@api.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, user=Depends(auth.current)):
    d = _doc(doc_id)
    if user["role"] != "admin" and not (user["role"] == "reviewer" and d["uploaded_by"] == user["email"]):
        raise HTTPException(403, "Only an admin or the person who uploaded this can delete it.")
    if d["status"] == "processing":
        raise HTTPException(409, "Wait for the analysis to finish before deleting.")
    db.run("DELETE FROM documents WHERE id=?", doc_id)
    jobs.file_path(d).unlink(missing_ok=True)
    jobs.forget(doc_id)


@api.post("/documents/{doc_id}/retry")
def retry(doc_id: str, user=Depends(auth.need("reviewer"))):
    d = _doc(doc_id)
    if d["status"] in ("queued", "processing"):
        raise HTTPException(409, "This document is already being analysed.")
    jobs.forget(doc_id)
    jobs.submit(doc_id)
    return {"id": doc_id}


@api.get("/documents/{doc_id}/pages/{number}")
def page(doc_id: str, number: int, quote: str = "", user=Depends(auth.current)):
    """A PDF page as a picture with the quote highlighted, or the text for other formats."""
    d = _doc(doc_id, ready=True)
    pages = json.loads(d["pages"])
    if not 1 <= number <= len(pages):
        raise HTTPException(404, "This page does not exist.")
    if d["ext"] != ".pdf":
        return {"text": pages[number - 1]["text"]}
    return Response(render_page(jobs.file_path(d), number, quote[:500]), media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


# ------------------------------------------------------------ review

@api.post("/documents/{doc_id}/questions")
def ask(doc_id: str, body: Question, user=Depends(auth.current)):
    _doc(doc_id, ready=True)
    answer = reviewer.answer(jobs.reader(doc_id), body.question)
    when = db.now()
    id_ = db.run("INSERT INTO questions(document_id,asked_by,question,answer,created_at) VALUES(?,?,?,?,?)",
                 doc_id, user["email"], body.question, json.dumps(answer, ensure_ascii=False), when)
    return {"id": id_, "asked_by": user["email"], "question": body.question, "answer": answer, "created_at": when}


@api.post("/documents/{doc_id}/what-if")
def what_if(doc_id: str, body: WhatIf, user=Depends(auth.current)):
    d = _doc(doc_id, ready=True)
    r = json.loads(d["result"])
    known = {l["id"] for l in risk.LEVERS}
    return risk.assess({"pages": json.loads(d["pages"])}, r["facts"], r["completeness"], r["consistency"], [c for c in body.changes if c in known])


@api.post("/documents/{doc_id}/decisions", status_code=201)
def decide(doc_id: str, body: Decision, user=Depends(auth.need("reviewer"))):
    d = _doc(doc_id, ready=True)
    suggested = json.loads(d["result"])["outcome"]["code"]
    db.run("INSERT INTO decisions(document_id,decision,note,suggested,decided_by,created_at) VALUES(?,?,?,?,?,?)",
           doc_id, body.decision, body.note.strip(), suggested, user["email"], db.now())
    return db.all_("SELECT id,decision,note,suggested,decided_by,created_at FROM decisions WHERE document_id=? ORDER BY id DESC", doc_id)


# ------------------------------------------------------------ exports

def _attach(name: str) -> dict:
    plain = re.sub(r"[^\w.-]+", "_", name, flags=re.ASCII)
    return {"Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{urlquote(name)}"}


@api.get("/documents/{doc_id}/report.pdf")
def report_pdf(doc_id: str, user=Depends(auth.current)):
    d = get_document(doc_id, user)
    if d["status"] != "done":
        raise HTTPException(409, "The analysis has not finished.")
    return Response(report.pdf(d), media_type="application/pdf", headers=_attach(f"Review - {Path(d['filename']).stem}.pdf"))


@api.get("/documents/{doc_id}/findings.csv")
def findings_csv(doc_id: str, user=Depends(auth.current)):
    r = json.loads(_doc(doc_id, ready=True)["result"])
    rows = [("Type", "Item", "Status", "Detail", "Clause", "Page", "Quote")]
    for i in r["completeness"]["items"]:
        ev = i["evidence"] or {}
        rows.append(("Checklist", i["title"], i["status"], i["note"] or "", i["clause"], ev.get("page", ""), ev.get("quote", "")))
    for c in r["consistency"]:
        ev = (c["evidence"] or [{}])[0]
        rows.append(("Consistency", c["title"], c["status"], c["detail"], "", ev.get("page", ""), ev.get("quote", "")))
    for cat in r["risk"]["categories"]:
        for f in cat["factors"]:
            ev = f["evidence"] or {}
            rows.append((f"Risk: {cat['id']}", f["title"], f"{f['points']} points", f["fix"], "", ev.get("page", ""), ev.get("quote", "")))
    buf = io.StringIO()
    # A leading quote stops spreadsheet apps from running document text as a formula.
    csv.writer(buf).writerows([[f"'{v}" if isinstance(v, str) and v[:1] in "=+-@\t" and len(v) > 1 else v for v in row] for row in rows])
    return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers=_attach("findings.csv"))


app.include_router(api)


@app.exception_handler(Exception)
async def unexpected(_, exc: Exception):
    logging.getLogger("app").exception("Unhandled error", exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on the server. The log has the details."}, 500)


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404, "Not found.")
    dist = settings.frontend_dist.resolve()
    file = (dist / path).resolve()
    if path and file.is_file() and file.is_relative_to(dist):
        return FileResponse(file)
    if (dist / "index.html").exists():
        return FileResponse(dist / "index.html")
    return JSONResponse({"detail": "The frontend is not built. Run 'npm run build' in frontend/, or open http://localhost:5173 in development."}, 404)
