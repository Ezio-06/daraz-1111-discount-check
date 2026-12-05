<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/banner-dark.svg">
  <img alt="Are Daraz's 11.11 discounts real? About 10,300 listings in 10 categories, every 6 hours, from mid-October until after the sale." src="assets/diagrams/banner-light.svg" width="100%">
</picture>

![Python 3](https://img.shields.io/badge/python-3-3776AB?logo=python&logoColor=white)
![One dependency](https://img.shields.io/badge/dependencies-requests-2a78d6)
![SQLite](https://img.shields.io/badge/data-SQLite-003B57?logo=sqlite&logoColor=white)
![Status: collection finished](https://img.shields.io/badge/status-collection%20finished-2da44e)

Every year Daraz's 11.11 sale is covered in "up to 70% off" labels. The question this project asks: **how many of those discounts are real price cuts, and how many are prices that went up first and came back "down"?**

To answer it, a collector recorded about 10,300 listings in 10 categories every 6 hours, from 17 October to 30 November 2026, and an auditor compared each listing's price before, during and after the sale.

**[The short answer](#the-short-answer)** · **[Results](#results)** · **[What we can't claim](#what-we-cant-claim)** · **[How it was done](#how-it-was-done)** · **[What changed from the plan](#what-changed-from-the-plan)** · **[Data quality](#data-quality)** · **[Run it yourself](#run-it-yourself)** · **[Who did what](#who-did-what)**

---

## The short answer

- **Some discounts were real, but small.** Listings that carried Daraz's 11.11 campaign badge were on average **5.0% cheaper** at the sale peak (10–12 Nov) than before the sale (95% range: 4.7% to 5.3% cheaper) compared with all other listings, which did not move (0.0%). 46% of badge listings were cut by 5% or more; 2% of the others were.
- **No sign of a general "raise first, discount later" pattern.** In the two weeks before the sale, badge listings rose by 0.3% relative to the others (95% range +0.1% to +0.5%). One category stands out: smart watches rose by 2.6% (range +1.5% to +4.2%), and 15% of its badge listings rose 10% or more, against 3% of the others.
- **The cuts did not bounce back.** Prices after the sale (13–30 Nov) stayed at the sale level: 4.9% below the pre-sale level, 0.1% from the peak.
- **The big "% off" labels did not change.** Most listings show a standing discount label (a typical one is about 24% off). On those listings the label, the crossed-out price and the real price were the same before, during and after the sale. The real cuts sat on listings that Daraz had put into a promotion (tag `promPrice`): 56% of those were cut by 5% or more.
- **The crossed-out price was not inflated for 11.11.** It stayed flat in every group we looked at (between +0.2% and +0.9% on average).

These are statements about **listed** prices on about 9,900 followed listings. Read [what we can't claim](#what-we-cant-claim) before quoting them.

---

## Results

### How much cheaper were badge listings at the peak?

Each bar compares the same listings before the sale and at the peak, badge listings minus the others, per category.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/results/peak_gap-dark.svg">
  <img alt="Peak price change, badge listings minus others: small kitchen appliances -8.5%, oil and ghee -7.4%, face masks -5.9%, laptops -5.5%, sneakers -5.4%, earbuds -4.7%, refrigerators -4.6%, smart watches -4.6%, women's lawn -3.8%, smartphones -2.0%, all categories -5.0%." src="assets/results/peak_gap-light.svg" width="100%">
</picture>

| Category | Badge listings | Others | Peak vs before (badge minus others) | Pre-sale build-up (same measure) |
|---|---:|---:|---|---|
| Small kitchen appliances | 72 | 885 | −8.5% [−9.9, −7.3] | +0.2% [−0.6, +1.2] |
| Oil & ghee | 202 | 895 | −7.4% [−8.3, −6.4] | −0.8% [−1.5, −0.1] |
| Face masks & packs | 161 | 777 | −5.9% [−7.1, −4.9] | +0.0% [−1.1, +0.9] |
| Laptops | 90 | 516 | −5.5% [−7.0, −4.2] | −1.0% [−1.7, −0.2] |
| Men's sneakers | 257 | 702 | −5.4% [−6.3, −4.7] | +0.0% [−0.0, +0.0] |
| Wireless earbuds | 82 | 756 | −4.7% [−5.9, −3.4] | −0.2% [−1.1, +1.2] |
| Refrigerators | 109 | 747 | −4.6% [−5.4, −3.8] | +0.0% [−0.2, +0.5] |
| Smart watches | 259 | 610 | −4.6% [−5.5, −3.5] | **+2.6% [+1.5, +4.2]** |
| Women's lawn | 61 | 860 | −3.8% [−5.0, −2.7] | +0.3% [−0.1, +3.5] |
| Smartphones | 242 | 858 | −2.0% [−2.6, −1.4] | +0.4% [+0.2, +0.8] |
| **All categories** | **1,535** | **7,606** | **−5.0% [−5.3, −4.7]** | **+0.3% [+0.1, +0.5]** |

How to read it: trimmed mean (top and bottom 5% dropped) of each listing's price change, badge group minus the other group, with a 95% bootstrap range (1,000 resamples, fixed seed). Groups under 10 listings are skipped. Counts are the listings in the peak comparison. Tiers 1 and 2 only (listings followed from before the sale; see [How it was done](#how-it-was-done)). The full table, including "after the sale", is in [`results/audit_did.csv`](results/audit_did.csv).

The "control" category (oil & ghee) is not a clean control: it had badge listings too (12% on the first badge day), and they were cut like the rest. Its non-badge listings are the baseline.

### Where did the cuts come from?

Daraz tags each shown price with the tool that made it. Splitting the listings by that tag at the peak:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/results/price_tool-dark.svg">
  <img alt="Share of listings cut by 5% or more at the sale peak: promPrice 56%, shopPromPrice_newProdPrice 31%, flashSale 29%, shopPromPrice_choiceEarlyBird 27%, mockedSalePrice 2%, no promotion tag 0.1%." src="assets/results/price_tool-light.svg" width="100%">
</picture>

| Tag at peak | Listings | Mean price change vs before | Cut by 5%+ |
|---|---:|---:|---:|
| `-1` (no promotion) | 4,286 | +0.0% | 0.1% |
| `mockedSalePrice` | 3,399 | +0.0% | 2.0% |
| `promPrice` | 1,346 | −6.0% | 55.9% |
| `flashSale` | 80 | −2.9% | 28.7% |
| `shopPromPrice_newProdPrice` | 16 | −8.3% | 31.2% |
| `shopPromPrice_choiceEarlyBird` | 15 | −3.2% | 26.7% |

`mockedSalePrice` carries no promotion id in the feed. In a separate check of 1,628 such listings ([`tools/tool_check.py`](tools/tool_check.py): 8+ readings before the sale and 3+ at the peak), their price, crossed-out price and "% off" label (about 24%) were the same before the sale and at the peak. `promPrice` carries a promotion id, and 471 listings moved from `mockedSalePrice` before the sale to `promPrice` at the peak: those are the ones that got cut. **This is read from how the tags behave, not from any Daraz document.** Daraz does not say what the tags mean, and we cannot see whether a crossed-out price was ever the real selling price. Data: [`results/price_tool_split.csv`](results/price_tool_split.csv).

### Per-listing verdicts

Each followed listing also gets one verdict (tiers 1 and 2, 9,874 listings):

| Verdict | Badge listings | Others |
|---|---:|---:|
| Real discount (peak at least 5% below before) | 692 | 156 |
| Discount label shown, price unchanged | 570 | 2,706 |
| No real change | 153 | 4,442 |
| Pre-sale rise, no cut | 45 | 1 |
| Level shift, no real cut (price after the sale 10%+ above before) | 20 | 126 |
| Real cut vs a new level | 5 | 28 |
| Not enough readings | 165 | 760 |

"Discount label shown, price unchanged" means a "% off" label of 5% or more at the peak with no 5% price drop against the same listing's earlier price. For the 2,706 non-badge listings this is mostly the standing label described above. It is not a claim that the label is false, only that it did not come with a price change. The verdict counts depend on the thresholds below; the badge-versus-others comparison above does not.

---

## What we can't claim

- **Listed prices only.** Vouchers, coupons, coins and card discounts applied at checkout are not in the feed. A "real" price in this study is the price the listing shows.
- **We cannot say whether a crossed-out price was ever paid.** We can say it did not go up for 11.11.
- **The badge group is not randomly chosen.** Daraz picked which listings carry the campaign badge, and the badge was only visible from 3 November. Listings in the badge group may differ from the others in ways we can't see. "Badge listings were cut and others were not" is a fact about the data, not proof that the badge caused the cut.
- **Listings that disappeared are not in the results.** 930 of 9,874 followed listings (9%) lack enough readings at the peak or after the sale, most likely because they left the top 40 of their band or were delisted. The rate is similar for badge (10%) and other (9%) listings, but those listings' prices are unknown.
- **Big categories are samples.** One sweep sees the top 40 in each of up to 30 price bands; the biggest categories are only 13–30% covered (see [coverage](#how-it-was-done)). Verdicts only use listings seen often enough before and during the sale.
- **Cheapest variant only.** The feed shows each listing's cheapest variant. A price jump with a different `sku_id` is treated as a variant switch, not a price change (991 of 27,037 listings switched at some point).
- **Seasonal and ranking effects exist.** Women's lawn is seasonal, and a listing whose price crosses a band edge can drop out of its band's top 40.
- **One sale, one marketplace, one year.** Nothing here says how Daraz behaves in other sales or how other marketplaces behave.

---

## How it was done

### Collection

Daraz category pages load their listings from a JSON feed behind the page, and that feed works with a plain request: no browser, no login. One catch turned up on day one:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/price_bands-dark.svg">
  <img alt="Problem: the feed returns page 1 again for page 2 and 3. Fix: cut each category into up to 30 price bands and read page 1 of each band, up to 40 listings each." src="assets/diagrams/price_bands-light.svg" width="100%">
</picture>

So instead of paging, each category is cut into price bands. Small categories end up fully covered. Big ones are covered as "the top 40 in each of 30 price bands", which still gives about 1,000 listings per category, spread across every price level instead of just the cheapest or most popular.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/pipeline-dark.svg">
  <img alt="Pipeline: Daraz feed, raw answer saved gzipped, checks, SQLite. A reparse path rebuilds any sweep from the raw files." src="assets/diagrams/pipeline-light.svg" width="100%">
</picture>

- **Polite by design.** One request every 6 seconds. A sweep is 300 requests and takes about 30 minutes. If three requests fail in a row, the sweep stops and the next try waits 1 h, then 2 h, up to 12 h.
- **Raw first.** Every answer is saved, compressed, before it's parsed, so any sweep can be rebuilt without downloading again. The raw files were about 2 GB; they are not in this repo, and the author deleted them after checking that the database matched them (every price and listing count re-read from raw equalled the database, 0 rows flagged, and the audit gives identical results when run from the database alone). The databases are kept as one 70 MB archive that is also not in this repo.
- **The categories,** picked to test one hypothesis: *categories where shoppers can't easily check a "normal" price get more fake discounts.* Tight margins: smartphones, laptops, refrigerators. Discount-heavy: smart watches, wireless earbuds, small kitchen appliances, men's sneakers, women's lawn, face masks. Control: oil & ghee.

How much of each category one sweep sees:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/charts/coverage-dark.svg">
  <img alt="Coverage per sweep: laptops 94%, refrigerators 91%, face masks 90%, smartphones 59%, men's sneakers 55%, oil and ghee 40%, smart watches 30%, kitchen appliances 14%, earbuds 14%, women's lawn 13%." src="assets/charts/coverage-light.svg" width="100%">
</picture>

### Analysis

A separate auditor ([`audit_daraz.py`](audit_daraz.py)) only reads the database and the raw files. Rules are written at the top of the file. In short:

- **Windows** (Pakistan time, by sweep start): BEFORE 17–27 Oct, BUILD 28 Oct–9 Nov, PEAK 10–12 Nov, AFTER 13–30 Nov. A listing's price in a window is the median of its readings.
- **A listing** is an item plus its variant (`sku_id`).
- **Tier 1:** at least 8 BEFORE and 8 BUILD+PEAK sweeps. **Tier 2:** came in with the 26 October re-ranking: at least 6 BEFORE sweeps (all after it) and 8 BUILD+PEAK sweeps. Tiers 1 and 2 are what the results use.
- **Badge group:** the campaign badge (an icon of type `campaign`) on at least 2 BUILD+PEAK readings. No badge at all means "others". Exactly one reading is "unclear" and is left out.
- **Thresholds:** a real cut is at least 5% below the BEFORE price; a hike is at least 10% above.
- **Comparison:** per category and overall, trimmed mean of each group's price change, difference with a 95% bootstrap range.

The outputs from the final run are in [`results/`](results): `audit_summary.txt` (start here), `audit_did.csv`, `audit_checks.csv`, `audit_products.csv` (one row per listing) and `audit_badges_daily.csv`.

---

## What changed from the plan

The verdict rules were written down before the sale. The final analysis differs from them in these ways, so nobody has to wonder:

- **Windows.** The plan used the 14 days before the sale as the baseline. The study used 17–27 October (11 days) as BEFORE and treated 28 October to 9 November as a separate BUILD window, so a slow pre-sale rise can be seen on its own.
- **Tier 2 was added** after Daraz re-ranked its listings on 26 October: only about 45% of each sweep matched the earlier listings afterwards.
- **The badge group is new.** The campaign badge was not known at the start; it first showed on 3 November. Splitting listings by it was decided after seeing it. The comparison "badge vs others" is therefore not a pre-registered test.
- **"Pre-sale hike" is defined differently.** The plan said "up 10%+ in the two weeks before the sale and then discounted back". The audit flags a BUILD rise of 10% or more with no 5% cut at the peak ("pre-sale rise, no cut"), because a rise followed by no discount is a different finding from a discount back to the start.
- **Verdict names.** An earlier version called two verdicts "fake". They were renamed ("discount label, price unchanged", "pre-sale rise, no cut") because the evidence shows what happened to the price, not why.
- **The price-tool split was added after the first audit,** when the standing-label pattern showed up. It was not planned.
- **Collection ran longer than the first plan** (to 30 November) so the AFTER window could be measured.

---

## Data quality

- **Parsing bug found by the checks.** Daraz sends some prices with paisa (`"331.1"`). The first parser stripped every non-digit, so Rs 331.1 became Rs 3,311. Nobody spotted it by eye; the band check did. 133 rows in 9 categories were wrong. The parser was fixed (`to_money`) and sweep 1 was rebuilt from its raw files with `--reparse`.
- **Each band answer is checked before it is stored:** more than 20% of listings priced outside the band (the price filter was ignored, or a parsing bug), 80%+ of listings already seen this sweep (Daraz sent a repeat), or an answer that isn't the feed's JSON (block page, captcha, changed site).
- **Final audit, 249 sweeps.** The checks that must be exact all pass with 0 rows flagged: every ok band has a raw file, listings and prices re-read from raw equal the database, and every price is positive and inside its band. Four checks flag rows, and the audit shows them as FLAG, not PASS:

| Check | Flagged |
|---|---|
| Sweeps not clean (blocked, partial, interrupted or stepped aside) | 55 of 249 |
| Gaps over 9 h between usable sweeps | 10 of 203 |
| Sweeps overlapping in time (PC and phone on one connection) | 17 pairs, 7 ended blocked or partial |
| Variant switches | 991 of 27,037 listings |

- **Blocks.** The 5–7 November blocks came from two machines sweeping at the same time from one internet connection. After that a guard let only one sweep run per connection. A review of the logs on 20 November found that later blocked sweeps were usually the first sweep after a restart of the author's PC.
- **Not in this repo:** the local pieces that ran on the author's machines (a phone-based second collector and a recovery job that re-checked listings that fell out of the top 40) and the raw data. The headline results use only the main sweeps (tiers 1 and 2); the recovery job feeds tier 3 only, which is not used in the numbers above. The audit runs without it.

---

## Run it yourself

Needs Python 3 and Windows for the `.bat` helpers (the collector itself runs anywhere).

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python collector.py --test
```

The test reads 2 categories × 6 bands into a separate `data_test/` folder in about 3 minutes, and should end with `sweep 1 finished: ok | 12 bands ok, 0 failed`.

Then double-click `start_collector.bat` to run it in the background (a sweep every 6 hours), and `panel.bat` to check on it. The first sweep also finds the price bands (about 600 requests, an hour); after that a sweep is about 300 requests, 30 minutes. The collector and panel here are the version from 18 October; later changes to the author's local copy are the ones listed under [Data quality](#data-quality).

To re-run the audit on your own data: `python audit_daraz.py` (reads `data/daraz.db`, `data/audit.db`, and `data/raw/` if that folder exists; without it the audit uses the cache in `audit.db` that was built from the raw files and skips the one check that needs the files on disk), then `python tools/make_results.py` to redraw the charts. Tests: `python -m pytest -q test_audit_daraz.py`.

---

## Who did what

- **Me (Ezio):** the question, the design decisions (price bands, raw-first storage, the checks, the verdict rules) and running the collection.
- **Site Scout,** a site-inspection tool I'm building, found the hidden JSON feed and the safe request pace before any collector code was written.

**Tools:** Python, requests, SQLite, VS Code and Git. Claude (Anthropic) for help with coding.

---

<details>
<summary><b>Repo map</b></summary>

| Path | What it is |
|---|---|
| `collector.py` | The collector: band discovery, polite fetching, checks, storage, `--loop`, `--test`, `--reparse`. Only collects, never analyses. |
| `audit_daraz.py`, `auditor.py` | The auditor: reads the data, runs the checks, makes the windows, tiers, verdicts and comparisons. |
| `test_audit_daraz.py` | Tests for the auditor (synthetic data). |
| `panel.py`, `panel.bat`, `start_collector.bat` | Control panel and launcher. |
| `probe_paging.py` | The one-off probe that showed page 2+ of the feed returns page 1. |
| `results/` | The final audit outputs and the price-tool split. |
| `docs/bands.json` | The frozen price bands per category, as discovered on 17 October 2026. |
| `docs/early_numbers.json` | Pre-sale numbers from October (`tools/early_numbers.py`). |
| `tools/` | Scripts that draw the charts and diagrams, and `tool_check.py` (the price-tool check). |
| `data/` *(not in the repo)* | `daraz.db`, raw feed answers, the log. |

**Database tables**

| Table | One row per | Holds |
|---|---|---|
| `runs` | sweep | start / finish time (UTC), status, bands ok / failed, listing count |
| `bands` | band per sweep | category, price range, status, listings returned, listings in band, raw file |
| `products` | listing | name, brand, seller, location, URL (latest values) |
| `snapshots` | listing per sweep | price and crossed-out price (Rs, can have paisa), discount %, variant (sku), stock, sponsored, rank in band |

</details>
