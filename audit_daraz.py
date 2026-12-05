"""
audit_daraz.py - the Daraz 11.11 study auditor. Run with: python audit_daraz.py. Safe to run any time and
as often as you like: it only READS daraz.db, recovery.db and the raw files; everything it makes
goes to data/audit.db (a cache of what it read from raw) and data/audit/ (the reports).

What it does, in order:
  1. Raw scan. Every saved feed answer (main sweeps: data/raw/, recovery: data/raw_recovery/) is
     opened once; already-read files are skipped by size+time. From each listing it keeps the price
     and the badges the parser never stored: the 11.11 'campaign' badge (icons bizType
     'campaign', first seen 2-3 Nov), the voucher / coins / free-shipping icons, and the price tool
     Daraz names in priceCompare (singleToolCode, singlePromotionId).
  2. Data checks (audit_checks.csv): sweeps, gaps, sweeps that ran at the same time (PC + phone on
     one connection - the 6-7 Nov blocks), bands without raw files, raw vs database (every price
     re-read from raw must equal the stored one), prices outside their band, crossed-out price
     below the price, Daraz's "% off" label vs the two prices, variant switches.
  3. Windows (by sweep start, Pakistan time):  BEFORE 17-27 Oct | BUILD 28 Oct-9 Nov |
     PEAK 10-12 Nov | AFTER 13-30 Nov.  SALE = BUILD + PEAK.  Price in a window = median.
     A product = item_id + sku_id (another sku = a variant switch, not a price change).
  4. Tiers:  1 = >= 8 BEFORE and >= 8 SALE main sweeps.
             2 = came in with the 26 Oct reshuffle: >= 6 BEFORE sweeps, all after it, >= 8 SALE.
             3 = recovery targets: >= 8 baseline sweeps + >= 2 SALE + >= 3 AFTER readings
                 (main sweeps and recovery checks both count).
  5. Participants: campaign badge on >= 2 SALE readings = yes; on none = no; on 1 = unclear (left
     out of the comparison). Inflation hits both groups; seller hikes only participants.
  6. Verdict per product (thresholds agreed 18-19 Oct: real cut >= 5% below, hike >= +10%):
        after >= +10% vs BEFORE        -> level shift: 'real cut vs new level' if PEAK <= AFTER -5%,
                                          else 'level shift, no real cut'
        BUILD >= +10% and PEAK > -5%   -> 'pre-sale rise, no cut'
        PEAK <= -5% vs BEFORE          -> 'real discount'
        '% off' label at PEAK, no cut -> 'discount label, price unchanged'
        otherwise                      -> 'no real change'
     Without enough PEAK or AFTER readings (or a BEFORE price) the verdict is 'not enough readings':
     no claim is made about that product.
  7. Comparison (audit_did.csv): per category, median change of participants minus non-
     participants (difference-in-differences), with a 95% bootstrap range. Groups under 10 skipped.

  8. Price tool (summary section 'BY PRICE TOOL AT PEAK'): Daraz's own tag for how the shown price was
     made. 'mockedSalePrice' has no promotion id and its crossed-out price and '% off' label stay put
     all study long (a standing markdown); 'promPrice' / 'flashSale' carry a promotion id and are where
     real cuts happened. Read from behaviour, not from any Daraz document.

Outputs (data/audit/): audit_summary.txt (read this), audit_checks.csv, audit_products.csv,
audit_did.csv, audit_badges_daily.csv.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import re
import sqlite3
import statistics
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

import auditor as A
import collector as c

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = DATA / "audit"
PKT = timezone(timedelta(hours=5))

WINDOWS = [("BEFORE", "2026-10-17", "2026-10-28"), ("BUILD", "2026-10-28", "2026-11-10"),
           ("PEAK", "2026-11-10", "2026-11-13"), ("AFTER", "2026-11-13", "2026-12-01")]
SALE = ("BUILD", "PEAK")
RESHUFFLE = "2026-10-26T11:00"     # UTC
TIER1_MIN, TIER2_MIN, SALE_MIN = 8, 6, 8
REC_SALE_MIN, REC_AFTER_MIN = 2, 3
PEAK_MIN, AFTER_MIN = 3, 8         # readings needed for a window's median to count
PARTICIPANT_MIN = 2
CUT, HIKE = -0.05, 0.10
GAP_HOURS = 9
STALE_ROW_MIN = 60          # run row closed > 60 min after its last saved band = it died early
OVERLAP_GRACE_MIN = 10      # such a run counts as active until 10 min after its last saved band
BOOT, MIN_GROUP = 1000, 10

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_files (path TEXT PRIMARY KEY, size INTEGER, mtime REAL,
    items INTEGER, status TEXT);
CREATE TABLE IF NOT EXISTS badges (run_id INTEGER, category TEXT, band INTEGER, item_id INTEGER,
    sku_id INTEGER, price REAL, campaign INTEGER, single_promo INTEGER, tool_code TEXT,
    icon_types TEXT, PRIMARY KEY (run_id, category, item_id));
CREATE TABLE IF NOT EXISTS rec_badges (check_id INTEGER, item_id INTEGER, sku_id INTEGER,
    price REAL, campaign INTEGER, single_promo INTEGER, tool_code TEXT, icon_types TEXT,
    PRIMARY KEY (check_id, item_id));
"""


# ---------------------------------------------------------------- small helpers
def window_of(utc_iso: str) -> str | None:
    d = datetime.fromisoformat(utc_iso).astimezone(PKT).date().isoformat()
    for name, a, b in WINDOWS:
        if a <= d < b:
            return name
    return None


def pkt_day(utc_iso: str) -> str:
    return datetime.fromisoformat(utc_iso).astimezone(PKT).date().isoformat()


def safe_slug(slug: str) -> str:
    return re.sub(r"[^a-z0-9\-]", "_", slug)


def main_raw_path(raw_dir: Path, run_id: int, slug: str, band: int) -> Path:
    return raw_dir / f"run{run_id:05d}" / f"{safe_slug(slug)}_b{band:02d}.json.gz"


def rec_raw_path(rec_dir: Path, stored: str) -> Path:
    """recovery.db keeps the PC path; use its last two parts (day folder, file) under rec_dir."""
    p = Path(stored.replace("\\", "/"))
    return rec_dir / p.parent.name / p.name


def badge_fields(it: dict) -> dict:
    icons = it.get("icons") or []
    biz = sorted({str(ic.get("bizType")) for ic in icons if ic.get("bizType")})
    q = urllib.parse.parse_qs(it.get("querystring") or "")
    pc = dict(p.split(":", 1) for p in (q.get("priceCompare") or [""])[0].split(";") if ":" in p)
    return {"item_id": c.to_int(it.get("itemId") or it.get("nid")),
            "sku_id": c.to_int(it.get("skuId")), "price": c.to_money(it.get("price")),
            "campaign": int("campaign" in biz),
            "single_promo": int(pc.get("singlePromotionId", "-1") not in ("-1", "")),
            "tool_code": pc.get("singleToolCode") or None, "icon_types": ",".join(biz)}


def read_feed(path: Path) -> list[dict]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        data = json.load(fh)
    return [badge_fields(it) for it in data["mods"]["listItems"] or []
            if c.to_int(it.get("itemId") or it.get("nid")) is not None]


def median(v):
    return statistics.median(v) if v else None


def change(a, b):
    return (a / b - 1) if a is not None and b else None


# ---------------------------------------------------------------- 1. raw scan
def scan_raw(main, rec, cache, raw_dir, rec_dir, log=print):
    """Read every raw file not read yet (or changed) into the cache. Returns {path: problem}."""
    cache.executescript(SCHEMA)
    known = {p: (s, m) for p, s, m in cache.execute("SELECT path, size, mtime FROM raw_files")}
    problems = {}
    jobs = [("main", (r, cat, b), main_raw_path(raw_dir, r, cat, b)) for r, cat, b in main.execute(
        "SELECT run_id, category, band FROM bands WHERE status = 'ok' ORDER BY run_id, category, band")]
    if rec is not None:
        jobs += [("rec", (cid,), rec_raw_path(rec_dir, p)) for cid, p in rec.execute(
            "SELECT check_id, raw_path FROM checks WHERE status = 'ok' AND raw_path IS NOT NULL "
            "ORDER BY check_id")]
    done = 0
    for kind, key, path in jobs:
        sp = str(path)
        if not path.exists():
            problems[sp] = "missing"
            continue
        st = path.stat()
        if known.get(sp) == (st.st_size, st.st_mtime):
            continue
        try:
            items = read_feed(path)
            status = "ok"
        except Exception as e:                       # noqa: BLE001 - reported, not hidden
            items, status = [], f"unreadable: {e}"[:200]
            problems[sp] = status
        with cache:
            if kind == "main":
                r, cat, b = key
                cache.execute("DELETE FROM badges WHERE run_id = ? AND category = ? AND band = ?",
                              (r, cat, b))
                for it in items:      # like the collector: a listing in 2 bands keeps the first
                    cache.execute("INSERT OR IGNORE INTO badges VALUES (?,?,?,?,?,?,?,?,?,?)",
                                  (r, cat, b, it["item_id"], it["sku_id"], it["price"],
                                   it["campaign"], it["single_promo"], it["tool_code"],
                                   it["icon_types"]))
            else:
                (cid,) = key
                for it in items:
                    cache.execute("INSERT OR REPLACE INTO rec_badges VALUES (?,?,?,?,?,?,?,?)",
                                  (cid, it["item_id"], it["sku_id"], it["price"], it["campaign"],
                                   it["single_promo"], it["tool_code"], it["icon_types"]))
            cache.execute("INSERT OR REPLACE INTO raw_files VALUES (?,?,?,?,?)",
                          (sp, st.st_size, st.st_mtime, len(items), status))
        done += 1
        if done % 2000 == 0:
            log(f"  raw files read: {done:,}")
    log(f"  raw files read this time: {done:,} (of {len(jobs):,}; the rest were read before)")
    return problems


# ---------------------------------------------------------------- 2. data checks
def data_checks(main, cache, raw_dir, problems, have_raw=True) -> A.Audit:
    au = A.Audit()
    runs = [dict(zip(("run_id", "started_at", "finished_at", "status", "bands_ok", "source"), r))
            for r in main.execute("SELECT run_id, started_at, finished_at, status, bands_ok, source "
                                  "FROM runs ORDER BY started_at")]
    au.rule("sweep finished cleanly", "status ok (blocked / partial / interrupted are listed)", runs,
            "run_id", lambda r: r["status"] != "ok", "info",
            "; ".join(f"run {r['run_id']} {r['status']} ({r['bands_ok']} bands ok)"
                      for r in runs if r["status"] != "ok"))
    usable = [r for r in runs if (r["bands_ok"] or 0) >= 250]
    gaps = []
    for a, b in zip(usable, usable[1:]):
        h = (datetime.fromisoformat(b["started_at"]) -
             datetime.fromisoformat(a["started_at"])).total_seconds() / 3600
        if h > GAP_HOURS:
            gaps.append((b["run_id"], h, a["started_at"]))
    au.record(f"gap over {GAP_HOURS} h", f"usable sweeps (>= 250 bands) start within {GAP_HOURS} h "
              "of each other", "info", [g[0] for g in gaps], len(usable),
              "; ".join(f"{g[1]:.0f} h before run {g[0]} (after {pkt_day(g[2])})" for g in gaps))
    # A run's row can be closed hours after it really stopped (PC asleep, marked 'interrupted' on
    # restart). If the row closed long after its last saved band, the run was dead in between:
    # judge it as active only until last band + grace. Normal runs are left alone (flag > miss).
    last_band = dict(main.execute("SELECT run_id, MAX(fetched_at) FROM bands GROUP BY run_id"))
    grace = timedelta(minutes=OVERLAP_GRACE_MIN)
    for r in runs:
        lb = last_band.get(r["run_id"])
        if lb and r["finished_at"]:
            lb_t = datetime.fromisoformat(lb)
            if datetime.fromisoformat(r["finished_at"]) - lb_t > timedelta(minutes=STALE_ROW_MIN):
                r["finished_at"] = (lb_t + grace).isoformat()
    over = []
    for i, a in enumerate(runs):
        for b in runs[i + 1:]:
            if not a["finished_at"] or b["started_at"] >= a["finished_at"]:
                continue
            if b["finished_at"] and b["started_at"] < a["finished_at"] and \
                    a["started_at"] < b["finished_at"]:
                over.append((a, b))
    bad = [p for p in over if {"blocked", "partial"} & {p[0]["status"], p[1]["status"]}]
    au.record("sweeps at the same time", "no two sweeps run at once (same connection = double pace)",
              "suspect", [f"{a['run_id']}+{b['run_id']}" for a, b in over], len(runs),
              f"{len(over)} overlapping pairs, {len(bad)} of them ended blocked/partial: " +
              "; ".join(f"{a['run_id']} ({a['source']}, {a['status']}) + {b['run_id']} "
                        f"({b['source']}, {b['status']})" for a, b in bad))
    bands = main.execute("SELECT run_id, category, band, item_count FROM bands "
                         "WHERE status = 'ok'").fetchall()
    miss = [f"{r}/{cat}/{b}" for r, cat, b, _ in bands
            if str(main_raw_path(raw_dir, r, cat, b)) in problems]
    if have_raw:
        au.record("raw file for every band", "each ok band has a readable raw file", "error", miss,
                  len(bands))
    else:
        au.record("raw file for every band", "raw folder not on disk (study archived): not checked; the "
                  "'raw = database' checks below read the cache that was built from the raw files",
                  "info", [], len(bands))
    # a listing in two bands is kept once by both sides, so compare per (run, category) totals
    pairs = {(r, cat) for r, cat, _, _ in bands}
    db_rc = {(r, cat): n for r, cat, n in main.execute(
        "SELECT run_id, category, COUNT(*) FROM snapshots GROUP BY 1, 2")}
    raw_rc = {(r, cat): n for r, cat, n in cache.execute(
        "SELECT run_id, category, COUNT(*) FROM badges GROUP BY 1, 2")}
    missing_rc = {m.rsplit("/", 1)[0] for m in miss}
    off = [f"{r}/{cat}" for r, cat in sorted(pairs) if f"{r}/{cat}" not in missing_rc and
           raw_rc.get((r, cat), 0) != db_rc.get((r, cat), 0)]
    au.record("listings: raw = database", "per sweep and category, listings re-read from raw = rows "
              "stored", "error", off, len(pairs))
    main.execute("ATTACH ? AS cache", (str(cache_path(cache)),))
    mism = [f"{r}/{i}" for r, i in main.execute(
        "SELECT s.run_id, s.item_id FROM snapshots s JOIN cache.badges b ON b.run_id = s.run_id "
        "AND b.category = s.category AND b.item_id = s.item_id "
        "WHERE abs(coalesce(s.price, -1) - coalesce(b.price, -1)) > 0.009 "
        "OR coalesce(s.sku_id, -1) != coalesce(b.sku_id, -1)")]
    n_join = main.execute("SELECT COUNT(*) FROM snapshots s JOIN cache.badges b ON b.run_id = "
                          "s.run_id AND b.category = s.category AND b.item_id = s.item_id"
                          ).fetchone()[0]
    au.record("prices: raw = database", "price and sku re-read from raw equal the stored ones",
              "error", mism, n_join)
    main.execute("DETACH cache")
    snaps = [dict(zip(("key", "price", "orig", "pct", "lo", "hi"), r)) for r in main.execute(
        "SELECT s.run_id || '/' || s.item_id, s.price, s.original_price, s.discount_pct, "
        "b.price_lo, b.price_hi FROM snapshots s JOIN bands b ON b.run_id = s.run_id AND "
        "b.category = s.category AND b.band = s.band")]
    au.rule("price present", "price > 0 on every listing", snaps, "key",
            lambda r: r["price"] is None or r["price"] <= 0, "error")
    au.rule("price inside its band", "price within the band's range (Rs 1 slack)", snaps, "key",
            lambda r: r["price"] is not None and not r["lo"] - 1 <= r["price"] <= r["hi"] + 1,
            "suspect")
    au.rule("crossed-out price >= price", "original_price, when shown, is not below the price",
            snaps, "key", lambda r: r["orig"] is not None and r["price"] and r["orig"] < r["price"],
            "suspect")

    def pct_off(r):
        if not (r["orig"] and r["price"] and r["pct"] is not None and r["orig"] > 0):
            return False
        return abs(round((1 - r["price"] / r["orig"]) * 100) - r["pct"]) > 2
    au.rule("'% off' label matches the prices", "Daraz's label within 2 points of (orig-price)/orig",
            snaps, "key", pct_off, "suspect")
    sw = main.execute("SELECT item_id FROM snapshots GROUP BY item_id "
                      "HAVING COUNT(DISTINCT sku_id) > 1").fetchall()
    n_items = main.execute("SELECT COUNT(DISTINCT item_id) FROM snapshots").fetchone()[0]
    au.record("variant switches", "items whose cheapest sku changed (each sku is its own product)",
              "info", [r[0] for r in sw], n_items)
    return au


def cache_path(cache) -> Path:
    return Path(cache.execute("PRAGMA database_list").fetchone()[2])


# ---------------------------------------------------------------- 3-6. products
def load_readings(main, rec, cache):
    """{(item, sku): {'category', 'reads': [(utc, window, price, orig, pct, campaign, source)]}}"""
    camp = {(r, cat, i): cm for r, cat, i, cm in cache.execute(
        "SELECT run_id, category, item_id, campaign FROM badges")}
    tools = {(r, cat, i): t for r, cat, i, t in cache.execute(
        "SELECT run_id, category, item_id, tool_code FROM badges")}
    started = {r: s for r, s in main.execute("SELECT run_id, started_at FROM runs")}
    prod = defaultdict(lambda: {"category": None, "reads": [], "tools": []})
    for r, i, cat, sku, p, o, pct in main.execute(
            "SELECT run_id, item_id, category, sku_id, price, original_price, discount_pct "
            "FROM snapshots WHERE price > 0"):
        t = started[r]
        e = prod[(i, sku)]
        e["category"] = cat
        e["reads"].append((t, window_of(t), p, o, pct, camp.get((r, cat, i)), f"run{r}"))
        e["tools"].append((window_of(t), tools.get((r, cat, i))))
    if rec is not None:
        rcamp = {(cid, i): cm for cid, i, cm in cache.execute(
            "SELECT check_id, item_id, campaign FROM rec_badges")}
        rtools = {(cid, i): tc for cid, i, tc in cache.execute(
            "SELECT check_id, item_id, tool_code FROM rec_badges")}
        for cid, t, cat, i, sku, p, o, pct in rec.execute(
                "SELECT k.check_id, k.fetched_at, k.category, s.item_id, s.sku_id, s.price, "
                "s.original_price, s.discount_pct FROM sightings s JOIN checks k "
                "ON k.check_id = s.check_id WHERE k.status = 'ok' AND s.price > 0"):
            e = prod[(i, sku)]
            e["category"] = e["category"] or cat
            e["reads"].append((t, window_of(t), p, o, pct, rcamp.get((cid, i)), f"rec{cid}"))
            e["tools"].append((window_of(t), rtools.get((cid, i))))
    return prod


def judge(p: dict) -> dict:
    """Window medians, tier, participant flag and verdict for one product."""
    by = defaultdict(list)
    for t, w, *rest in p["reads"]:
        if w:
            by[w].append((t, *rest))
    main_n = {w: len({x[-1] for x in v if x[-1].startswith("run")}) for w, v in by.items()}
    all_n = {w: len({x[-1] for x in v}) for w, v in by.items()}
    before_after_reshuffle = sum(1 for x in by.get("BEFORE", []) if x[-1].startswith("run")
                                 and x[0] >= RESHUFFLE)
    sale_main = main_n.get("BUILD", 0) + main_n.get("PEAK", 0)
    sale_all = all_n.get("BUILD", 0) + all_n.get("PEAK", 0)
    tier = None
    if main_n.get("BEFORE", 0) >= TIER1_MIN and sale_main >= SALE_MIN:
        tier = 1
    elif before_after_reshuffle >= TIER2_MIN and before_after_reshuffle == main_n.get("BEFORE", 0) \
            and sale_main >= SALE_MIN:
        tier = 2
    elif p.get("target_base", 0) >= TIER1_MIN and sale_all >= REC_SALE_MIN and \
            all_n.get("AFTER", 0) >= REC_AFTER_MIN:
        tier = 3
    med = {w: median([x[1] for x in v]) for w, v in by.items()}
    need = {"BEFORE": 1, "BUILD": 1, "PEAK": PEAK_MIN,
            "AFTER": AFTER_MIN if tier in (1, 2) else REC_AFTER_MIN}
    med = {w: m for w, m in med.items() if all_n.get(w, 0) >= need[w]}
    sale_reads = by.get("BUILD", []) + by.get("PEAK", [])
    badges = sum(1 for x in sale_reads if x[4] == 1)
    known = sum(1 for x in sale_reads if x[4] is not None)
    part = "yes" if badges >= PARTICIPANT_MIN else ("no" if known and badges == 0 else "unclear")
    peak = by.get("PEAK", [])
    shown = bool(peak) and median([x[3] or 0 for x in peak]) >= 5 and \
        sum(1 for x in peak if x[2]) * 2 > len(peak)
    b, bu, pk, af = (med.get(w) for w in ("BEFORE", "BUILD", "PEAK", "AFTER"))
    ch = {"build_vs_before": change(bu, b), "peak_vs_before": change(pk, b),
          "after_vs_before": change(af, b), "peak_vs_after": change(pk, af)}
    if pk is not None and af is not None and b:
        if ch["after_vs_before"] >= HIKE:
            v = "real cut vs new level" if ch["peak_vs_after"] <= CUT else "level shift, no real cut"
        elif ch["build_vs_before"] is not None and ch["build_vs_before"] >= HIKE and \
                ch["peak_vs_before"] > CUT:
            v = "pre-sale rise, no cut"
        elif ch["peak_vs_before"] <= CUT:
            v = "real discount"
        elif shown:
            v = "discount label, price unchanged"
        else:
            v = "no real change"
    else:
        v = "not enough readings"
    peak_tools = Counter(tc for w, tc in p.get("tools", []) if w == "PEAK" and tc)
    tool_peak = peak_tools.most_common(1)[0][0] if peak_tools else None
    return {"tier": tier, "participant": part, "tool_peak": tool_peak, "badge_reads": badges, "sale_reads": sale_all,
            "reads": {w: all_n.get(w, 0) for w, _, _ in WINDOWS},
            "median": {w: med.get(w) for w, _, _ in WINDOWS}, **ch, "badge_at_peak": shown,
            "verdict": v}


def trimmed_mean(v, cut=0.05):
    """Mean without the top and bottom 5% (one odd listing can't swing it)."""
    v = sorted(v)
    k = int(len(v) * cut)
    v = v[k:len(v) - k] or v
    return sum(v) / len(v)


def bootstrap_diff(a, b, stat=trimmed_mean, n=BOOT, seed=1111):
    rnd = random.Random(seed)
    d = sorted(stat(rnd.choices(a, k=len(a))) - stat(rnd.choices(b, k=len(b))) for _ in range(n))
    return d[int(0.025 * n)], d[int(0.975 * n) - 1]


def share(v, test):
    return sum(1 for x in v if test(x)) / len(v) if v else None


def did_rows(results):
    rows = []
    metrics = ["build_vs_before", "peak_vs_before", "after_vs_before", "peak_vs_after"]
    cats = sorted({r["category"] for r in results})
    for cat in cats + ["ALL"]:
        for tiers in ((1,), (1, 2), (1, 2, 3)):
            sel = [r for r in results if r["tier"] in tiers and (cat == "ALL" or r["category"] == cat)]
            for m in metrics:
                yes = [r[m] for r in sel if r["participant"] == "yes" and r[m] is not None]
                no = [r[m] for r in sel if r["participant"] == "no" and r[m] is not None]
                row = {"category": cat, "tiers": "+".join(map(str, tiers)), "metric": m,
                       "n_participants": len(yes), "n_others": len(no),
                       "median_participants": median(yes), "median_others": median(no),
                       "rise10_participants": share(yes, lambda x: x >= HIKE),
                       "rise10_others": share(no, lambda x: x >= HIKE),
                       "cut5_participants": share(yes, lambda x: x <= CUT),
                       "cut5_others": share(no, lambda x: x <= CUT),
                       "mean_participants": trimmed_mean(yes) if yes else None,
                       "mean_others": trimmed_mean(no) if no else None,
                       "difference": None, "low95": None, "high95": None}
                if len(yes) >= MIN_GROUP and len(no) >= MIN_GROUP:
                    row["difference"] = row["mean_participants"] - row["mean_others"]
                    row["low95"], row["high95"] = bootstrap_diff(yes, no)
                if yes or no:
                    rows.append(row)
    return rows


# ---------------------------------------------------------------- reports
def pct(x):
    return "" if x is None else f"{100 * x:+.1f}%"


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def badges_daily(main, cache):
    out = []
    started = {r: pkt_day(s) for r, s in main.execute("SELECT run_id, started_at FROM runs")}
    agg = defaultdict(lambda: [0, 0])
    for r, cat, n, k in cache.execute(
            "SELECT run_id, category, COUNT(*), SUM(campaign) FROM badges GROUP BY 1, 2"):
        a = agg[(started.get(r), cat)]
        a[0] += n
        a[1] += k or 0
    for (day, cat), (n, k) in sorted(agg.items()):
        out.append({"day_pkt": day, "category": cat, "listings": n, "campaign": k,
                    "share": round(k / n, 4) if n else 0})
    return out


def summary_text(au, results, did, daily, now):
    L = [f"DARAZ 11.11 AUDIT - {now}", ""]
    L.append("DATA CHECKS (audit_checks.csv has every check)")
    for r in au.results:
        if r["result"] == "FAIL" or r["rows_flagged"]:
            tag = r["result"]
            L.append(f"  {tag:4} {r['check']}: {r['rows_flagged']:,} of {r['rows_checked']:,}"
                     + (f" - {r['detail'][:300]}" if r["detail"] else ""))
    L.append("  (checks not listed found nothing)")
    L += ["", "CAMPAIGN BADGE - first day seen per category"]
    first = {}
    for d in daily:
        if d["campaign"] and d["category"] not in first:
            first[d["category"]] = d
    for cat, d in sorted(first.items()):
        L.append(f"  {cat:26} {d['day_pkt']}  ({d['share']:.0%} of listings that day)")
    L += ["", "PRODUCTS BY TIER / PARTICIPANT"]
    cnt = Counter((r["category"], r["tier"], r["participant"]) for r in results if r["tier"])
    for cat in sorted({r["category"] for r in results}):
        parts = [f"T{t}: {cnt[(cat, t, 'yes')]} in / {cnt[(cat, t, 'no')]} out / "
                 f"{cnt[(cat, t, 'unclear')]} ?" for t in (1, 2, 3)]
        L.append(f"  {cat:26} " + "   ".join(parts))
    L += ["", "VERDICTS (tier 1+2)"]
    vc = Counter((r["participant"], r["verdict"]) for r in results if r["tier"] in (1, 2))
    for (p, v), n in sorted(vc.items(), key=lambda kv: (kv[0][0], -kv[1])):
        L.append(f"  participant={p:8} {v:34} {n:,}")
    L += ["", "PARTICIPANTS (in) vs OTHERS (out), tiers 1+2: share rising >= 10%, share cut >= 5%,",
          "trimmed mean change, and in-minus-out of that mean with its 95% range"]
    for r in did:
        if r["tiers"] == "1+2" and r["difference"] is not None:
            L.append(f"  {r['category']:26} {r['metric']:16} rise {pct(r['rise10_participants'])} vs "
                     f"{pct(r['rise10_others'])}  cut {pct(r['cut5_participants'])} vs "
                     f"{pct(r['cut5_others'])}  mean {pct(r['mean_participants'])} vs "
                     f"{pct(r['mean_others'])} (n {r['n_participants']}/{r['n_others']})  diff "
                     f"{pct(r['difference'])} [{pct(r['low95'])}, {pct(r['high95'])}]")
    L += ["", "BY PRICE TOOL AT PEAK (tier 1+2, PEAK vs BEFORE): the tool Daraz tagged the price with",
          "  tool                            products   mean change   cut >= 5%"]
    by_tool = defaultdict(list)
    for r in results:
        if r["tier"] in (1, 2) and r["peak_vs_before"] is not None:
            by_tool[r["tool_peak"] or "(none read)"].append(r["peak_vs_before"])
    for t, v in sorted(by_tool.items(), key=lambda kv: -len(kv[1])):
        L.append(f"  {t:30} {len(v):9,} {pct(trimmed_mean(v)):>13} {pct(share(v, lambda x: x <= CUT)):>11}")
    L += ["",
          "Known limits: listed prices only (vouchers/coins at checkout not seen), cheapest variant",
          "per listing, big categories = top 40 per band, recovery misses can mean a price move."]
    return "\n".join(L) + "\n"


def run(main_db=DATA / "daraz.db", rec_db=DATA / "recovery.db", cache_db=DATA / "audit.db",
        raw_dir=DATA / "raw", rec_dir=DATA / "raw_recovery", out=OUT, log=print, now=None):
    main = sqlite3.connect(f"file:{main_db}?mode=ro", uri=True)
    rec = sqlite3.connect(f"file:{rec_db}?mode=ro", uri=True) if Path(rec_db).exists() else None
    cache = sqlite3.connect(cache_db)
    have_raw = Path(raw_dir).exists()
    if have_raw:
        log("1/4 reading raw files ...")
        problems = scan_raw(main, rec, cache, Path(raw_dir), Path(rec_dir), log)
    else:
        log("1/4 no raw folder: using the cache (audit.db) built earlier from the raw files")
        cache.executescript(SCHEMA)
        problems = {}
    log("2/4 data checks ...")
    au = data_checks(main, cache, Path(raw_dir), problems, have_raw)
    log("3/4 products ...")
    prod = load_readings(main, rec, cache)
    base = {}
    if rec is not None:
        base = {(i, s): n for i, s, n in rec.execute("SELECT item_id, sku_id, base_sweeps FROM targets")}
    results = []
    for (i, sku), p in prod.items():
        p["target_base"] = base.get((i, sku), 0)
        j = judge(p)
        if j["reads"]["BEFORE"] == 0 and not j["tier"]:
            continue
        results.append({"item_id": i, "sku_id": sku, "category": p["category"], **j})
    log("4/4 comparison + reports ...")
    did = did_rows(results)
    daily = badges_daily(main, cache)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for r in au.results:                       # a check that flagged rows is never shown as a clean PASS
        if r["result"] == "PASS" and r["rows_flagged"]:
            r["result"] = "FLAG"
    write_csv(out / "audit_checks.csv", au.results, ["check", "rule", "severity", "rows_checked",
              "rows_flagged", "share", "result", "detail", "examples"])
    flat = []
    for r in results:
        row = {k: v for k, v in r.items() if k not in ("reads", "median")}
        for w, _, _ in WINDOWS:
            row[f"reads_{w}"] = r["reads"][w]
            row[f"median_{w}"] = r["median"][w]
        flat.append(row)
    write_csv(out / "audit_products.csv", flat, ["item_id", "sku_id", "category", "tier",
              "participant", "badge_reads", "sale_reads"] +
              [f"reads_{w}" for w, _, _ in WINDOWS] + [f"median_{w}" for w, _, _ in WINDOWS] +
              ["build_vs_before", "peak_vs_before", "after_vs_before", "peak_vs_after",
               "badge_at_peak", "tool_peak", "verdict"])
    write_csv(out / "audit_did.csv", did, ["category", "tiers", "metric", "n_participants",
              "n_others", "median_participants", "median_others", "rise10_participants",
              "rise10_others", "cut5_participants", "cut5_others", "mean_participants",
              "mean_others", "difference", "low95", "high95"])
    write_csv(out / "audit_badges_daily.csv", daily, ["day_pkt", "category", "listings",
                                                      "campaign", "share"])
    text = summary_text(au, results, did, daily,
                        now or datetime.now(PKT).strftime("%Y-%m-%d %H:%M PKT"))
    (out / "audit_summary.txt").write_text(text, encoding="utf-8")
    for x in (main, cache) + ((rec,) if rec else ()):
        x.close()
    return au, results, did, text


def main_cli(argv=None):
    ap = argparse.ArgumentParser(description="Daraz 11.11 study auditor (read-only)")
    ap.parse_args(argv)
    *_, text = run()
    print()
    print(text)
    print(f"Reports in {OUT}")


if __name__ == "__main__":
    main_cli()
