import sys
from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from src import queries  # noqa: E402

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
    assert len([b for b in app.button if b.key.startswith("nav_")]) == 5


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


@pytest.mark.parametrize("halaman", ["produk", "kanal", "anomali", "data", "tren"])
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
