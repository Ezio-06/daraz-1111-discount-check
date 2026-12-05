"""Does the price tool Daraz tags a listing with (singleToolCode) explain who got a real cut?

For listings with 8+ BEFORE and 3+ PEAK readings, groups them by the tool most often seen at PEAK and
prints the price change, share cut by 5%+, the change of the crossed-out price, and the "% off" label
before and at the peak. Read-only. Run from the repo root after audit_daraz.py has built data/audit.db:

    python tools/tool_check.py
"""
import sqlite3
import statistics as st
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
PKT = timezone(timedelta(hours=5))
WINDOWS = [("BEFORE", "2026-10-17", "2026-10-28"), ("BUILD", "2026-10-28", "2026-11-10"),
           ("PEAK", "2026-11-10", "2026-11-13"), ("AFTER", "2026-11-13", "2026-12-01")]


def window(t):
    d = datetime.fromisoformat(t).astimezone(PKT).date().isoformat()
    for name, a, b in WINDOWS:
        if a <= d < b:
            return name


def med(v):
    return st.median(v) if v else None


def main():
    main_db = sqlite3.connect(f"file:{DATA / 'daraz.db'}?mode=ro", uri=True)
    audit_db = sqlite3.connect(f"file:{DATA / 'audit.db'}?mode=ro", uri=True)
    runs = {r: window(s) for r, s in main_db.execute(
        "SELECT run_id, started_at FROM runs WHERE status IN ('ok', 'partial')")}
    tool = {(r, c, i): t for r, c, i, t in audit_db.execute(
        "SELECT run_id, category, item_id, tool_code FROM badges")}
    prod = defaultdict(lambda: defaultdict(list))
    for r, i, c, sku, p, o in main_db.execute(
            "SELECT run_id, item_id, category, sku_id, price, original_price FROM snapshots WHERE price > 0"):
        w = runs.get(r)
        if w:
            prod[(i, sku)][w].append((p, o or 0, tool.get((r, c, i))))
    rows = []
    for d in prod.values():
        if len(d.get("BEFORE", [])) < 8 or len(d.get("PEAK", [])) < 3:
            continue
        tp = Counter(x[2] for x in d["PEAK"]).most_common(1)[0][0]
        tb = Counter(x[2] for x in d["BEFORE"]).most_common(1)[0][0]
        pb, pp = med([x[0] for x in d["BEFORE"]]), med([x[0] for x in d["PEAK"]])
        ob, op = med([x[1] for x in d["BEFORE"]]), med([x[1] for x in d["PEAK"]])
        rows.append((tb, tp, pp / pb - 1, (op / ob - 1) if ob and op else None,
                     (1 - pb / ob) if ob else None, (1 - pp / op) if op else None))
    print(f"{len(rows)} listings with 8+ BEFORE and 3+ PEAK readings\n")
    print("tool at PEAK | listings | mean price change | cut >=5% | crossed-out change | label before | label at peak")
    groups = defaultdict(list)
    for r in rows:
        groups[r[1]].append(r)
    for t, v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        pc = [x[2] for x in v]
        oc = [x[3] for x in v if x[3] is not None]
        lb = [x[4] for x in v if x[4] is not None]
        lp = [x[5] for x in v if x[5] is not None]
        print(t, len(v), f"{st.mean(pc):+.3f}", f"{sum(1 for x in pc if x <= -.05) / len(pc):.2f}",
              f"{st.mean(oc):+.3f}" if oc else "-", f"{st.mean(lb):.3f}" if lb else "-",
              f"{st.mean(lp):.3f}" if lp else "-")
    print("\nbefore -> peak tool (most common pairs):")
    for pair, n in Counter((r[0], r[1]) for r in rows).most_common(8):
        print(" ", pair, n)
    print("\nNote: for tool -1 (no discount shown) the label and crossed-out columns are not meaningful.")


if __name__ == "__main__":
    main()
