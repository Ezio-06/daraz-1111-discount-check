"""Builds results/price_tool_split.csv and the two result charts (SVG, light + dark) from the audit CSVs.

Run from the repo root:  python tools/make_results.py
Needs only the standard library.
"""
import csv
from html import escape
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES, OUT = ROOT / "results", ROOT / "assets" / "results"
CUT = -0.05
THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "grid": "#d1d9e0", "bar": "#2a78d6", "bar2": "#eb6834"},
    "dark": {"text": "#e6edf3", "muted": "#9198a1", "grid": "#3d444d", "bar": "#58a6ff", "bar2": "#ff9b66"},
}


def trimmed_mean(v, cut=0.05):
    v = sorted(v)
    k = int(len(v) * cut)
    v = v[k:len(v) - k] or v
    return sum(v) / len(v)


def tool_split():
    by = defaultdict(list)
    with open(RES / "audit_products.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["tier"] in ("1", "2") and r["peak_vs_before"] not in ("", None):
                by[r["tool_peak"] or "(none read)"].append(float(r["peak_vs_before"]))
    rows = [{"tool": t, "products": len(v), "mean_change": round(trimmed_mean(v), 4),
             "share_cut_5pct": round(sum(1 for x in v if x <= CUT) / len(v), 4)}
            for t, v in sorted(by.items(), key=lambda kv: -len(kv[1]))]
    with open(RES / "price_tool_split.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return rows


def did_rows():
    out = {}
    with open(RES / "audit_did.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["tiers"] == "1+2" and r["metric"] == "peak_vs_before" and r["difference"]:
                out[r["category"]] = (float(r["difference"]), float(r["low95"]), float(r["high95"]),
                                      int(r["n_participants"]), int(r["n_others"]))
    return out


def svg_head(w, h, c, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{title}" font-family="Segoe UI, Helvetica, Arial, sans-serif">')


def diff_chart(theme, data):
    c = THEMES[theme]
    cats = sorted((k for k in data if k != "ALL"), key=lambda k: data[k][0])
    cats = cats + ["ALL"]
    W, left, right, top, row = 760, 190, 40, 56, 30
    H = top + row * len(cats) + 46
    lo, hi = -0.12, 0.02
    x = lambda v: left + (v - lo) / (hi - lo) * (W - left - right)
    s = [svg_head(W, H, c, "Price change of Daraz 11.11 participants minus others, at the sale peak, by category")]
    s.append(f'<text x="16" y="24" font-size="15" font-weight="600" fill="{c["text"]}">'
             f'Sale-peak price change, badge participants minus other listings</text>')
    s.append(f'<text x="16" y="42" font-size="12" fill="{c["muted"]}">vs the same listings before the sale. '
             f'Bar = trimmed-mean difference, line = 95% range.</text>')
    for t in (-0.10, -0.08, -0.06, -0.04, -0.02, 0.0):
        s.append(f'<line x1="{x(t):.1f}" y1="{top - 6}" x2="{x(t):.1f}" y2="{top + row * len(cats)}" '
                 f'stroke="{c["grid"]}" stroke-width="{1.6 if t == 0 else 0.8}"/>')
        s.append(f'<text x="{x(t):.1f}" y="{top + row * len(cats) + 16}" font-size="11" text-anchor="middle" '
                 f'fill="{c["muted"]}">{t * 100:+.0f}%</text>')
    for i, k in enumerate(cats):
        d, l, h, n1, n2 = data[k]
        y = top + i * row + row / 2
        col = c["bar2"] if k == "ALL" else c["bar"]
        s.append(f'<text x="{left - 10}" y="{y + 4:.1f}" font-size="12" text-anchor="end" '
                 f'font-weight="{600 if k == "ALL" else 400}" fill="{c["text"]}">{escape(k)}</text>')
        s.append(f'<rect x="{x(min(d, 0)):.1f}" y="{y - 7:.1f}" width="{abs(x(d) - x(0)):.1f}" height="14" fill="{col}" opacity="0.85"/>')
        s.append(f'<line x1="{x(l):.1f}" y1="{y:.1f}" x2="{x(h):.1f}" y2="{y:.1f}" stroke="{c["text"]}" stroke-width="1.4"/>')
        s.append(f'<text x="{W - right + 6}" y="{y + 4:.1f}" font-size="11" fill="{c["muted"]}">{d * 100:+.1f}%</text>')
    s.append("</svg>")
    return "\n".join(s)


def tool_chart(theme, rows):
    c = THEMES[theme]
    rows = [r for r in rows if r["products"] >= 15 and r["tool"] != "(none read)"]
    W, left, top, row = 760, 230, 56, 38
    H = top + row * len(rows) + 30
    x = lambda v: left + v * (W - left - 70)
    s = [svg_head(W, H, c, "Share of listings cut 5% or more at the sale peak, by Daraz price tool")]
    s.append(f'<text x="16" y="24" font-size="15" font-weight="600" fill="{c["text"]}">'
             f'Share of listings cut by 5% or more at the sale peak, by price tool</text>')
    s.append(f'<text x="16" y="42" font-size="12" fill="{c["muted"]}">Tool = the tag Daraz puts on how the shown price is made. '
             f'Products and mean change in brackets.</text>')
    for i, r in enumerate(rows):
        y = top + i * row + row / 2
        sh = r["share_cut_5pct"]
        label = {"-1": "-1 (no promotion tag)"}.get(r["tool"], r["tool"])
        s.append(f'<text x="{left - 10}" y="{y - 2:.1f}" font-size="12" text-anchor="end" fill="{c["text"]}">{escape(label)}</text>')
        s.append(f'<text x="{left - 10}" y="{y + 12:.1f}" font-size="10.5" text-anchor="end" fill="{c["muted"]}">'
                 f'({r["products"]:,} products, {r["mean_change"] * 100:+.1f}%)</text>')
        s.append(f'<rect x="{left}" y="{y - 9:.1f}" width="{x(1) - left:.1f}" height="18" fill="{c["grid"]}" opacity="0.5"/>')
        s.append(f'<rect x="{left}" y="{y - 9:.1f}" width="{max(x(sh) - left, 1):.1f}" height="18" fill="{c["bar"]}"/>')
        s.append(f'<text x="{x(1) + 6:.1f}" y="{y + 4:.1f}" font-size="12" fill="{c["text"]}">{sh * 100:.0f}%</text>')
    s.append("</svg>")
    return "\n".join(s)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows, data = tool_split(), did_rows()
    for theme in THEMES:
        (OUT / f"diff_by_category-{theme}.svg").write_text(diff_chart(theme, data), encoding="utf-8")
        (OUT / f"price_tool-{theme}.svg").write_text(tool_chart(theme, rows), encoding="utf-8")
    print("wrote", RES / "price_tool_split.csv", "and", len(THEMES) * 2, "charts in", OUT)


if __name__ == "__main__":
    main()
