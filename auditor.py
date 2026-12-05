"""
Generic half of the auditor: checks that work for any scraping job. No site-specific knowledge in here.
(The job's own rules live in audit_<job>.py. When a second job uses this, move it to a shared folder.)

A check looks at rows and returns the ids of the rows it flags. The Audit object keeps:
    results   one line per check: name, rule, severity, how many rows flagged, pass/fail, detail
    flags     row id -> list of flag names (so the cleaned table can say WHY a row is suspect)

Severity:
    error     the data is wrong or incomplete (e.g. a row from the wrong city): check FAILS if anything is flagged
    suspect   probably bad values: rows are kept but marked, and left out of the statistics
    info      worth knowing, nothing wrong (e.g. duplicate listings by agents)
"""

from collections import defaultdict


class Audit:
    def __init__(self):
        self.results = []
        self.flags = defaultdict(list)

    def record(self, name, rule, severity, flagged_ids, total, detail=""):
        flagged_ids = list(flagged_ids)
        if severity in ("error", "suspect"):
            for i in flagged_ids:
                self.flags[i].append(name)
        passed = not flagged_ids if severity == "error" else True
        self.results.append({
            "check": name, "rule": rule, "severity": severity, "rows_checked": total,
            "rows_flagged": len(flagged_ids), "share": round(len(flagged_ids) / total, 4) if total else 0,
            "result": "PASS" if passed else "FAIL", "detail": detail,
            "examples": ", ".join(str(i) for i in flagged_ids[:5]),
        })
        return flagged_ids

    # ---------------------------------------------------------------- generic checks
    def required(self, rows, id_key, fields, severity="error"):
        """Every row has a value (not None / empty) in each required field."""
        for f in fields:
            bad = [r[id_key] for r in rows if r.get(f) in (None, "")]
            self.record(f"required: {f}", f"{f} present on every row", severity, bad, len(rows))

    def unique(self, rows, id_key, severity="error"):
        seen, dup = set(), []
        for r in rows:
            if r[id_key] in seen:
                dup.append(r[id_key])
            seen.add(r[id_key])
        return self.record(f"unique: {id_key}", f"{id_key} unique across the dataset", severity, dup, len(rows))

    def equals(self, rows, id_key, field, expected, severity="error"):
        bad = [r[id_key] for r in rows if r.get(field) != expected]
        return self.record(f"{field} == {expected}", f"{field} is '{expected}' on every row", severity, bad, len(rows))

    def rule(self, name, rule, rows, id_key, is_bad, severity="suspect", detail=""):
        """Any row-level rule: is_bad(row) -> True flags the row."""
        bad = [r[id_key] for r in rows if is_bad(r)]
        return self.record(name, rule, severity, bad, len(rows), detail)

    def outside_percentiles(self, rows, id_key, value_key, group_key, lo=0.01, hi=0.99, min_n=20,
                            severity="suspect", name=None):
        """Flag values outside their group's lo-hi percentile range (groups smaller than min_n are skipped)."""
        groups = defaultdict(list)
        for r in rows:
            if r.get(value_key) is not None:
                groups[r[group_key]].append(r[value_key])
        bounds = {g: (percentile(v, lo), percentile(v, hi)) for g, v in groups.items() if len(v) >= min_n}
        bad = [r[id_key] for r in rows if r.get(value_key) is not None and r[group_key] in bounds
               and not bounds[r[group_key]][0] <= r[value_key] <= bounds[r[group_key]][1]]
        detail = "; ".join(f"{g}: {b[0]:,.0f} to {b[1]:,.0f}" for g, b in sorted(bounds.items()))
        checked = sum(len(v) for g, v in groups.items() if g in bounds)
        return self.record(name or f"{value_key} within {group_key} {lo:.0%}-{hi:.0%}",
                           f"{value_key} inside its {group_key}'s {lo:.0%}-{hi:.0%} percentile range",
                           severity, bad, checked, detail)

    def count_vs_expected(self, name, units, tolerance, severity="error"):
        """units: list of (unit, collected, expected). Flags units off by more than `tolerance` (share)."""
        bad = [u for u, got, exp in units if exp and abs(got - exp) / exp > tolerance]
        got_sum = sum(g for _, g, _ in units)
        exp_sum = sum(e or 0 for _, _, e in units)
        return self.record(name, f"collected within {tolerance:.0%} of the site's own count", severity, bad,
                           len(units), f"collected {got_sum:,} of {exp_sum:,} expected ({got_sum / exp_sum:.1%})"
                           if exp_sum else "")


# ---------------------------------------------------------------- small stats helpers

def percentile(values, q):
    """Linear-interpolation percentile (same as Excel PERCENTILE.INC). q in 0..1."""
    v = sorted(values)
    if not v:
        return None
    pos = (len(v) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(v) - 1)
    return v[lo] + (v[hi] - v[lo]) * (pos - lo)


def summary(values):
    """n, median, 25th and 75th percentile."""
    return {"n": len(values), "median": percentile(values, 0.5), "p25": percentile(values, 0.25),
            "p75": percentile(values, 0.75)}


def near_groups(rows, key, value_key, within):
    """Group rows that share `key(row)` and whose value_key lies within `within` (share) of the group's lowest
    value. Returns a list of groups (lists of rows), only groups with 2+ rows."""
    by_key = defaultdict(list)
    for r in rows:
        if r.get(value_key) is not None:
            by_key[key(r)].append(r)
    groups = []
    for members in by_key.values():
        members.sort(key=lambda r: r[value_key])
        current = [members[0]]
        for r in members[1:]:
            if r[value_key] <= current[0][value_key] * (1 + within):
                current.append(r)
            else:
                if len(current) > 1:
                    groups.append(current)
                current = [r]
        if len(current) > 1:
            groups.append(current)
    return groups
