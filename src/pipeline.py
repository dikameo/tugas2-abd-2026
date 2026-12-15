import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import duckdb

EXIT_GATE = 1
EXIT_SCHEMA = 2

SCHEMA = {
    "sales_transactions": {
        "date": "DATE",
        "receipt_id": "VARCHAR",
        "store_id": "VARCHAR",
        "sku_id": "VARCHAR",
        "customer_id": "VARCHAR",
        "quantity": "BIGINT",
        "unit_price": "DOUBLE",
        "total_value": "DOUBLE",
        "channel": "VARCHAR",
        "discount_pct": "DOUBLE",
        "promo_id": "VARCHAR",
    },
    "store_master": {
        "store_id": "VARCHAR",
        "store_name": "VARCHAR",
        "city": "VARCHAR",
        "store_type": "VARCHAR",
        "opening_date": "DATE",
    },
    "sku_master": {
        "sku_id": "VARCHAR",
        "sku_name": "VARCHAR",
        "category": "VARCHAR",
        "subcategory": "VARCHAR",
        "unit_price": "DOUBLE",
        "cost_price": "DOUBLE",
        "brand": "VARCHAR",
    },
    "customer_master": {
        "cust_id": "VARCHAR",
        "age": "BIGINT",
        "gender": "VARCHAR",
        "city": "VARCHAR",
        "loyalty_segment": "VARCHAR",
        "preferred_channel": "VARCHAR",
        "registration_date": "DATE",
    },
    "promotions": {
        "promo_id": "VARCHAR",
        "promo_name": "VARCHAR",
        "start_date": "DATE",
        "end_date": "DATE",
        "discount_pct": "DOUBLE",
        "promo_type": "VARCHAR",
        "target_type": "VARCHAR",
        "target_value": "VARCHAR",
    },
    "sku_inventory_flags": {
        "sku_id": "VARCHAR",
        "flag": "VARCHAR",
        "affected_stores": "VARCHAR",
        "window_start": "DATE",
        "window_end": "DATE",
        "notes": "VARCHAR",
    },
}

UNIQUE_KEYS = {
    "store_master": "store_id",
    "sku_master": "sku_id",
    "customer_master": "cust_id",
    "promotions": "promo_id",
}

CLEAN_COLUMNS = [
    "date",
    "receipt_id",
    "store_id",
    "sku_id",
    "quantity",
    "total_value",
    "channel",
    "discount_pct",
    "promo_id",
]

CLEAN_ORDER = "date, receipt_id, sku_id, store_id, quantity, total_value, channel, discount_pct, promo_id"

REJECT_CASE = """
    CASE
        WHEN date IS NULL THEN 'null_date'
        WHEN store_id IS NULL THEN 'null_store_id'
        WHEN sku_id IS NULL THEN 'null_sku_id'
        WHEN quantity IS NULL OR quantity <= 0 THEN 'quantity_nonpositive'
        WHEN unit_price IS NULL OR unit_price <= 0 THEN 'unit_price_nonpositive'
        WHEN store_id NOT IN (SELECT store_id FROM store_master) THEN 'orphan_store_id'
        WHEN sku_id NOT IN (SELECT sku_id FROM sku_master) THEN 'orphan_sku_id'
        WHEN customer_id IS NOT NULL
             AND customer_id NOT IN (SELECT cust_id FROM customer_master) THEN 'orphan_customer_id'
        WHEN promo_id IS NOT NULL
             AND promo_id NOT IN (SELECT promo_id FROM promotions) THEN 'orphan_promo_id'
    END
"""

CENTS = "CAST(round(total_value * 100) AS BIGINT)"

AGG_QUERIES = {
    "daily": f"""
        SELECT s.date AS date, s.store_id AS store_id, k.category AS category, s.channel AS channel,
               CAST(SUM({CENTS}) AS DOUBLE) / 100 AS revenue,
               CAST(SUM(s.quantity) AS BIGINT) AS units,
               count(*) AS lines
        FROM stage s JOIN sku_master k ON s.sku_id = k.sku_id
        WHERE s.reject_reason IS NULL
        GROUP BY 1, 2, 3, 4
        ORDER BY 1, 2, 3, 4
    """,
    "sku_monthly": f"""
        SELECT CAST(date_trunc('month', date) AS DATE) AS month, sku_id,
               CAST(SUM({CENTS}) AS DOUBLE) / 100 AS revenue,
               CAST(SUM(quantity) AS BIGINT) AS units
        FROM stage
        WHERE reject_reason IS NULL
        GROUP BY 1, 2
        ORDER BY 1, 2
    """,
    "dim_store": """
        SELECT store_id, store_name, city FROM store_master ORDER BY store_id
    """,
    "dim_sku": """
        SELECT sku_id, sku_name, category, brand FROM sku_master ORDER BY sku_id
    """,
}


class SchemaError(Exception):
    pass


class GateError(Exception):
    pass


def log(message):
    print(message, flush=True)


def quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def csv_source(path, table):
    types = ", ".join(f"{quote(c)}: {quote(t)}" for c, t in SCHEMA[table].items())
    return f"read_csv({quote(path)}, header=true, types={{{types}}})"


def check_header(con, path, table):
    if not path.is_file():
        raise SchemaError(f"file tidak ditemukan: {path}")
    rows = con.execute(
        f"DESCRIBE SELECT * FROM read_csv({quote(path)}, header=true, all_varchar=true)"
    ).fetchall()
    found = [r[0] for r in rows]
    expected = list(SCHEMA[table])
    if len(found) != len(set(found)) or set(found) != set(expected):
        raise SchemaError(f"{path.name}: kolom {found} tidak sesuai SCHEMA {expected}")


def load_inputs(con, source, with_flags):
    tables = ["store_master", "sku_master", "customer_master", "promotions"]
    if with_flags:
        tables.append("sku_inventory_flags")
    for table in tables + ["sales_transactions"]:
        check_header(con, source / f"{table}.csv", table)
    for table in tables:
        con.execute(
            f"CREATE TABLE {table} AS SELECT * FROM {csv_source(source / f'{table}.csv', table)}"
        )
    for table, key in UNIQUE_KEYS.items():
        dup = con.execute(f"SELECT count(*) - count(DISTINCT {key}) FROM {table}").fetchone()[0]
        if dup:
            raise SchemaError(f"{table}.{key} memiliki {dup} nilai duplikat")
    if not with_flags:
        columns = ", ".join(f"CAST(NULL AS {t}) AS {c}" for c, t in SCHEMA["sku_inventory_flags"].items())
        con.execute(f"CREATE TABLE sku_inventory_flags AS SELECT {columns} WHERE false")


def build_stage(con, source):
    raw_columns = ", ".join(SCHEMA["sales_transactions"])
    con.execute(
        f"""
        CREATE TABLE stage AS
        WITH raw AS (
            SELECT {raw_columns}
            FROM {csv_source(source / 'sales_transactions.csv', 'sales_transactions')}
        )
        SELECT {raw_columns}, {REJECT_CASE} AS reject_reason FROM raw
        """
    )


def copy_parquet(con, query, target, extra=""):
    con.execute(
        f"COPY ({query}) TO {quote(target)} (FORMAT parquet, COMPRESSION zstd{extra})"
    )


def write_outputs(con, staging):
    raw_columns = ", ".join(SCHEMA["sales_transactions"])
    clean_columns = ", ".join(CLEAN_COLUMNS)
    partitions = con.execute(
        "SELECT DISTINCT year(date), month(date) FROM stage WHERE reject_reason IS NULL ORDER BY 1, 2"
    ).fetchall()
    for year, month in partitions:
        target = staging / "clean" / f"year={year}" / f"month={month}"
        target.mkdir(parents=True)
        copy_parquet(
            con,
            f"""
            SELECT {clean_columns} FROM stage
            WHERE reject_reason IS NULL AND year(date) = {year} AND month(date) = {month}
            ORDER BY {CLEAN_ORDER}
            """,
            target / "data_0.parquet",
        )
    (staging / "rejected").mkdir()
    copy_parquet(
        con,
        f"""
        SELECT {raw_columns}, reject_reason FROM stage
        WHERE reject_reason IS NOT NULL
        ORDER BY reject_reason, {CLEAN_ORDER}
        """,
        staging / "rejected" / "rejected.parquet",
    )
    (staging / "agg").mkdir()
    for name, query in AGG_QUERIES.items():
        copy_parquet(con, query, staging / "agg" / f"{name}.parquet")
    flag_columns = ", ".join(SCHEMA["sku_inventory_flags"])
    copy_parquet(
        con,
        f"SELECT {flag_columns} FROM sku_inventory_flags ORDER BY flag, sku_id",
        staging / "agg" / "inventory_flags.parquet",
    )


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def write_manifest(con, staging, totals):
    files = {}
    for path in sorted(staging.rglob("*.parquet")):
        rows = con.execute(f"SELECT count(*) FROM read_parquet({quote(path)})").fetchone()[0]
        files[path.relative_to(staging).as_posix()] = {"rows": rows, "sha256": sha256_of(path)}
    manifest = {"totals": totals, "files": files}
    (staging / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def publish(staging, out):
    old = out.with_name(out.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if out.exists():
        os.rename(out, old)
    os.rename(staging, out)
    if old.exists():
        shutil.rmtree(old)


def run(args):
    source = Path(args.raw) / f"retail_{args.version}_dataset"
    out = Path(args.out)
    staging = out.with_name(out.name + ".staging")
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "_tmp").mkdir(parents=True)
    con = duckdb.connect()
    try:
        con.execute(f"SET memory_limit = {quote(args.memory_limit)}")
        con.execute(f"SET threads = {int(args.threads)}")
        con.execute(f"SET temp_directory = {quote(staging / '_tmp')}")
        load_inputs(con, source, args.version != "clean")
        build_stage(con, source)
        total, rejected = con.execute("SELECT count(*), count(reject_reason) FROM stage").fetchone()
        if total == 0:
            raise GateError("tabel transaksi kosong")
        pct = 100.0 * rejected / total
        log(f"masukan={total} bersih={total - rejected} ditolak={rejected} ({pct:.4f}%)")
        for reason, count in con.execute(
            "SELECT reject_reason, count(*) FROM stage WHERE reject_reason IS NOT NULL GROUP BY 1 ORDER BY 1"
        ).fetchall():
            log(f"  {reason}: {count}")
        if pct > args.max_reject_pct:
            raise GateError(f"persentase tolak {pct:.4f}% melewati batas {args.max_reject_pct}%")
        write_outputs(con, staging)
        totals = {"input_rows": total, "clean_rows": total - rejected, "rejected_rows": rejected}
        write_manifest(con, staging, totals)
    except BaseException:
        con.close()
        shutil.rmtree(staging, ignore_errors=True)
        raise
    con.close()
    shutil.rmtree(staging / "_tmp", ignore_errors=True)
    publish(staging, out)
    log(f"selesai: {out}")


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Pipeline ELT Synthetic Retail")
    parser.add_argument("--version", default=os.environ.get("RETAIL_VERSION", "contaminated"))
    parser.add_argument("--raw", default=os.environ.get("RAW_DIR", "data"))
    parser.add_argument("--out", default=os.environ.get("OUT_DIR", "data/processed"))
    parser.add_argument("--max-reject-pct", type=float, default=1.0)
    parser.add_argument("--memory-limit", default=os.environ.get("MEMORY_LIMIT", "4GB"))
    parser.add_argument("--threads", type=int, default=os.cpu_count() or 1)
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        run(args)
    except SchemaError as exc:
        log(f"SKEMA TIDAK COCOK: {exc}")
        return EXIT_SCHEMA
    except (duckdb.ConversionException, duckdb.InvalidInputException) as exc:
        log(f"SKEMA TIDAK COCOK: {exc}")
        return EXIT_SCHEMA
    except GateError as exc:
        log(f"QUALITY GATE GAGAL: {exc}")
        return EXIT_GATE
    return 0


if __name__ == "__main__":
    sys.exit(main())
