"""Tes src/analisis.py dan src/format_id.py. Tidak membutuhkan DuckDB."""

import sys
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import analisis, format_id  # noqa: E402


def deret(n, dasar=100.0, naik=2.0, musim=None, mulai=date(2022, 1, 1)):
    """Deret bulanan sintetis: dasar + naik * i + efek musim per bulan."""
    musim = musim or {}
    periode = [analisis.tambah_bulan(mulai, i) for i in range(n)]
    nilai = [dasar + naik * i + musim.get(p.month, 0.0) for i, p in enumerate(periode)]
    return pl.DataFrame({"period": periode, "revenue": nilai, "units": [10] * n})


def test_format_angka_indonesia():
    assert format_id.angka_id(1234567.891, 2) == "1.234.567,89"
    assert format_id.rupiah_ringkas(10_885_479_492) == "Rp 10,89 M"
    assert format_id.ringkas(18_700_906) == "18,70 jt"
    assert format_id.delta_persen(110, 100) == "10,0% vs periode sebelumnya"
    assert format_id.delta_persen(5, 0) is None


def test_tambah_bulan_lintas_tahun():
    assert analisis.tambah_bulan(date(2025, 11, 1), 3) == date(2026, 2, 1)
    assert analisis.tambah_bulan(date(2025, 1, 1), 12) == date(2026, 1, 1)


def test_bulan_penuh_membuang_bulan_parsial():
    tren = deret(4, mulai=date(2024, 1, 1))  # Jan-Apr 2024
    hasil = analisis.bulan_penuh(tren, date(2024, 1, 15), date(2024, 4, 10))
    assert hasil["period"].to_list() == [date(2024, 2, 1), date(2024, 3, 1)]


def test_bulan_penuh_menerima_period_string():
    tren = pl.DataFrame({"period": ["2025-01-01", "2025-02-01"], "revenue": [1.0, 2.0]})
    assert analisis.bulan_penuh(tren, date(2025, 1, 1), date(2025, 12, 31)).height == 2


def test_ramal_data_terlalu_pendek():
    assert analisis.ramal(deret(11)) is None


def test_ramal_tren_linear_sempurna():
    hasil = analisis.ramal(deret(24, dasar=100, naik=2))
    assert hasil is not None and not hasil["musiman"]
    assert hasil["kemiringan"] == pytest.approx(2.0)
    assert hasil["prediksi"]["nilai"].to_list() == pytest.approx([148.0, 150.0, 152.0])
    assert hasil["prediksi"]["period"][0] == date(2024, 1, 1)
    assert hasil["mape"] == pytest.approx(0.0, abs=1e-6)


def test_ramal_menangkap_pola_musiman():
    musim = {12: 50.0, 1: -40.0}
    hasil = analisis.ramal(deret(48, dasar=500, naik=1.0, musim=musim))
    assert hasil["musiman"]
    # 3 bulan setelah Des 2025 = Jan, Feb, Mar 2026; Januari harus lebih rendah daripada Februari.
    jan, feb, _ = hasil["prediksi"]["nilai"].to_list()
    assert jan < feb - 30
    assert hasil["mape"] < 1.0


def test_ramal_prediksi_tidak_negatif():
    tren = deret(24, dasar=10, naik=-1.0)  # menurun hingga negatif
    assert min(analisis.ramal(tren, horizon=6)["prediksi"]["nilai"].to_list()) >= 0.0


def test_matriks_musiman_bentuk_dan_nilai():
    m = analisis.matriks_musiman(deret(15, mulai=date(2024, 1, 1)))
    assert m["tahun"] == [2024, 2025]
    assert len(m["z"]) == 2 and all(len(b) == 12 for b in m["z"])
    assert m["z"][0][0] == pytest.approx(100.0)
    assert m["z"][1][2] is not None  # Maret 2025 adalah bulan terakhir
    assert m["z"][1][3] is None  # April 2025 tidak ada


def test_insight_tren_menyebut_puncak_dan_arah():
    teks = analisis.insight_tren(deret(12, naik=5), "revenue", "pendapatan", format_id.ringkas)
    assert "Des 2022" in teks and "Jan 2022" in teks
    assert "lebih tinggi" in teks


def test_insight_tren_data_terlalu_pendek():
    assert analisis.insight_tren(deret(1), "revenue", "pendapatan", format_id.ringkas) is None


def test_insight_musiman_dan_ketidakcukupan_data():
    m = analisis.matriks_musiman(deret(24, musim={12: 100.0}))
    assert "Des" in analisis.insight_musiman(m)
    assert analisis.insight_musiman(analisis.matriks_musiman(deret(4))) is None


def test_insight_ramalan_berisi_mape_dan_arah():
    teks = analisis.insight_ramalan(analisis.ramal(deret(24)))
    assert "MAPE" in teks and "naik" in teks
    assert analisis.insight_ramalan(None) is None


def test_insight_produk_rasio_dan_pangsa():
    top = pl.DataFrame(
        {
            "sku_id": ["S1", "S2", "S3"],
            "sku_name": ["A", "B", "C"],
            "category": ["x", "y", "z"],
            "revenue": [600.0, 300.0, 100.0],
            "units": [6, 3, 1],
        }
    )
    teks = analisis.insight_produk(top, fmt=lambda v: f"{v:.0f}")
    assert "A (S1)" in teks and "60,0%" in teks and "2,0 kali" in teks
    assert analisis.insight_produk(top.head(1)) is None


def test_insight_kategori_kanal_toko_anomali():
    kat = pl.DataFrame({"category": ["a", "b", "c"], "revenue": [50.0, 30.0, 20.0], "units": [1, 1, 1]})
    assert "Kategori a terbesar" in analisis.insight_kategori(kat)
    assert analisis.insight_kategori(kat.head(1)) is None

    kanal = pl.DataFrame({"channel": ["Online", "Toko"], "revenue": [60.0, 40.0], "share": [0.6, 0.4]})
    assert "Online mendominasi" in analisis.insight_kanal(kanal)

    toko = pl.DataFrame(
        {"store_id": ["1", "2"], "store_name": ["T1", "T2"], "city": ["X", "Y"], "revenue": [75.0, 25.0], "units": [1, 1]}
    )
    teks = analisis.insight_toko(toko)
    assert "T1 (X) tertinggi" in teks and "75,0%" in teks and "T2" in teks
    assert "seluruh pendapatan" in analisis.insight_toko(toko.head(1))
    assert analisis.insight_toko(toko.head(0)) is None

    flag = pl.DataFrame({"flag": ["SLOW_MOVER"] * 3 + ["STOCKOUT_RISK"], "sku_id": list("abcd")})
    teks = analisis.insight_anomali(flag)
    assert "4 SKU" in teks and "1 berisiko" in teks and "3 lambat" in teks
    assert analisis.insight_anomali(flag.head(0)) is None


def test_insight_kanal_tren_pangsa_bergeser():
    bulan = [date(2025, m, 1) for m in range(1, 5)]
    online = [10.0, 10.0, 40.0, 40.0]
    toko = [90.0, 90.0, 60.0, 60.0]
    df = pl.DataFrame(
        {
            "period": bulan + bulan,
            "channel": ["Online"] * 4 + ["Toko"] * 4,
            "revenue": online + toko,
        }
    )
    teks = analisis.insight_kanal_tren(df)
    # Online 10% -> 40% (+30 poin) dan Toko 90% -> 60% (-30 poin): salah satu dilaporkan.
    assert teks.startswith("Pangsa Online naik dari 10,0%") or teks.startswith("Pangsa Toko turun dari 90,0%")
    assert analisis.insight_kanal_tren(df.filter(pl.col("period") < date(2025, 3, 1))) is None


def test_ramal_tidak_memakai_nilai_nol_pada_mape():
    tren = deret(24)
    tren = tren.with_columns(
        pl.when(pl.col("period") == date(2023, 12, 1)).then(0.0).otherwise(pl.col("revenue")).alias("revenue")
    )
    assert np.isfinite(analisis.ramal(tren)["mape"])
