"""Tes kontrak src/queries.py: bentuk hasil dan validasi argumen.

Tes kontrak dijalankan atas data contoh dan atas Parquet hasil pipeline fixture.
"""

import shutil
import sys
from pathlib import Path

import polars as pl
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import pipeline, queries  # noqa: E402

START, END = "2022-01-01", "2025-12-31"


@pytest.fixture(scope="module")
def agg_dir(tmp_path_factory):
    """Hasil pipeline atas fixture CSV mini."""
    tmp = tmp_path_factory.mktemp("agg")
    shutil.copytree(ROOT / "tests" / "fixtures", tmp / "raw")
    kode = pipeline.main(
        ["--raw", str(tmp / "raw"), "--out", str(tmp / "out"), "--max-reject-pct", "10", "--threads", "2"]
    )
    assert kode == 0
    return tmp / "out" / "agg"


@pytest.fixture(scope="module", params=["contoh", "parquet"])
def con(request):
    if request.param == "contoh":
        return None
    return queries.get_connection(request.getfixturevalue("agg_dir"))


def test_list_filters(con):
    opsi = queries.list_filters(con)
    assert set(opsi) >= {"stores", "categories", "date_min", "date_max"}
    assert opsi["stores"] and set(opsi["stores"][0]) >= {"store_id", "store_name", "city"}
    assert str(opsi["date_min"]) <= str(opsi["date_max"])


@pytest.mark.parametrize(
    "nama, kolom",
    [
        ("get_kpi", ["revenue", "units", "lines"]),
        ("get_trend", ["period", "revenue", "units"]),
        ("get_top_skus", ["sku_id", "sku_name", "category", "revenue", "units"]),
        ("get_channel_mix", ["channel", "revenue", "share"]),
        ("get_category_revenue", ["category", "revenue", "units"]),
        ("get_store_revenue", ["store_id", "store_name", "city", "revenue", "units"]),
        ("get_channel_trend", ["period", "channel", "revenue"]),
    ],
)
def test_kolom_hasil(con, nama, kolom):
    hasil = getattr(queries, nama)(con, START, END)
    assert isinstance(hasil, pl.DataFrame)
    assert hasil.columns == kolom


def test_inventory_flags(con):
    hasil = queries.get_inventory_flags(con)
    assert set(hasil.columns) >= {"sku_id", "flag", "affected_stores", "notes"}
    assert set(hasil["flag"].to_list()) <= {"STOCKOUT_RISK", "SLOW_MOVER"}


@pytest.mark.parametrize("grain", queries.GRAINS)
def test_grain_valid(con, grain):
    assert queries.get_trend(con, START, END, grain).height >= 1


def test_grain_tidak_valid_ditolak(con):
    with pytest.raises(ValueError):
        queries.get_trend(con, START, END, "year")


@pytest.mark.parametrize("n", [-5, 0, 1, 1000])
def test_top_n_dibatasi(con, n):
    hasil = queries.get_top_skus(con, START, END, n=n)
    assert 1 <= hasil.height <= queries.MAX_TOP_N


def test_pangsa_kanal_berjumlah_satu(con):
    assert queries.get_channel_mix(con, START, END)["share"].sum() == pytest.approx(1.0, abs=1e-3)


def test_nilai_cocok_dengan_agregat(agg_dir):
    con = queries.get_connection(agg_dir)
    sumber = pl.read_parquet(agg_dir / "daily.parquet")
    opsi = queries.list_filters(con)
    awal, akhir = opsi["date_min"], opsi["date_max"]
    kpi = queries.get_kpi(con, awal, akhir).row(0, named=True)
    assert kpi["revenue"] == pytest.approx(sumber["revenue"].sum())
    assert (kpi["units"], kpi["lines"]) == (sumber["units"].sum(), sumber["lines"].sum())
    assert queries.get_trend(con, awal, akhir, "day")["revenue"].sum() == pytest.approx(kpi["revenue"])

    toko = opsi["stores"][0]["store_id"]
    satu = queries.get_kpi(con, awal, akhir, stores=[toko]).row(0, named=True)
    assert satu["units"] == sumber.filter(pl.col("store_id") == toko)["units"].sum()


def test_rentang_kosong_menghasilkan_nol(agg_dir):
    con = queries.get_connection(agg_dir)
    assert queries.get_kpi(con, "1990-01-01", "1990-01-31").row(0) == (0.0, 0, 0)
    assert queries.get_trend(con, "1990-01-01", "1990-01-31").height == 0


def test_agregat_baru_cocok_dengan_sumber(agg_dir):
    """Kategori, toko, dan kanal per bulan dihitung ulang dari daily.parquet dengan polars."""
    con = queries.get_connection(agg_dir)
    sumber = pl.read_parquet(agg_dir / "daily.parquet")
    opsi = queries.list_filters(con)
    awal, akhir = opsi["date_min"], opsi["date_max"]
    total = sumber["revenue"].sum()

    kategori = queries.get_category_revenue(con, awal, akhir)
    assert kategori["revenue"].sum() == pytest.approx(total)
    assert kategori["units"].sum() == sumber["units"].sum()
    assert kategori["revenue"].to_list() == sorted(kategori["revenue"].to_list(), reverse=True)
    for k in kategori.iter_rows(named=True):
        assert k["revenue"] == pytest.approx(sumber.filter(pl.col("category") == k["category"])["revenue"].sum())

    toko = queries.get_store_revenue(con, awal, akhir)
    assert toko["revenue"].sum() == pytest.approx(total)
    assert set(toko["store_id"]) == set(sumber["store_id"])
    assert toko["store_name"].null_count() == 0 and toko["city"].null_count() == 0

    kanal = queries.get_channel_trend(con, awal, akhir)
    assert kanal["revenue"].sum() == pytest.approx(total)
    assert kanal["period"].dt.day().unique().to_list() == [1]
    assert set(kanal["channel"]) == set(sumber["channel"])


def test_filter_toko_dan_kategori_berlaku_pada_agregat_baru(agg_dir):
    con = queries.get_connection(agg_dir)
    sumber = pl.read_parquet(agg_dir / "daily.parquet")
    opsi = queries.list_filters(con)
    awal, akhir = opsi["date_min"], opsi["date_max"]
    toko, kategori = opsi["stores"][0]["store_id"], opsi["categories"][0]
    cocok = sumber.filter((pl.col("store_id") == toko) & (pl.col("category") == kategori))["revenue"].sum()

    assert queries.get_category_revenue(con, awal, akhir, [toko], [kategori])["revenue"].sum() == pytest.approx(cocok)
    hasil_toko = queries.get_store_revenue(con, awal, akhir, [toko], [kategori])
    assert hasil_toko["store_id"].to_list() in ([toko], [])
    assert hasil_toko["revenue"].sum() == pytest.approx(cocok)
    assert queries.get_channel_trend(con, awal, akhir, [toko], [kategori])["revenue"].sum() == pytest.approx(cocok)


def test_agregat_baru_rentang_kosong(agg_dir):
    con = queries.get_connection(agg_dir)
    for fungsi in (queries.get_category_revenue, queries.get_store_revenue, queries.get_channel_trend):
        assert fungsi(con, "1990-01-01", "1990-01-31").height == 0
