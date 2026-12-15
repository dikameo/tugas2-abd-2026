import json
import shutil
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
PIPELINE = ROOT / "src" / "pipeline.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
FIXTURE_ROWS = 40


def run_pipeline(raw, out, version="contaminated", max_reject_pct="10"):
    return subprocess.run(
        [
            sys.executable,
            str(PIPELINE),
            "--version", version,
            "--raw", str(raw),
            "--out", str(out),
            "--max-reject-pct", max_reject_pct,
            "--memory-limit", "1GB",
            "--threads", "2",
        ],
        capture_output=True,
        text=True,
    )


def count(path):
    return duckdb.sql(f"SELECT count(*) FROM read_parquet('{path}')").fetchall()[0][0]


@pytest.fixture
def raw(tmp_path):
    target = tmp_path / "raw"
    shutil.copytree(FIXTURES, target)
    return target


def test_bad_rows_are_quarantined_and_counts_add_up(raw, tmp_path):
    out = tmp_path / "out"
    result = run_pipeline(raw, out)
    assert result.returncode == 0, result.stdout
    clean = count(out / "clean" / "*" / "*" / "*.parquet")
    rejected = count(out / "rejected" / "*.parquet")
    assert clean + rejected == FIXTURE_ROWS
    reasons = dict(
        duckdb.sql(
            f"SELECT reject_reason, count(*) FROM read_parquet('{out}/rejected/*.parquet') GROUP BY 1"
        ).fetchall()
    )
    assert reasons == {
        "quantity_nonpositive": 1,
        "orphan_sku_id": 1,
        "orphan_store_id": 1,
    }
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["totals"] == {
        "input_rows": FIXTURE_ROWS,
        "clean_rows": clean,
        "rejected_rows": rejected,
    }
    assert "agg/daily.parquet" in manifest["files"]
    assert not (tmp_path / "out.staging").exists()


def test_empty_promo_id_is_not_rejected(raw, tmp_path):
    out = tmp_path / "out"
    assert run_pipeline(raw, out).returncode == 0
    empty = duckdb.sql(
        f"SELECT count(*) FROM read_parquet('{out}/clean/*/*/*.parquet') WHERE promo_id IS NULL"
    ).fetchall()[0][0]
    assert empty > 0
    assert (
        duckdb.sql(
            f"SELECT count(*) FROM read_parquet('{out}/rejected/*.parquet') WHERE promo_id IS NULL"
        ).fetchall()[0][0]
        == 3
    )


def test_two_runs_produce_identical_output(raw, tmp_path):
    out = tmp_path / "out"
    assert run_pipeline(raw, out).returncode == 0
    first = (out / "manifest.json").read_text()
    assert run_pipeline(raw, out).returncode == 0
    assert (out / "manifest.json").read_text() == first


def test_wrong_schema_exits_with_code_2(raw, tmp_path):
    sales = raw / "retail_contaminated_dataset" / "sales_transactions.csv"
    sales.write_text(sales.read_text().replace("quantity", "qty", 1))
    out = tmp_path / "out"
    assert run_pipeline(raw, out).returncode == 2
    assert not out.exists()


def test_reject_rate_over_limit_exits_with_code_1(raw, tmp_path):
    out = tmp_path / "out"
    assert run_pipeline(raw, out, max_reject_pct="1").returncode == 1
    assert not out.exists()


def test_clean_version_has_empty_inventory_flags(raw, tmp_path):
    shutil.move(raw / "retail_contaminated_dataset", raw / "retail_clean_dataset")
    out = tmp_path / "out"
    assert run_pipeline(raw, out, version="clean").returncode == 0
    assert count(out / "agg" / "inventory_flags.parquet") == 0
