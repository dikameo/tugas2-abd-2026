import json
import sys
from datetime import date
from pathlib import Path

import polars as pl
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src import analisis, queries  # noqa: E402

APP = str(RAIZ / "app.py")


@pytest.fixture
def app(monkeypatch, tmp_path):
    # Tes antarmuka memakai data contoh agar pilihan filternya pasti.
    monkeypatch.delenv("DATA_DIR", raising=False)
    monkeypatch.setattr(queries, "DEFAULT_DATA_DIR", tmp_path, raising=False)
    st.cache_data.clear()
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    return at


def test_render_awal_tanpa_error(app):
    assert not app.exception
    assert len(app.metric) >= 4
    assert len([b for b in app.button if b.key.startswith("nav_")]) == 6


def test_kpi_utama_terisi(app):
    labels = [m.label for m in app.metric]
    for wajib in ("Total Pendapatan", "Unit Terjual", "Baris Transaksi", "Rata-rata per Baris"):
        assert wajib in labels


@pytest.mark.parametrize("grain", ["day", "week", "month"])
def test_ganti_granularitas(app, grain):
    app.radio(key="grain").set_value(grain).run()
    assert not app.exception


def test_ganti_metrik_tren(app):
    app.radio(key="metrik").set_value("units").run()
    assert not app.exception


@pytest.mark.parametrize("halaman", ["produk", "kanal", "toko", "anomali", "data", "tren"])
def test_navigasi_halaman(app, halaman):
    app.button(key=f"nav_{halaman}").click().run()
    assert not app.exception
    assert app.session_state["halaman"] == halaman


def test_slider_produk_teratas(app):
    app.button(key="nav_produk").click().run()
    app.slider(key="top_n").set_value(5).run()
    assert not app.exception


def test_filter_toko_dan_kategori(app):
    app.multiselect(key="toko").set_value(["ST01"]).run()
    app.multiselect(key="kategori").set_value(["Snacks"]).run()
    assert not app.exception


def test_filter_anomali(app):
    app.button(key="nav_anomali").click().run()
    app.multiselect(key="jenis_flag").set_value(["SLOW_MOVER"]).run()
    assert not app.exception


def test_tanggal_akhir_sebelum_awal_tidak_crash(app):
    app.date_input(key="mulai").set_value(date(2024, 2, 1)).run()
    app.date_input(key="akhir").set_value(date(2024, 1, 1)).run()
    assert not app.exception
    assert len(app.info) >= 1


@pytest.mark.parametrize(
    "rentang, ada_persentase",
    [
        ((date(2022, 1, 4), date(2022, 1, 20)), False),  # pembanding mulai sebelum data ada
        ((date(2022, 1, 18), date(2022, 1, 31)), True),  # pembanding utuh: 4-17 Januari
    ],
)
def test_persentase_hanya_jika_periode_sebelumnya_utuh(app, rentang, ada_persentase):
    app.date_input(key="mulai").set_value(rentang[0]).run()
    app.date_input(key="akhir").set_value(rentang[1]).run()
    assert all(bool(m.delta) is ada_persentase for m in app.metric[:4])


HALAMAN = ["tren", "produk", "kanal", "toko", "anomali"]


def insight_di_halaman(at):
    return [m.value for m in at.markdown if 'class="insight"' in m.value]


def grafik_di_halaman(at):
    hasil = []
    for el in at.get("plotly_chart"):
        fig = json.loads(el.proto.spec)
        hasil.append({"judul": (fig["layout"].get("title") or {}).get("text", ""), "tipe": {d["type"] for d in fig["data"]}})
    return hasil


def test_filter_ada_di_kartu_atas(app):
    assert {d.key for d in app.date_input} == {"mulai", "akhir"}
    assert {m.key for m in app.multiselect} >= {"toko", "kategori"}
    assert {r.key for r in app.radio} >= {"grain"}
    assert len(app.sidebar.children) == 0  # sidebar kosong, filter ada di kartu atas


def test_minimal_lima_insight_di_dashboard(app):
    total = 0
    for halaman in HALAMAN:
        app.button(key=f"nav_{halaman}").click().run()
        assert not app.exception
        total += len(insight_di_halaman(app))
    assert total >= 5


def test_minimal_enam_grafik_dan_tiga_jenis_berjudul(app):
    grafik = []
    for halaman in HALAMAN:
        app.button(key=f"nav_{halaman}").click().run()
        grafik += grafik_di_halaman(app)
    assert len(grafik) >= 6
    assert len({t for g in grafik for t in g["tipe"]}) >= 3
    assert all(g["judul"] for g in grafik)


def tren_bulanan_panjang(*args, **kwargs):
    n, grain = 48, args[3] if len(args) > 3 else kwargs.get("grain", "month")
    periode = [analisis.tambah_bulan(date(2022, 1, 1), i) for i in range(n)]
    nilai = [1e8 + 2e6 * i + (5e7 if p.month == 12 else 0.0) for i, p in enumerate(periode)]
    return pl.DataFrame({"period": periode, "revenue": nilai, "units": [1000] * n})


def test_peramalan_dan_pola_musiman_muncul_jika_data_cukup(app, monkeypatch):
    monkeypatch.setattr(queries, "get_trend", tren_bulanan_panjang)
    st.cache_data.clear()  # hasil run pertama fixture masih tersimpan
    app.run()
    assert not app.exception
    judul = [g["judul"] for g in grafik_di_halaman(app)]
    assert any("prediksi" in j for j in judul)
    assert any("per bulan dan tahun" in j for j in judul)
    semua = " ".join(insight_di_halaman(app))
    assert "MAPE" in semua and "Des" in semua


def test_peramalan_diganti_pesan_jika_data_pendek(app):
    # Data contoh hanya tiga bulan: tidak ada grafik prediksi, tetapi ada penjelasannya.
    assert not any("prediksi" in g["judul"] for g in grafik_di_halaman(app))
    assert any("minimal 12 bulan" in i.value for i in app.info)


@pytest.mark.parametrize(
    "halaman, fungsi",
    [
        ("produk", "get_category_revenue"),
        ("kanal", "get_channel_trend"),
        ("toko", "get_store_revenue"),
    ],
)
def test_hasil_kosong_tampil_pesan_bukan_error(app, monkeypatch, halaman, fungsi):
    asli = getattr(queries, fungsi)
    monkeypatch.setattr(queries, fungsi, lambda *a, **k: asli(None, *a[1:], **k).head(0))
    app.button(key=f"nav_{halaman}").click().run()
    assert not app.exception
    assert len(app.warning) >= 1
