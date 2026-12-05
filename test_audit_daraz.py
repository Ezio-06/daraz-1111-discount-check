"""Tests for audit_daraz.py on a tiny fake study (fake daraz.db + raw files). Run: pytest -q"""
import gzip
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import audit_daraz as AD
import collector as c


def feed(items):
    return json.dumps({"mods": {"listItems": [
        {"itemId": str(i), "skuId": str(s), "price": str(p), "icons":
         ([{"bizType": "campaign"}] if camp else []) + [{"bizType": "coins"}],
         "querystring": "priceCompare=" + ("singlePromotionId%3A77" if camp else
                                            "singlePromotionId%3A-1") + "%3BsingleToolCode%3AmockedSalePrice"}
        for i, s, p, camp in items]}})


def make_study(tmp_path, plan, overlap=False):
    """plan: list of (utc datetime, [(item, sku, price, campaign, orig, pct)]) - one band each."""
    db = tmp_path / "daraz.db"
    conn = sqlite3.connect(db)
    conn.executescript(c.SCHEMA)
    raw = tmp_path / "raw"
    for run, (t, items) in enumerate(plan, start=1):
        end = t + timedelta(minutes=30 if not (overlap and run == 2) else 5)
        status = "blocked" if overlap and run == 2 else "ok"
        conn.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?)",
                     (run, t.isoformat(), end.isoformat(), status, 1, 0, len(items), "pc"))
        path = AD.main_raw_path(raw, run, "smartphones", 0)
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as fh:
            fh.write(feed([(i, s, p, cm) for i, s, p, cm, *_ in items]))
        conn.execute("INSERT INTO bands VALUES (?,?,?,?,?,?,?,?,?,?)",
                     (run, "smartphones", 0, 1, 20_000_000, t.isoformat(), "ok", len(items),
                      len(items), str(path)))
        for pos, (i, s, p, cm, o, pct) in enumerate(items, start=1):
            conn.execute("INSERT INTO snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (run, i, "smartphones", 0, pos, p, o, pct, s, 1, 0, None, None))
    conn.commit()
    conn.close()
    return db, raw


def day(s, h=6):
    return datetime.fromisoformat(s).replace(hour=h, tzinfo=timezone.utc)


def test_window_of_uses_pakistan_time():
    assert AD.window_of("2026-10-27T20:00:00+00:00") == "BUILD"      # 28 Oct 01:00 PKT
    assert AD.window_of("2026-10-27T18:00:00+00:00") == "BEFORE"
    assert AD.window_of("2026-11-12T10:00:00+00:00") == "PEAK"
    assert AD.window_of("2026-12-02T10:00:00+00:00") is None


def test_badge_fields():
    it = json.loads(feed([(5, 9, "331.1", True)]))["mods"]["listItems"][0]
    b = AD.badge_fields(it)
    assert b == {"item_id": 5, "sku_id": 9, "price": 331.1, "campaign": 1, "single_promo": 1,
                 "tool_code": "mockedSalePrice", "icon_types": "campaign,coins"}


def test_rec_raw_path_maps_pc_path():
    p = AD.rec_raw_path(AD.Path("/x/raw_recovery"),
                        r"C:\study\data\raw_recovery\20261107\0005928.json.gz")
    assert p.as_posix() == "/x/raw_recovery/20261107/0005928.json.gz"


def full_plan():
    """item 1: participant, hiked in BUILD then 'discounted' back at PEAK, back after -> fake.
       item 2: never badged, flat, real 10% cut at PEAK, back after -> real discount.
       item 3: participant, rises 15% and stays -> level shift."""
    plan = []
    t = day("2026-10-17")
    while t < day("2026-11-30"):
        w = AD.window_of(t.isoformat())
        p1 = {"BEFORE": 100, "BUILD": 120, "PEAK": 100, "AFTER": 100}[w]
        p2 = {"BEFORE": 200, "BUILD": 200, "PEAK": 180, "AFTER": 200}[w]
        p3 = {"BEFORE": 300, "BUILD": 345, "PEAK": 345, "AFTER": 345}[w]
        camp = w in ("BUILD", "PEAK")
        plan.append((t, [(1, 11, p1, camp, 150 if w == "PEAK" else None, 33 if w == "PEAK" else None),
                         (2, 21, p2, False, None, None), (3, 31, p3, camp, None, None)]))
        t += timedelta(hours=12)
    return plan


def test_full_run_verdicts_and_checks(tmp_path):
    db, raw = make_study(tmp_path, full_plan())
    au, results, did, text = AD.run(main_db=db, rec_db=tmp_path / "none.db",
                                    cache_db=tmp_path / "audit.db", raw_dir=raw,
                                    rec_dir=tmp_path / "rr", out=tmp_path / "out", log=lambda *_: 0,
                                    now="test")
    v = {r["item_id"]: r for r in results}
    assert v[1]["participant"] == "yes" and v[1]["verdict"] == "pre-sale rise, no cut"
    assert v[2]["participant"] == "no" and v[2]["verdict"] == "real discount"
    assert v[3]["verdict"] == "level shift, no real cut"
    assert all(r["tier"] == 1 for r in results)
    checks = {r["check"]: r for r in au.results}
    assert checks["prices: raw = database"]["rows_flagged"] == 0
    assert checks["listings: raw = database"]["result"] == "PASS"
    assert checks["raw file for every band"]["result"] == "PASS"
    assert (tmp_path / "out" / "audit_summary.txt").exists()
    # second run reads no raw file again
    msgs = []
    AD.run(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "audit.db", raw_dir=raw,
           rec_dir=tmp_path / "rr", out=tmp_path / "out", log=msgs.append, now="test")
    assert any("read this time: 0" in m for m in msgs)


def test_raw_vs_database_mismatch_is_an_error(tmp_path):
    db, raw = make_study(tmp_path, full_plan()[:3])
    conn = sqlite3.connect(db)
    conn.execute("UPDATE snapshots SET price = 999 WHERE run_id = 2 AND item_id = 1")
    conn.commit()
    conn.close()
    au, *_ = AD.run(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "a.db",
                    raw_dir=raw, rec_dir=tmp_path / "rr", out=tmp_path / "o", log=lambda *_: 0,
                    now="t")
    r = next(x for x in au.results if x["check"] == "prices: raw = database")
    assert r["result"] == "FAIL" and r["rows_flagged"] == 1


def test_missing_raw_file_is_an_error(tmp_path):
    db, raw = make_study(tmp_path, full_plan()[:3])
    AD.main_raw_path(raw, 2, "smartphones", 0).unlink()
    au, *_ = AD.run(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "a.db",
                    raw_dir=raw, rec_dir=tmp_path / "rr", out=tmp_path / "o", log=lambda *_: 0,
                    now="t")
    r = next(x for x in au.results if x["check"] == "raw file for every band")
    assert r["result"] == "FAIL" and r["rows_flagged"] == 1


def test_overlapping_sweeps_flagged(tmp_path):
    t = day("2026-10-20")
    plan = [(t, [(1, 1, 10, False, None, None)]), (t + timedelta(minutes=10),
                                                    [(1, 1, 10, False, None, None)])]
    db, raw = make_study(tmp_path, plan, overlap=True)
    au, *_ = AD.run(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "a.db",
                    raw_dir=raw, rec_dir=tmp_path / "rr", out=tmp_path / "o", log=lambda *_: 0,
                    now="t")
    r = next(x for x in au.results if x["check"] == "sweeps at the same time")
    assert r["rows_flagged"] == 1 and "blocked" in r["detail"]


def test_stale_run_row_is_not_an_overlap(tmp_path):
    """Landmine: a sweep that died early but whose row was only closed hours later (PC asleep,
    marked 'interrupted' on restart) must be judged by its last saved band, not finished_at."""
    t = day("2026-11-11", 5)
    plan = [(t, [(1, 1, 10, False, None, None)]),
            (t + timedelta(hours=4), [(1, 1, 10, False, None, None)])]
    db, raw = make_study(tmp_path, plan)
    conn = sqlite3.connect(db)
    conn.execute("UPDATE runs SET status = 'interrupted', bands_ok = 0, finished_at = ? "
                 "WHERE run_id = 1", ((t + timedelta(hours=7)).isoformat(),))
    conn.execute("UPDATE runs SET source = 'phone', status = 'blocked' WHERE run_id = 2")
    conn.commit()
    conn.close()
    au, *_ = AD.run(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "a.db",
                    raw_dir=raw, rec_dir=tmp_path / "rr", out=tmp_path / "o", log=lambda *_: 0,
                    now="t")
    r = next(x for x in au.results if x["check"] == "sweeps at the same time")
    assert r["rows_flagged"] == 0, r["detail"]


def test_not_enough_readings_and_unclear_participant():
    reads = [("2026-10-%02dT06:00:00+00:00" % d, None, 100, None, None, 0, f"run{d}")
             for d in range(17, 27)]
    reads += [("2026-11-%02dT06:00:00+00:00" % d, None, 112, None, None, 1 if d == 5 else 0,
               f"run{d + 100}") for d in range(1, 10)]
    p = {"reads": [(t, AD.window_of(t), *rest) for t, _, *rest in reads]}
    j = AD.judge(p)
    assert j["tier"] == 1 and j["verdict"] == "not enough readings"
    assert j["participant"] == "unclear"                        # badge on only 1 sale reading


def test_bootstrap_and_trimmed_mean():
    assert AD.trimmed_mean([0] * 19 + [100]) == pytest.approx(0)          # one outlier trimmed
    lo, hi = AD.bootstrap_diff([0.1] * 20, [0.0] * 20)
    assert lo == pytest.approx(0.1) and hi == pytest.approx(0.1)


def test_tool_peak_and_renamed_labels():
    reads = [("2026-10-%02dT06:00:00+00:00" % d, None, 100, 130, 23, 0, f"run{d}") for d in range(17, 27)]
    reads += [("2026-11-%02dT06:00:00+00:00" % d, None, 100, 130, 23, 0, f"run{d}") for d in range(11, 13)]
    p = {"reads": [(t, AD.window_of(t), *rest) for t, _, *rest in reads]}
    p["tools"] = [(AD.window_of(t), "mockedSalePrice") for t, *_ in reads]
    j = AD.judge(p)
    assert j["tool_peak"] == "mockedSalePrice"
    assert "(fake)" not in j["verdict"]


def test_runs_without_raw_folder_from_the_cache(tmp_path):
    """After the raw files are archived the audit must still run, with the same results."""
    import shutil
    db, raw = make_study(tmp_path, full_plan())
    kw = dict(main_db=db, rec_db=tmp_path / "none.db", cache_db=tmp_path / "audit.db",
              rec_dir=tmp_path / "rr", log=lambda *_: 0, now="test")
    au1, res1, did1, text1 = AD.run(raw_dir=raw, out=tmp_path / "out1", **kw)
    shutil.rmtree(raw)
    au2, res2, did2, text2 = AD.run(raw_dir=raw, out=tmp_path / "out2", **kw)
    assert [r["verdict"] for r in res1] == [r["verdict"] for r in res2]
    assert did1 == did2
    chk = {r["check"]: r for r in au2.results}
    assert chk["raw file for every band"]["result"] == "PASS"
    assert chk["prices: raw = database"]["rows_checked"] > 0 and chk["prices: raw = database"]["rows_flagged"] == 0
