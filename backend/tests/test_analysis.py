import copy

import pytest

from app.analysis import engine, risk, tables
from app.analysis.extract import ExtractionError, extract, ocr_available
from app.analysis.facts import money

from .conftest import SAMPLES


def status(result, id_):
    return next(c for c in result["consistency"] if c["id"] == id_)["status"]


def item(result, id_):
    return next(i for i in result["completeness"]["items"] if i["id"] == id_)["status"]


@pytest.mark.parametrize("text,crore", [
    ("Rs. 450 Crores", 450), ("₹48.60 crore", 48.6), ("INR 85 lakh", 0.85), ("Rs 12,50,00,000/-", 12.5), ("₹1,250.5 lakhs", 12.505), ("costs 3.2 Cr.", 3.2)])
def test_money(text, crore):
    assert money(text)[0]["crore"] == pytest.approx(crore)


def test_people_are_not_money():
    assert money("benefits 15 lakh people and 2.1 lakh person-days") == []


def test_planted_errors_are_all_found(analysed):
    r = analysed["1"]
    for id_ in ("total_cost", "table_sum", "shares", "duration", "traceable", "land_cost", "site_state"):
        assert status(r, id_) == "fail", id_
    assert item(r, "land") == "partial" and item(r, "env_clearance") == "partial"
    assert r["outcome"]["code"] == "return" and r["risk"]["level"] == "high"


def test_clean_document_has_no_false_alarms(analysed):
    r = analysed["3"]
    assert [c["id"] for c in r["consistency"] if c["status"] == "fail"] == []
    assert r["completeness"]["score"] == 100 and r["outcome"]["code"] == "ready"


def test_nearby_park_is_reported(analysed):
    parks = analysed["2"]["facts"]["location"]["parks"]
    assert parks[0]["name"].startswith("Kaziranga") and parks[0]["edge_km"] < 10
    assert status(analysed["2"], "rate_amount") == "pass"


def test_every_met_item_has_a_page_and_quote(analysed):
    for r in analysed.values():
        for i in r["completeness"]["items"]:
            if i["status"] == "met":
                assert i["evidence"]["page"] >= 1 and i["evidence"]["quote"]


def test_same_file_gives_same_result():
    p = SAMPLES / "1_water_supply_with_errors.pdf"
    assert engine.analyse(extract(p)) == engine.analyse(extract(p))


def test_schemes_respect_region(analysed):
    fits = {s["id"]: s["fit"] for s in analysed["3"]["schemes"]}
    assert fits["pm-devine-2"] == "yes" and fits["pmgsy-4"] == "no"
    assert {s["id"]: s["fit"] for s in analysed["4"]["schemes"]}["pm-devine-2"] == "possible"


def test_wrong_multiplication_is_found():
    row = lambda *c: {"cells": list(c), "text": "  ".join(c), "heading": False}
    doc = {"pages": [{"n": 1, "rows": [row("Item", "Qty", "Rate", "Amount (Rs)"), row("Cement bags", "100", "400", "40000"), row("Steel", "20", "600", "12000"),
                                       row("Sand", "50", "90", "4500"), row("Bricks", "1000", "9", "19000"), row("Total", "75500")]}]}
    t = tables.find(doc)[0]
    assert tables.check_sum(t)["ok"]
    assert [b["label"] for b in tables.check_products(t)] == ["Bricks"]


def test_what_if_only_lowers_risk(analysed):
    r = analysed["1"]
    doc = extract(SAMPLES / "1_water_supply_with_errors.pdf")
    before = copy.deepcopy(r["risk"]["score"])
    for lever in r["risk"]["levers"]:
        assert risk.assess(doc, r["facts"], r["completeness"], r["consistency"], [lever["id"]])["score"] <= before
    everything = risk.assess(doc, r["facts"], r["completeness"], r["consistency"], [l["id"] for l in risk.LEVERS])
    assert everything["score"] < before / 2


def test_word_and_text_files(tmp_path):
    import docx
    d = docx.Document()
    d.add_heading("Upgradation of Mokokchung School, Nagaland", 0)
    d.add_paragraph("The objective of the project is to build 12 classrooms for the school at Mokokchung, Nagaland. The total project cost is ₹24 crore. " * 2)
    t = d.add_table(rows=0, cols=2)
    for a, b in (("Item", "Amount (₹ crore)"), ("Civil works", "18.00"), ("Furniture", "4.00"), ("Contingency", "1.00"), ("Total", "24.00")):
        cells = t.add_row().cells
        cells[0].text, cells[1].text = a, b
    d.save(tmp_path / "a.docx")
    r = engine.analyse(extract(tmp_path / "a.docx"))
    assert r["facts"]["location"]["state"] == "Nagaland" and status(r, "table_sum") == "fail"
    (tmp_path / "b.txt").write_text("Project: Rural road in Mizoram\n" + "The total project cost is Rs. 30 crore and the road is 5 km long. " * 5, encoding="utf-8")
    assert engine.analyse(extract(tmp_path / "b.txt"))["facts"]["total_cost"]["crore"] == 30


@pytest.mark.skipif(not ocr_available(), reason="Tesseract is not installed")
def test_scanned_pages_are_read_and_marked(tmp_path):
    import pymupdf
    src, out = pymupdf.open(SAMPLES / "1_water_supply_with_errors.pdf"), pymupdf.open()
    for p in src:
        out.new_page(width=p.rect.width, height=p.rect.height).insert_image(p.rect, pixmap=p.get_pixmap(dpi=170))
    out.save(tmp_path / "scan.pdf")
    r = engine.analyse(extract(tmp_path / "scan.pdf"))
    assert r["ocr_pages"] == [1, 2]
    failed = [c for c in r["consistency"] if c["status"] == "fail"]
    assert len(failed) >= 4 and all("scan" in c["detail"] for c in failed)


def test_bad_files_give_clear_errors(tmp_path):
    (tmp_path / "x.pdf").write_text("this is text, not a pdf")
    with pytest.raises(ExtractionError, match="not a valid PDF"):
        extract(tmp_path / "x.pdf")
    (tmp_path / "y.txt").write_text("short")
    with pytest.raises(ExtractionError, match="Almost no text"):
        extract(tmp_path / "y.txt")
