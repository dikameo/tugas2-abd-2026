import polars as pl

GRAINS = ("day", "week", "month")
MAX_TOP_N = 50


def get_connection(data_dir=None):
    return None


def list_filters(con):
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
    return pl.DataFrame({"revenue": [1_500_000.0], "units": [12_000], "lines": [9_500]})


def get_trend(con, start, end, grain="month", stores=None, categories=None):
    if grain not in GRAINS:
        raise ValueError(f"grain harus salah satu dari {GRAINS}")
    return pl.DataFrame(
        {
            "period": ["2025-01-01", "2025-02-01", "2025-03-01"],
            "revenue": [500_000.0, 450_000.0, 550_000.0],
            "units": [4_000, 3_600, 4_400],
        }
    )


def get_top_skus(con, start, end, n=10, categories=None):
    n = max(1, min(int(n), MAX_TOP_N))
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
    return pl.DataFrame(
        {
            "channel": ["In-Store", "Online", "Mobile App"],
            "revenue": [900_000.0, 400_000.0, 200_000.0],
            "share": [0.6, 0.2667, 0.1333],
        }
    )


def get_inventory_flags(con):
    return pl.DataFrame(
        {
            "sku_id": ["SKU00001", "SKU00099"],
            "flag": ["STOCKOUT_RISK", "SLOW_MOVER"],
            "affected_stores": ["ST01;ST02", "ST01"],
            "notes": ["Contoh stub", "Contoh stub"],
        }
    )
