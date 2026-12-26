"""Turn an uploaded file into pages of text, visual rows and headings.

A page is {n, text, rows, ocr, images}. A row is one visual line split into
cells wherever there is a wide horizontal gap, which is enough to read cost
tables without needing ruled borders.
"""
from __future__ import annotations

import io
import re
import shutil
from pathlib import Path

import pymupdf

from ..config import settings

SUPPORTED = {".pdf", ".docx", ".txt"}


class ExtractionError(ValueError):
    """The file cannot be read. The message is shown to the user."""


def extract(path: Path) -> dict:
    ext = path.suffix.lower()
    if ext == ".pdf":
        doc = _pdf(path)
    elif ext == ".docx":
        doc = _docx(path)
    elif ext == ".txt":
        doc = _txt(path)
    else:
        raise ExtractionError("Only PDF, DOCX and TXT files can be read.")
    if sum(len(p["text"]) for p in doc["pages"]) < 200:
        raise ExtractionError(
            "Almost no text was found. If this is a scan, install Tesseract OCR on the server and upload it again."
            if not ocr_available() else
            "Almost no text was found, even after OCR. Check that the file is not blank or a very faint scan."
        )
    return doc


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


# ---------------------------------------------------------------- PDF

def _pdf(path: Path) -> dict:
    try:
        pdf = pymupdf.open(path)
    except Exception as exc:
        raise ExtractionError("This file is not a valid PDF. Export it again and retry.") from exc
    if pdf.needs_pass:
        raise ExtractionError("This PDF is password protected. Remove the password and upload it again.")
    if len(pdf) > settings.max_pages:
        raise ExtractionError(f"This PDF has {len(pdf)} pages. The limit is {settings.max_pages}.")

    pages, sizes, ocr_used, skipped = [], {}, 0, []
    for index, page in enumerate(pdf):
        spans = _spans(page)
        images = len(page.get_images())
        ocr = False
        if sum(len(s["text"]) for s in spans) < 40 and images:
            if ocr_available() and ocr_used < settings.ocr_max_pages:
                spans, ocr, ocr_used = _ocr(page), True, ocr_used + 1
            else:
                skipped.append(index + 1)
        rows = _rows(spans)
        for r in rows:
            size = round(r["size"], 1)
            sizes[size] = sizes.get(size, 0) + len(r["text"])
        pages.append({"n": index + 1, "rows": rows, "ocr": ocr, "images": images})
    body = max(sizes, key=sizes.get) if sizes else 10
    return _finish(pages, body, skipped)


def _spans(page) -> list[dict]:
    out = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                if s["text"].strip():
                    x0, y0, x1, y1 = s["bbox"]
                    out.append({"text": s["text"].strip(), "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                                "size": s["size"], "bold": bool(s["flags"] & 16)})
    return out


def _ocr(page) -> list[dict]:
    import pytesseract
    from PIL import Image

    zoom = 200 / 72
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY)
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    installed = set(pytesseract.get_languages())
    lang = "+".join(l for l in ("eng", "hin", "asm") if l in installed) or "eng"
    d = pytesseract.image_to_data(image, lang=lang, output_type=pytesseract.Output.DICT)
    out = []
    for i, text in enumerate(d["text"]):
        if text.strip() and float(d["conf"][i]) > 30:
            x, y, w, h = (d[k][i] / zoom for k in ("left", "top", "width", "height"))
            out.append({"text": text.strip(), "x0": x, "x1": x + w, "y0": y, "y1": y + h, "size": 10.0, "bold": False})
    return out


def _rows(spans: list[dict]) -> list[dict]:
    rows: list[list[dict]] = []
    for s in sorted(spans, key=lambda s: (s["y0"] + s["y1"]) / 2):
        mid = (s["y0"] + s["y1"]) / 2
        if rows and rows[-1][0]["y0"] <= mid <= rows[-1][0]["y1"]:
            rows[-1].append(s)
        else:
            rows.append([s])
    out = []
    for row in rows:
        row.sort(key=lambda s: s["x0"])
        cells, last = [row[0]["text"]], row[0]
        for s in row[1:]:
            gap = s["x0"] - last["x1"]
            if gap > 1.0 * s["size"]:
                cells.append(s["text"])
            else:
                cells[-1] += ("" if gap < 0.12 * s["size"] else " ") + s["text"]
            last = s
        out.append({"cells": cells, "text": "  ".join(cells),
                    "size": max(s["size"] for s in row), "bold": all(s["bold"] for s in row)})
    return out


# ---------------------------------------------------------------- DOCX and TXT

def _docx(path: Path) -> dict:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        d = docx.Document(str(path))
    except Exception as exc:
        raise ExtractionError("This file is not a valid Word document. Save it as .docx again and retry.") from exc
    rows = []
    for el in d.element.body.iterchildren():
        if el.tag.endswith("}p"):
            p = Paragraph(el, d)
            if p.text.strip():
                head = (p.style.name or "").lower().startswith(("heading", "title"))
                rows.append(_row([p.text.strip()], head))
        elif el.tag.endswith("}tbl"):
            for r in Table(el, d).rows:
                cells = [c.text.strip() for c in r.cells if c.text.strip()]
                if cells:
                    rows.append(_row(cells, False))
    return _finish(_paginate(rows), 10, [])


def _txt(path: Path) -> dict:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeError:
            continue
    rows = [_row([c for c in re.split(r"\t+| {3,}|\s*\|\s*", line.strip()) if c], False)
            for line in text.splitlines() if line.strip(" |-\t")]
    return _finish(_paginate([r for r in rows if r["cells"]]), 10, [])


def _row(cells: list[str], heading: bool) -> dict:
    return {"cells": cells, "text": "  ".join(cells), "size": 14.0 if heading else 10.0, "bold": heading}


def _paginate(rows: list[dict], limit: int = 3000) -> list[dict]:
    """Word and text files have no fixed pages, so cut them into parts of about one page."""
    pages, current, length = [], [], 0
    for r in rows:
        if current and length + len(r["text"]) > limit:
            pages.append(current)
            current, length = [], 0
        current.append(r)
        length += len(r["text"])
    pages.append(current)
    return [{"n": i + 1, "rows": r, "ocr": False, "images": 0} for i, r in enumerate(pages)]


# ---------------------------------------------------------------- shared

_NUMBERED = re.compile(r"^(chapter\s+)?\d{1,2}(\.\d{1,2}){0,3}[.)]?\s+[A-Z]", re.I)


def _finish(pages: list[dict], body: float, skipped: list[int]) -> dict:
    headings = []
    for p in pages:
        for r in p["rows"]:
            words = r["text"].split()
            short = 0 < len(words) <= 14 and not r["text"].endswith((".", ",", ";")) and len(r["cells"]) == 1
            r["heading"] = short and (r["size"] > body * 1.12 or r["bold"] or bool(_NUMBERED.match(r["text"])))
            if r["heading"]:
                headings.append({"page": p["n"], "text": r["text"], "size": r["size"]})
        p["text"] = "\n".join(r["text"] for r in p["rows"])
        p["sentences"] = _sentences(p["rows"])
    return {"pages": pages, "headings": headings, "skipped_pages": skipped}


_ABBR = re.compile(r"\b(Rs|No|Nos|Dr|Mr|Mrs|Smt|Shri|Sl|St|vs|viz|etc|approx|Fig|Ref|Cl|Sec|Dist|Govt|Ltd|Pvt|Cr|i\.e|e\.g)\.$", re.I)


def _sentences(rows: list[dict]) -> list[str]:
    """Rejoin wrapped lines, keep table rows and headings apart, then split into sentences."""
    blocks, buf = [], []

    def flush():
        if buf:
            blocks.append(" ".join(buf))
            buf.clear()

    for r in rows:
        if r["heading"] or len(r["cells"]) > 1:
            flush()
            blocks.append(r["text"])
        else:
            buf.append(r["text"])
    flush()

    out = []
    for block in blocks:
        start = 0
        for m in re.finditer(r"[.!?।]\s+(?=[A-Z0-9₹\"'(\u0900-\u09ff•])", block):
            piece = block[start:m.end()].strip()
            if _ABBR.search(piece):
                continue
            out.append(piece)
            start = m.end()
        tail = block[start:].strip()
        if tail:
            out.append(tail)
    return out


# ---------------------------------------------------------------- page pictures

def render_page(path: Path, number: int, quote: str = "", width: int = 1100) -> bytes:
    """PNG of one page with the quoted text highlighted."""
    with pymupdf.open(path) as pdf:
        page = pdf[number - 1]
        for rect in _locate(page, quote):
            annot = page.add_highlight_annot(rect)
            annot.set_colors(stroke=(1, 0.87, 0.25))
            annot.update()
        zoom = width / page.rect.width
        return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


def _norm(word: str) -> str:
    return re.sub(r"[^\w₹%]", "", word).lower()


def _locate(page, quote: str) -> list:
    """Find the quote as a run of words, allowing for words we did not extract."""
    target = [w for w in map(_norm, quote.split()) if w]
    if not target:
        return []
    words = sorted(page.get_text("words"), key=lambda w: (round((w[1] + w[3]) / 2 / 4), w[0]))
    tokens = [_norm(w[4]) for w in words]
    best, best_hits = [], 0
    for start in (i for i, t in enumerate(tokens) if t in target[:3]):
        window = range(start, min(len(tokens), start + len(target) + 6))
        need = list(target)
        hits = []
        for i in window:
            if tokens[i] in need:
                need.remove(tokens[i])
                hits.append(i)
        if len(hits) > best_hits:
            best, best_hits = hits, len(hits)
    if best_hits < max(1, 0.6 * len(target)):
        return []
    lines: dict[int, pymupdf.Rect] = {}
    for i in best:
        rect = pymupdf.Rect(words[i][:4])
        key = next((k for k in lines if abs(k - rect.y0) < 4), int(rect.y0))
        lines[key] = lines[key] | rect if key in lines else rect
    return list(lines.values())
