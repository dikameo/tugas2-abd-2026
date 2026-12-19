from datetime import date, datetime, timedelta
from html import escape

import plotly.graph_objects as go
import polars as pl
import streamlit as st

from src import queries
from src.tema import ABU, CSS, FONT, GARIS, HITAM, ORANYE, ORANYE_MUDA, tabel_html

st.set_page_config(
    page_title="Dashboard Analitik Ritel",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

WARNA_KANAL = [ORANYE, HITAM, ORANYE_MUDA, ABU]
JENDELA_MA = {"day": 7, "week": 4, "month": 3}
LABEL_GRAIN = {"day": "Harian", "week": "Mingguan", "month": "Bulanan"}
LABEL_METRIK = {"revenue": "Pendapatan", "units": "Unit Terjual"}
HALAMAN = {
    "tren": ("Tren", ":material/show_chart:"),
    "produk": ("Produk", ":material/sort:"),
    "kanal": ("Kanal", ":material/pie_chart:"),
    "anomali": ("Anomali", ":material/warning:"),
    "data": ("Data", ":material/table:"),
}


# --- Lapisan cache: hanya hasil agregat yang disimpan, bukan data mentah ---
@st.cache_resource
def koneksi():
    return queries.get_connection()


@st.cache_data(show_spinner=False)
def muat_filter():
    return queries.list_filters(koneksi())


@st.cache_data(show_spinner=False)
def muat_kpi(mulai, akhir, toko, kategori):
    return queries.get_kpi(koneksi(), mulai, akhir, list(toko) or None, list(kategori) or None)


@st.cache_data(show_spinner=False)
def muat_tren(mulai, akhir, grain, toko, kategori):
    return queries.get_trend(
        koneksi(), mulai, akhir, grain, list(toko) or None, list(kategori) or None
    )


@st.cache_data(show_spinner=False)
def muat_top_sku(mulai, akhir, n, kategori):
    return queries.get_top_skus(koneksi(), mulai, akhir, n, list(kategori) or None)


@st.cache_data(show_spinner=False)
def muat_kanal(mulai, akhir, toko, kategori):
    return queries.get_channel_mix(
        koneksi(), mulai, akhir, list(toko) or None, list(kategori) or None
    )


@st.cache_data(show_spinner=False)
def muat_flag():
    return queries.get_inventory_flags(koneksi())


def ke_tanggal(nilai):
    if isinstance(nilai, datetime):
        return nilai.date()
    if isinstance(nilai, date):
        return nilai
    return date.fromisoformat(str(nilai))


def ambil_kpi(df):
    if df.height == 0:
        return {"revenue": 0.0, "units": 0, "lines": 0}
    baris = df.row(0, named=True)
    return {k: baris.get(k) or 0 for k in ("revenue", "units", "lines")}


def angka_id(nilai, desimal=0):
    teks = f"{nilai:,.{desimal}f}"
    return teks.translate(str.maketrans(",.", ".,"))


def ringkas(nilai):
    for batas, satuan in ((1e9, "M"), (1e6, "jt"), (1e3, "rb")):
        if abs(nilai) >= batas:
            desimal = 2 if batas >= 1e6 else 1
            return f"{angka_id(nilai / batas, desimal)} {satuan}"
    return angka_id(nilai)


def rupiah_ringkas(nilai):
    return f"Rp {ringkas(nilai)}" if abs(nilai) >= 1000 else f"Rp {angka_id(nilai, 2)}"


def delta_persen(sekarang, sebelumnya):
    if not sebelumnya:
        return None
    persen = (sekarang - sebelumnya) / sebelumnya * 100
    return f"{angka_id(persen, 1)}% vs periode sebelumnya"


def csv_bytes(df):
    return df.write_csv().encode("utf-8")


def judul_kartu(judul, sub):
    st.markdown(f'<p class="judul-kartu">{judul}</p><p class="sub-kartu">{sub}</p>', unsafe_allow_html=True)


def gaya_grafik(fig, **kwargs):
    fig.update_layout(
        template="plotly_white",
        font=dict(family=FONT, color=ABU, size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        separators=",.",
        margin=dict(t=30, b=10, l=10, r=10),
        **kwargs,
    )
    fig.update_xaxes(gridcolor=GARIS, zeroline=False)
    fig.update_yaxes(gridcolor=GARIS, zeroline=False)
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False})


st.markdown(CSS, unsafe_allow_html=True)
opsi = muat_filter()
tgl_min, tgl_max = ke_tanggal(opsi["date_min"]), ke_tanggal(opsi["date_max"])
st.session_state.setdefault("halaman", "tren")


def pindah(halaman):
    st.session_state["halaman"] = halaman


rail, utama = st.columns([1, 13], gap="medium")

with rail, st.container(key="rail"):
    for kunci, (label, ikon) in HALAMAN.items():
        st.button(
            label,
            icon=ikon,
            key=f"nav_{kunci}",
            type="primary" if st.session_state["halaman"] == kunci else "secondary",
            on_click=pindah,
            args=(kunci,),
        )

halaman = st.session_state["halaman"]

with utama:
    kiri, kanan = st.columns([3, 2])
    kiri.markdown(
        '<div class="judul"><h1>Dashboard Analitik Ritel</h1><p>Pemantauan penjualan, produk terlaris, '
        "kanal, dan risiko inventori dari 10 juta transaksi ritel sintetis (2022–2025).</p></div>",
        unsafe_allow_html=True,
    )
    if koneksi() is None:
        kanan.markdown(
            '<span class="chip-contoh">Mode contoh: data statis sementara, data asli aktif setelah backend terhubung.</span>',
            unsafe_allow_html=True,
        )

    with st.container(key="kartu_filter"):
        f0, f1, f2, f3, f4 = st.columns([1, 2.4, 1.8, 1.8, 3])
        f0.markdown('<div class="judul-filter">Filter<br>Analisis</div>', unsafe_allow_html=True)
        rentang = f1.date_input(
            "Rentang tanggal",
            value=(tgl_min, tgl_max),
            min_value=tgl_min,
            max_value=tgl_max,
            key="rentang",
        )
        toko_by_id = {s["store_id"]: s for s in opsi["stores"]}
        toko_terpilih = f2.multiselect(
            "Toko",
            options=list(toko_by_id),
            format_func=lambda i: f"{i} · {toko_by_id[i]['store_name']} ({toko_by_id[i]['city']})",
            key="toko",
            help="Kosongkan untuk menampilkan semua toko.",
        )
        kategori_terpilih = f3.multiselect(
            "Kategori produk",
            options=opsi["categories"],
            key="kategori",
            help="Kosongkan untuk menampilkan semua kategori.",
        )
        grain = f4.radio(
            "Granularitas waktu",
            options=list(LABEL_GRAIN),
            index=2,
            format_func=LABEL_GRAIN.get,
            horizontal=True,
            key="grain",
        )

if not isinstance(rentang, (list, tuple)) or len(rentang) != 2:
    utama.info("Pilih tanggal akhir pada filter rentang tanggal untuk menampilkan data.")
    st.stop()
mulai, akhir = rentang

toko_arg, kategori_arg = tuple(toko_terpilih), tuple(kategori_terpilih)

# --- KPI ---
kpi = ambil_kpi(muat_kpi(mulai, akhir, toko_arg, kategori_arg))
hari = (akhir - mulai).days + 1
prev_akhir = mulai - timedelta(days=1)
prev_mulai = prev_akhir - timedelta(days=hari - 1)
# Tanpa pembanding jika periode sebelumnya tidak utuh ada di data.
kpi_prev = (
    ambil_kpi(muat_kpi(prev_mulai, prev_akhir, toko_arg, kategori_arg))
    if prev_mulai >= tgl_min
    else {"revenue": 0.0, "units": 0, "lines": 0}
)

rata_baris = kpi["revenue"] / kpi["lines"] if kpi["lines"] else 0.0
rata_baris_prev = kpi_prev["revenue"] / kpi_prev["lines"] if kpi_prev["lines"] else 0.0

with utama:
    kartu = [
        ("pendapatan", "Total Pendapatan", rupiah_ringkas(kpi["revenue"]), delta_persen(kpi["revenue"], kpi_prev["revenue"])),
        ("unit", "Unit Terjual", ringkas(kpi["units"]), delta_persen(kpi["units"], kpi_prev["units"])),
        ("baris", "Baris Transaksi", ringkas(kpi["lines"]), delta_persen(kpi["lines"], kpi_prev["lines"])),
        ("rata", "Rata-rata per Baris", rupiah_ringkas(rata_baris), delta_persen(rata_baris, rata_baris_prev)),
    ]
    for kolom, (kunci, label, nilai, delta) in zip(st.columns(4), kartu):
        with kolom, st.container(key=f"kpi_{kunci}"):
            st.metric(label, nilai, delta, delta_color="off")

    if kpi["lines"] == 0:
        st.warning("Tidak ada transaksi untuk kombinasi filter ini. Coba perluas rentang tanggal atau kosongkan filter.")

    konten = st.container(key="konten")

with konten:
    if halaman == "tren":
        kiri, kanan = st.columns([3, 1])
        metrik = kanan.radio(
            "Metrik",
            options=list(LABEL_METRIK),
            format_func=LABEL_METRIK.get,
            horizontal=True,
            key="metrik",
            label_visibility="collapsed",
        )
        with kiri:
            judul_kartu(
                f"Tren {LABEL_METRIK[metrik]}",
                f"{LABEL_METRIK[metrik]} {LABEL_GRAIN[grain].lower()} dan rata-rata bergerak {JENDELA_MA[grain]} periode",
            )
        tren = muat_tren(mulai, akhir, grain, toko_arg, kategori_arg)
        if tren.height == 0:
            st.warning("Tidak ada data tren untuk filter ini.")
        else:
            if tren.schema["period"] == pl.String:
                tren = tren.with_columns(pl.col("period").str.to_date(strict=False))
            tren = tren.sort("period").with_columns(
                pl.col(metrik).rolling_mean(window_size=JENDELA_MA[grain], min_samples=1).alias("ma")
            )
            sedikit = tren.height <= 12
            nilai = tren[metrik].to_list()
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=tren["period"].to_list(),
                    y=nilai,
                    mode="lines+markers+text" if sedikit else "lines",
                    text=[ringkas(v) for v in nilai] if sedikit else None,
                    textposition="top center",
                    textfont=dict(color=HITAM),
                    cliponaxis=False,
                    name=LABEL_METRIK[metrik],
                    line=dict(color=ORANYE, width=3),
                    marker=dict(size=10, color="#ffffff", line=dict(color=ORANYE, width=3)),
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=tren["period"].to_list(),
                    y=tren["ma"].to_list(),
                    mode="lines",
                    name=f"Rata-rata bergerak ({JENDELA_MA[grain]} periode)",
                    line=dict(color=HITAM, width=2, dash="dash"),
                )
            )
            sumbu_x = dict(rangeslider=dict(visible=not sedikit))
            if sedikit and grain == "month":
                sumbu_x.update(tickvals=tren["period"].to_list(), tickformat="%b %Y")
            fig.update_yaxes(tickformat=",.0f")
            gaya_grafik(fig, hovermode="x unified", xaxis=sumbu_x, legend=dict(orientation="h", y=1.12), height=400)

    elif halaman == "produk":
        judul_kartu("Produk Teratas", "Peringkat produk berdasarkan pendapatan")
        n_top = st.columns(2)[0].slider(
            "Jumlah produk teratas", min_value=5, max_value=queries.MAX_TOP_N, value=10, step=5, key="top_n"
        )
        top = muat_top_sku(mulai, akhir, n_top, kategori_arg)
        if top.height == 0:
            st.warning("Tidak ada data produk untuk filter ini.")
        else:
            top = top.sort("revenue")
            pendapatan = top["revenue"].to_list()
            fig = go.Figure(
                go.Bar(
                    x=pendapatan,
                    y=[f"{i} · {n}" for i, n in zip(top["sku_id"].to_list(), top["sku_name"].to_list())],
                    orientation="h",
                    marker=dict(color=[ORANYE_MUDA] * (top.height - 1) + [ORANYE], cornerradius=10),
                    text=[f"Rp {angka_id(v)}" for v in pendapatan],
                    textposition="outside",
                    textfont=dict(color=HITAM),
                    cliponaxis=False,
                    customdata=list(zip(top["category"].to_list(), top["units"].to_list())),
                    hovertemplate="%{y}<br>Pendapatan: %{x:,.0f}<br>Kategori: %{customdata[0]}<br>Unit: %{customdata[1]:,}<extra></extra>",
                )
            )
            fig.update_xaxes(range=[0, max(pendapatan) * 1.15 or 1])
            with st.container(key="produk_lebar"):
                gaya_grafik(fig, xaxis_title="Pendapatan", height=max(300, 40 * top.height + 100))
            # Versi ponsel: label pendek agar batang tetap terbaca; CSS memilih yang tampil.
            ringkasan = go.Figure(
                go.Bar(
                    x=pendapatan,
                    y=top["sku_id"].to_list(),
                    orientation="h",
                    marker=fig.data[0].marker,
                    text=[rupiah_ringkas(v) for v in pendapatan],
                    textposition="outside",
                    textfont=dict(color=HITAM),
                    cliponaxis=False,
                    customdata=top["sku_name"].to_list(),
                    hovertemplate="%{customdata}<br>%{x:,.0f}<extra></extra>",
                )
            )
            ringkasan.update_xaxes(range=[0, max(pendapatan) * 1.45 or 1], visible=False)
            with st.container(key="produk_hp"):
                gaya_grafik(ringkasan, height=34 * top.height + 40)
                st.caption("Ketuk batang untuk melihat nama produk.")
            st.caption("Filter toko tidak berlaku pada peringkat produk. Rentang tanggal dibulatkan ke bulan penuh.")

    elif halaman == "kanal":
        judul_kartu("Kanal Penjualan", "Kontribusi pendapatan per kanal penjualan")
        kanal = muat_kanal(mulai, akhir, toko_arg, kategori_arg)
        if kanal.height == 0:
            st.warning("Tidak ada data kanal untuk filter ini.")
        else:
            kiri, kanan = st.columns(2, vertical_alignment="center")
            warna = [WARNA_KANAL[i % len(WARNA_KANAL)] for i in range(kanal.height)]
            fig = go.Figure(
                go.Pie(
                    labels=kanal["channel"].to_list(),
                    values=kanal["revenue"].to_list(),
                    hole=0.64,
                    marker=dict(colors=warna, line=dict(color="#ffffff", width=3)),
                    textinfo="percent",
                    sort=False,
                )
            )
            fig.add_annotation(
                text=f"<b>{rupiah_ringkas(sum(kanal['revenue'].to_list()))}</b><br>Total pendapatan",
                showarrow=False,
                font=dict(size=16, color=HITAM),
            )
            with kiri:
                gaya_grafik(fig, showlegend=False, height=360)
            baris = [
                [
                    (f'<span class="titik" style="background:{c}"></span><b>{escape(k["channel"])}</b>',),
                    f"Rp {angka_id(k['revenue'])}",
                    f"{angka_id(k['share'] * 100, 1)}%",
                ]
                for c, k in zip(warna, kanal.iter_rows(named=True))
            ]
            kanan.markdown(tabel_html(["Kanal", "Pendapatan", "Pangsa"], baris, (1, 2)), unsafe_allow_html=True)

    elif halaman == "anomali":
        judul_kartu("Anomali Inventori", "SKU yang berisiko kehabisan stok atau lambat terjual")
        flag = muat_flag()
        if flag.height == 0:
            st.info("Tidak ada SKU yang ditandai pada data ini (versi clean tidak memiliki anomali).")
        else:
            semua = sorted(flag["flag"].unique().to_list(), reverse=True)
            jenis = st.multiselect("Jenis anomali", options=semua, default=semua, key="jenis_flag")
            tampil = flag.filter(pl.col("flag").is_in(jenis))
            for kolom, (label, kode, gaya) in zip(
                st.columns(2),
                (("Berisiko stockout", "STOCKOUT_RISK", ""), ("Slow mover", "SLOW_MOVER", " hitam")),
            ):
                jumlah = tampil.filter(pl.col("flag") == kode).height
                kolom.markdown(f'<div class="angka{gaya}"><span>{label}</span><b>{jumlah}</b></div>', unsafe_allow_html=True)
            baris = [
                [
                    (f'<span class="lencana{" stockout" if v == "STOCKOUT_RISK" else ""}">{escape(str(v))}</span>',)
                    if c == "flag"
                    else (f'<span title="{escape(v)}">{v.count(";") + 1} toko</span>',)
                    if c == "affected_stores" and v
                    else ("" if v is None else v)
                    for c, v in r.items()
                ]
                for r in tampil.iter_rows(named=True)
            ]
            st.markdown(tabel_html(tampil.columns, baris), unsafe_allow_html=True)
            st.caption("Arahkan kursor ke jumlah toko untuk melihat daftarnya; CSV memuat daftar lengkap.")
            st.download_button("Unduh daftar anomali (CSV)", csv_bytes(tampil), "anomali_inventori.csv", "text/csv")

    else:
        judul_kartu("Tren sesuai filter", f"Data tren {LABEL_GRAIN[grain].lower()} berdasarkan filter yang dipilih")
        data = muat_tren(mulai, akhir, grain, toko_arg, kategori_arg)
        baris = [
            [str(r["period"]), f"Rp {angka_id(r['revenue'])}", angka_id(r["units"])]
            for r in data.iter_rows(named=True)
        ]
        st.markdown(tabel_html(["period", "revenue", "units"], baris, (1, 2)), unsafe_allow_html=True)
        st.download_button("Unduh tren (CSV)", csv_bytes(data), "tren_penjualan.csv", "text/csv")
