# v2 Phase 4 — local M5 weekly-sales adapter

**Research-only, non-commercial.** See the [Phase 2 M5 rules review](V2_PHASE_02_M5_ACCESS_REVIEW.md) and the [Phase 3 mapping contract](V2_PHASE_03_M5_DATA_CONTRACT.md). Do not commit source CSVs, generated real-sales rows, credentials, or derived public outputs. This stage does **not** train a forecaster, alter accepted synthetic artifacts or supply real inventory.

From `backend/`, with its pinned backend environment, run:

```bash
python -m src.m5_adapter \
  --sales /path/to/m5-forecasting-accuracy/sales_train_validation.csv \
  --calendar /path/to/m5-forecasting-accuracy/calendar.csv \
  --output /path/outside/distrisense/weekly_m5_private.csv
```

The output must be a new file **outside the app repository** and is never overwritten. The adapter reads only `sales_train_validation.csv`, validates the fixed eight-store × five-item selection, maps exactly `d_1550`–`d_1913` to complete Monday–Sunday weeks, and emits 2,080 rows in the unchanged `week_start,store_id,sku_id,units_sold` input schema. `sales_train_evaluation.csv` is refused (week-53 sales remain out of scope). Missing, negative, fractional or malformed daily values, calendar gaps, duplicate IDs, missing pairs and partial weeks are errors with file/row/column context, not zero-filled. True observed zeros remain zeros. No source prices or future-day values enter this first adapter.

Verification on the locally held M5 files produced **2,080 validated weekly rows** in a private temporary location; no rows were published and no model was trained. The backend suite passed **183 tests** including 17 new synthetic-fixture adapter tests; the four existing delivery-verifier commands also passed. This is not a real-sales forecasting score, model selection, data-license grant, or market-readiness claim.

**Next gate:** Phase 5 input-quality checks and leakage-safe real-sales backtesting design. The existing `backend/src/engine.py::run_pipeline` still generates synthetic data, and `backend/src/evaluation.py::save_results` labels selection metadata as synthetic; do **not** run that pipeline on M5 or copy this CSV into accepted `engine_results/`.
