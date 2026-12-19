import os
from pathlib import Path

import duckdb
import polars as pl

GRAINS = ("day", "week", "month")
MAX_TOP_N = 50
TABLES = ("daily", "sku_monthly", "dim_store", "dim_sku", "inventory_flags")
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "processed" / "agg"


def get_connection(data_dir=None):
    """Koneksi DuckDB berisi salinan Parquet agregat di memori.

    Sumber: argumen, env DATA_DIR (boleh hf://datasets/<nama>/agg), atau data/processed/agg.
    Mengembalikan None (mode data contoh) hanya jika tidak ada sumber yang diminta
    dan folder default belum berisi hasil pipeline.
    """
    source = data_dir or os.environ.get("DATA_DIR")
    if not source:
        if not all((DEFAULT_DATA_DIR / f"{t}.parquet").is_file() for t in TABLES):
            return None
        source = DEFAULT_DATA_DIR
    base = str(source).replace("\\", "/").rstrip("/")
    con = duckdb.connect()
    for table in TABLES:
        path = f"{base}/{table}.parquet".replace("'", "''")
        # Disalin sekali ke memori agar filter berikutnya tidak membaca ulang dari hf://.
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_parquet('{path}')")
    return con


def _query(con, sql, params=()):
    # cursor() per kueri: koneksi dipakai bersama oleh banyak sesi Streamlit.
    with con.cursor() as cur:
        return pl.from_arrow(cur.execute(sql, list(params)).to_arrow_table())


def _where(start, end, stores=None, categories=None):
    clause = "date BETWEEN CAST(? AS DATE) AND CAST(? AS DATE)"
    params = [str(start), str(end)]
    for column, values in (("store_id", stores), ("category", categories)):
        if values:
            clause += f" AND {column} IN ({', '.join('?' * len(values))})"
            params.extend(values)
    return clause, params


def list_filters(con):
    if con is not None:
        span = _query(con, "SELECT min(date) AS lo, max(date) AS hi FROM daily").row(0)
        return {
            "stores": _query(con, "SELECT store_id, store_name, city FROM dim_store ORDER BY 1").to_dicts(),
            "categories": _query(con, "SELECT DISTINCT category FROM daily ORDER BY 1")["category"].to_list(),
            "date_min": str(span[0]),
            "date_max": str(span[1]),
        }
    return {
        "stores": [
            {"store_id": "ST01", "store_name": "Store 01", "city": "Jakarta"},
            {"store_id": "ST02", "store_name": "Store 02", "city": "Surabaya"},
        ],
        "categories": ["Beverages", "Snacks", "Dairy"],
        "date_min": "2022-01-01",
        "date_max": "2025-12-31",
    }


def get_kpi(con, start, end, stores=None, categories=None):
    if con is not None:
        where, params = _where(start, end, stores, categories)
        return _query(
            con,
            "SELECT CAST(coalesce(sum(revenue), 0) AS DOUBLE) AS revenue, "
            "CAST(coalesce(sum(units), 0) AS BIGINT) AS units, "
            f"CAST(coalesce(sum(lines), 0) AS BIGINT) AS lines FROM daily WHERE {where}",
            params,
        )
    return pl.DataFrame({"revenue": [1_500_000.0], "units": [12_000], "lines": [9_500]})


def get_trend(con, start, end, grain="month", stores=None, categories=None):
    if grain not in GRAINS:
        raise ValueError(f"grain harus salah satu dari {GRAINS}")
    if con is not None:
        where, params = _where(start, end, stores, categories)
        return _query(
            con,
            f"SELECT CAST(date_trunc('{grain}', date) AS DATE) AS period, "
            "sum(revenue) AS revenue, CAST(sum(units) AS BIGINT) AS units "
            f"FROM daily WHERE {where} GROUP BY 1 ORDER BY 1",
            params,
        )
    return pl.DataFrame(
        {
            "period": ["2025-01-01", "2025-02-01", "2025-03-01"],
            "revenue": [500_000.0, 450_000.0, 550_000.0],
            "units": [4_000, 3_600, 4_400],
        }
    )


def get_top_skus(con, start, end, n=10, categories=None):
    n = max(1, min(int(n), MAX_TOP_N))
    if con is not None:
        # sku_monthly beresolusi bulanan: rentang tanggal dibulatkan ke bulan penuh.
        where = "m.month BETWEEN date_trunc('month', CAST(? AS DATE)) AND CAST(? AS DATE)"
        params = [str(start), str(end)]
        if categories:
            where += f" AND k.category IN ({', '.join('?' * len(categories))})"
            params.extend(categories)
        return _query(
            con,
            "SELECT m.sku_id, k.sku_name, k.category, sum(m.revenue) AS revenue, "
            "CAST(sum(m.units) AS BIGINT) AS units "
            "FROM sku_monthly m JOIN dim_sku k USING (sku_id) "
            f"WHERE {where} GROUP BY 1, 2, 3 ORDER BY revenue DESC, m.sku_id LIMIT {n}",
            params,
        )
    rows = pl.DataFrame(
        {
            "sku_id": ["SKU00001", "SKU00002", "SKU00003"],
            "sku_name": ["Produk A", "Produk B", "Produk C"],
            "category": ["Beverages", "Snacks", "Dairy"],
            "revenue": [300_000.0, 200_000.0, 100_000.0],
            "units": [2_500, 1_800, 900],
        }
    )
    return rows.head(n)


def get_channel_mix(con, start, end, stores=None, categories=None):
    if con is not None:
        where, params = _where(start, end, stores, categories)
        return _query(
            con,
            "SELECT channel, sum(revenue) AS revenue, sum(revenue) / sum(sum(revenue)) OVER () AS share "
            f"FROM daily WHERE {where} GROUP BY 1 ORDER BY revenue DESC",
            params,
        )
    return pl.DataFrame(
        {
            "channel": ["In-Store", "Online", "Mobile App"],
            "revenue": [900_000.0, 400_000.0, 200_000.0],
            "share": [0.6, 0.2667, 0.1333],
        }
    )


def get_inventory_flags(con):
    if con is not None:
        return _query(con, "SELECT sku_id, flag, affected_stores, notes FROM inventory_flags ORDER BY flag, sku_id")
    return pl.DataFrame(
        {
            "sku_id": ["SKU00001", "SKU00099"],
            "flag": ["STOCKOUT_RISK", "SLOW_MOVER"],
            "affected_stores": ["ST01;ST02", "ST01"],
            "notes": ["Contoh stub", "Contoh stub"],
        }
    )
