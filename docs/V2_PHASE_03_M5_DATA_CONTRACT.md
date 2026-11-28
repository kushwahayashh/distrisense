# v2 Phase 3 — proposed M5 weekly-sales contract

**Status:** Reviewable contract, not an adapter, forecast run or permission to publish M5 data. Based on the local source headers/identifiers and calendar only; no sales outcomes were inspected to choose items. **M5 is restricted to non-commercial research** under the user-supplied competition rules (see [Phase 2 review](V2_PHASE_02_M5_ACCESS_REVIEW.md), PR #2). Keep the accepted synthetic demo untouched.

## Reproducible 40-pair sample

Use `sales_train_validation.csv` and `calendar.csv` from the locally acquired M5 Accuracy competition. For this first spike, pick the lexicographically first **eight** distinct `store_id` values and the lexicographically first **five** `item_id` values common to all eight stores, using only the six ID columns of the sales file. This selection must not inspect held-out sales, forecast metrics or planning-week outcomes; if an item fails later quality checks, report that failure instead of silently selecting a better performer.

The local ID-only scan yields these frozen mappings:

| Canonical store | M5 store | Canonical SKU | M5 item |
|---|---|---|---|
| S01 | CA_1 | K01 | FOODS_1_001 |
| S02 | CA_2 | K02 | FOODS_1_002 |
| S03 | CA_3 | K03 | FOODS_1_003 |
| S04 | CA_4 | K04 | FOODS_1_004 |
| S05 | TX_1 | K05 | FOODS_1_005 |
| S06 | TX_2 | — | — |
| S07 | TX_3 | — | — |
| S08 | WI_1 | — | — |

The store and SKU mappings are **independent**: use the Cartesian product of these eight stores and five items (40 pairs), not the five rows of this table as matched pairs. The local `sales_train_validation.csv` contains all 40 ID pairs. It has 30,490 rows overall, 10 stores and 3,049 items; this check is ID presence, **not** assurance of nonzero or uncensored sales. The selected stores span three M5 states; do not label the prototype's two synthetic regions as real M5 regions. Original source IDs belong in a private provenance manifest, not the accepted `engine_results/` files.

## Calendar, week window and splitting policy

- Map `d_####` to `date` through `calendar.csv` using a unique `d` key. Verify exactly seven contiguous dates per complete week, all Monday through Sunday. Do **not** aggregate by M5's `wm_yr_wk`: confirm week boundaries by date instead.
- Use only `sales_train_validation.csv` through `d_1913`, which maps to **Sunday 2016-04-24**. The 52 complete history weeks are Monday **2015-04-27** (`d_1550`) through Sunday **2016-04-24** (`d_1913`), inclusive. The proposed next week is **2016-04-25 through 2016-05-01** (`d_1914`–`d_1920`), not the accepted synthetic planning dates.
- Week numbers are relative to this real-data window: 1–4 warm-up, 5–40 fit (**2015-05-25 through 2016-01-31**), 41–52 holdout (**2016-02-01 through 2016-04-24**), refit 5–52 only **after** selecting a method, and planning week 53. This is **480 holdout store–SKU–weeks**. Holdout scoring may use previous *observed* holdout weeks as lag inputs only in a clearly labeled **one-week-ahead rolling-origin** evaluation; the fitted model must not use holdout targets.
- `sales_train_evaluation.csv` includes dates beyond `d_1913`. Keep it **completely outside sample selection, adapter training inputs, feature fitting and holdout model selection**. Any later scoring of the fixed week-53 plan against actual observed sales requires a separate, explicit post-forecast evaluation; never call those sales true unconstrained demand.

## Adapter boundary (for the later implementation PR)

The existing input contract is one row per store × SKU × Monday:

```text
week_start,store_id,sku_id,units_sold
2015-04-27,S01,K01,<sum of seven observed daily units>
```

The example row specifies the **shape only**; it is not a real M5 observation and must not be copied into the demo. Produce exactly **2,080** weekly observations (40 pairs × 52 weeks) only when every required daily value and calendar day is present and valid. `units_sold` is a nonnegative **integer** in units sold, including genuine observed zero sales. Reject missing/unparseable daily values, duplicate day keys, missing dates or partial weeks with a named source file/day/pair; do not silently fill missing data with zero. Log all-zero or short active histories as suitability warnings for the later forecasting review rather than filtering them based on holdout performance. These data are *observed sales* and may be censored by stockouts.

`backend/src/schemas.py::to_weekly` should then receive the validated records and produce `store_id,sku_id,week,demand` for weeks 1–52. Forecast CSV stays `store_id,sku_id,planning_week,method,P50,P60,P70,P80,P90,P95,used_pooled_residuals`. Forecast quantiles stay decimal; eventual targets use `max(0, ceil(quantile) - opening_units)`.

**Known engine blockers:** `backend/src/config.py` hardcodes the synthetic `HISTORY_START_DATE` and week windows, and `backend/src/engine.py::run_pipeline` generates synthetic data; `backend/src/evaluation.py::save_results` labels its selection metadata `synthetic_data: true`. A future *isolated* real-data entry point must pass the validated weekly frame into forecasting, preserve actual M5 dates in provenance, use truthful source labels, and write to a new candidate directory. It must not change synthetic config/artifacts or call the existing synthetic pipeline as though it loaded M5. The fixed 40-row/53-week checks also live in `backend/src/engine.py` and `backend/src/targets.py`; variable-network support is a separate later phase.

## Provenance, safety and review gate

For the private local experiment record the official source link/rules acceptance, original filename/size/checksum, deterministic ID mapping, date window, explicit holdout policy, version/seed and `data_source: m5_real_sales`. If planning is added later, label `supply_source: simulated` separately: M5 does not supply opening stock, warehouse batches, route capacities or expiry. Do not commit raw data, real sales rows, personal Kaggle credentials, held-out targets, or computed public M5 outputs pending a publication-rights decision. No synthetic hidden-truth or synthetic demand-draw evaluation can be presented as real-data performance.

**Phase 3 exit for this contract:** mapping, week boundaries, strict missingness rule and leakage boundary are specified above; review this PR before the Phase 4 adapter is written. The later adapter must verify actual daily completeness/zero patterns rather than assuming ID presence implies usable demand. Phase 2 access PR and this contract PR remain separate until reviewed.
