from datetime import date, datetime, timedelta
from html import escape

import plotly.graph_objects as go
import polars as pl
import streamlit as st

from src import analisis, queries
from src.format_id import angka_id, delta_persen, ringkas, rupiah_ringkas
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
    "toko": ("Toko", ":material/store:"),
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
def muat_kategori(mulai, akhir, toko, kategori):
    return queries.get_category_revenue(
        koneksi(), mulai, akhir, list(toko) or None, list(kategori) or None
    )


@st.cache_data(show_spinner=False)
def muat_toko(mulai, akhir, toko, kategori):
    return queries.get_store_revenue(
        koneksi(), mulai, akhir, list(toko) or None, list(kategori) or None
    )


@st.cache_data(show_spinner=False)
def muat_kanal_tren(mulai, akhir, toko, kategori):
    return queries.get_channel_trend(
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


def csv_bytes(df):
    return df.write_csv().encode("utf-8")


def judul_kartu(judul, sub):
    st.markdown(f'<p class="judul-kartu">{judul}</p><p class="sub-kartu">{sub}</p>', unsafe_allow_html=True)


def insight(teks):
    if teks:
        st.markdown(f'<div class="insight"><b>Insight</b> {escape(teks)}</div>', unsafe_allow_html=True)


def gaya_grafik(fig, judul=None, **kwargs):
    fig.update_layout(
        template="plotly_white",
        font=dict(family=FONT, color=ABU, size=12),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        separators=",.",
        title=dict(text=judul, x=0, xanchor="left", font=dict(size=14, color=HITAM)) if judul else None,
        margin=dict(t=60 if judul else 30, b=10, l=10, r=10),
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

with utama, st.container(key="kartu_filter"):
    f0, f1a, f1b, f2, f3, f4 = st.columns([1, 1.5, 1.5, 1.8, 1.8, 2.8])
    f0.markdown('<div class="judul-filter">Filter<br>Analisis</div>', unsafe_allow_html=True)
    mulai = f1a.date_input("Tanggal awal", value=tgl_min, min_value=tgl_min, max_value=tgl_max, key="mulai")
    akhir = f1b.date_input("Tanggal akhir", value=tgl_max, min_value=tgl_min, max_value=tgl_max, key="akhir")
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

if akhir < mulai:
    utama.info("Tanggal akhir tidak boleh sebelum tanggal awal.")
    st.stop()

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
            sumbu_x = dict(rangeslider=dict(visible=not sedikit), title="Periode")
            if sedikit and grain == "month":
                sumbu_x.update(tickvals=tren["period"].to_list(), tickformat="%b %Y")
            fig.update_yaxes(tickformat=",.0f")
            gaya_grafik(
                fig,
                judul=f"{LABEL_METRIK[metrik]} {LABEL_GRAIN[grain].lower()}",
                hovermode="x unified",
                xaxis=sumbu_x,
                yaxis_title=LABEL_METRIK[metrik] + (" (Rp)" if metrik == "revenue" else " (unit)"),
                legend=dict(orientation="h", x=1, xanchor="right", y=1.0, yanchor="bottom"),
                height=420,
            )
            insight(
                analisis.insight_tren(
                    tren,
                    metrik,
                    LABEL_METRIK[metrik].lower(),
                    rupiah_ringkas if metrik == "revenue" else ringkas,
                    grain,
                )
            )

        # Pola musiman dan peramalan memakai bulan penuh dalam rentang, berapa pun granularitasnya.
        bulanan = analisis.bulan_penuh(muat_tren(mulai, akhir, "month", toko_arg, kategori_arg), mulai, akhir)
        judul_kartu("Pola Musiman", "Pendapatan tiap bulan pada tiap tahun; warna lebih pekat berarti lebih tinggi")
        if bulanan.height == 0:
            st.info("Belum ada bulan penuh dalam rentang ini, sehingga pola musiman tidak dapat dihitung.")
        else:
            matriks = analisis.matriks_musiman(bulanan)
            fig = go.Figure(
                go.Heatmap(
                    z=matriks["z"],
                    x=analisis.NAMA_BULAN,
                    y=[str(th) for th in matriks["tahun"]],
                    colorscale=[[0, "#fdebe3"], [1, ORANYE]],
                    xgap=3,
                    ygap=3,
                    colorbar=dict(title="Rp"),
                    hovertemplate="%{y} %{x}<br>Pendapatan: %{z:,.0f}<extra></extra>",
                )
            )
            fig.update_yaxes(type="category", autorange="reversed")
            gaya_grafik(
                fig,
                judul="Pendapatan per bulan dan tahun",
                xaxis_title="Bulan",
                yaxis_title="Tahun",
                height=130 + 55 * len(matriks["tahun"]),
            )
            insight(analisis.insight_musiman(matriks))

        judul_kartu(
            "Peramalan Pendapatan",
            "Regresi linear atas bulan penuh, dengan komponen musiman jika riwayat cukup panjang",
        )
        ramalan = analisis.ramal(bulanan) if bulanan.height else None
        if ramalan is None:
            st.info(
                f"Peramalan membutuhkan minimal {analisis.MIN_BULAN_RAMAL} bulan penuh; "
                f"filter saat ini memiliki {bulanan.height} bulan. Perluas rentang tanggal untuk melihatnya."
            )
        else:
            riwayat, prediksi = ramalan["riwayat"], ramalan["prediksi"]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=riwayat["period"].to_list(),
                    y=riwayat["nilai"].to_list(),
                    mode="lines",
                    name="Aktual",
                    line=dict(color=ORANYE, width=3),
                )
            )
            if ramalan["uji"] is not None:
                fig.add_trace(
                    go.Scatter(
                        x=ramalan["uji"]["period"].to_list(),
                        y=ramalan["uji"]["nilai"].to_list(),
                        mode="lines",
                        name="Prediksi uji model",
                        line=dict(color=ABU, width=2, dash="dot"),
                    )
                )
            fig.add_trace(
                go.Scatter(
                    x=[riwayat["period"][-1]] + prediksi["period"].to_list(),
                    y=[riwayat["nilai"][-1]] + prediksi["nilai"].to_list(),
                    mode="lines+markers",
                    name="Prediksi",
                    line=dict(color=HITAM, width=2, dash="dash"),
                )
            )
            fig.update_yaxes(tickformat=",.0f")
            gaya_grafik(
                fig,
                judul=f"Pendapatan aktual dan prediksi {prediksi.height} bulan ke depan",
                xaxis_title="Bulan",
                yaxis_title="Pendapatan (Rp)",
                hovermode="x unified",
                legend=dict(orientation="h", x=1, xanchor="right", y=1.0, yanchor="bottom"),
                height=380,
            )
            insight(analisis.insight_ramalan(ramalan))

    elif halaman == "produk":
        judul_kartu("Produk Teratas", "Peringkat produk berdasarkan pendapatan")
        n_top = st.columns(2)[0].slider(
            "Jumlah produk teratas", min_value=5, max_value=queries.MAX_TOP_N, value=10, step=5, key="top_n"
        )
        top = muat_top_sku(mulai, akhir, n_top, kategori_arg)
        if top.height == 0:
            st.warning("Tidak ada data produk untuk filter ini.")
        else:
            teks_produk = analisis.insight_produk(top)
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
                gaya_grafik(
                    fig,
                    judul=f"{top.height} produk dengan pendapatan tertinggi",
                    xaxis_title="Pendapatan (Rp)",
                    yaxis_title="Produk",
                    height=max(300, 40 * top.height + 120),
                )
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
                gaya_grafik(
                    ringkasan,
                    judul=f"{top.height} produk teratas",
                    yaxis_title="Kode produk",
                    height=34 * top.height + 80,
                )
                st.caption("Ketuk batang untuk melihat nama produk.")
            insight(teks_produk)
            st.caption("Filter toko tidak berlaku pada peringkat produk. Rentang tanggal dibulatkan ke bulan penuh.")

        judul_kartu("Kategori Produk", "Pendapatan tiap kategori pada filter yang dipilih")
        kategori = muat_kategori(mulai, akhir, toko_arg, kategori_arg)
        if kategori.height == 0:
            st.warning("Tidak ada data kategori untuk filter ini.")
        else:
            urut = kategori.sort("revenue")
            rev_kat = urut["revenue"].to_list()
            fig = go.Figure(
                go.Bar(
                    x=rev_kat,
                    y=urut["category"].to_list(),
                    orientation="h",
                    marker=dict(color=[ORANYE_MUDA] * (urut.height - 1) + [ORANYE], cornerradius=10),
                    text=[rupiah_ringkas(v) for v in rev_kat],
                    textposition="outside",
                    textfont=dict(color=HITAM),
                    cliponaxis=False,
                    hovertemplate="%{y}<br>Pendapatan: %{x:,.0f}<extra></extra>",
                )
            )
            fig.update_xaxes(range=[0, max(rev_kat) * 1.3 or 1])
            gaya_grafik(
                fig,
                judul="Pendapatan per kategori",
                xaxis_title="Pendapatan (Rp)",
                yaxis_title="Kategori",
                height=max(280, 36 * urut.height + 120),
            )
            insight(analisis.insight_kategori(kategori))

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
                gaya_grafik(fig, judul="Pangsa pendapatan per kanal", showlegend=False, height=380)
            baris = [
                [
                    (f'<span class="titik" style="background:{c}"></span><b>{escape(k["channel"])}</b>',),
                    f"Rp {angka_id(k['revenue'])}",
                    f"{angka_id(k['share'] * 100, 1)}%",
                ]
                for c, k in zip(warna, kanal.iter_rows(named=True))
            ]
            kanan.markdown(tabel_html(["Kanal", "Pendapatan", "Pangsa"], baris, (1, 2)), unsafe_allow_html=True)
            insight(analisis.insight_kanal(kanal))

            judul_kartu("Kanal dari Waktu ke Waktu", "Pendapatan bulanan yang ditumpuk menurut kanal")
            kanal_tren = muat_kanal_tren(mulai, akhir, toko_arg, kategori_arg)
            if kanal_tren.height == 0:
                st.warning("Tidak ada data tren kanal untuk filter ini.")
            else:
                fig = go.Figure()
                warna_kanal = dict(zip(kanal["channel"].to_list(), warna))
                for nama in kanal["channel"].to_list():
                    d = kanal_tren.filter(pl.col("channel") == nama).sort("period")
                    fig.add_trace(
                        go.Bar(
                            x=d["period"].to_list(),
                            y=d["revenue"].to_list(),
                            name=nama,
                            marker=dict(color=warna_kanal[nama]),
                            hovertemplate=f"{nama}<br>%{{x|%b %Y}}: %{{y:,.0f}}<extra></extra>",
                        )
                    )
                fig.update_yaxes(tickformat=",.0f")
                gaya_grafik(
                    fig,
                    judul="Pendapatan bulanan per kanal",
                    barmode="stack",
                    xaxis_title="Bulan",
                    yaxis_title="Pendapatan (Rp)",
                    legend=dict(orientation="h", x=1, xanchor="right", y=1.0, yanchor="bottom"),
                    height=380,
                )
                insight(analisis.insight_kanal_tren(kanal_tren))

    elif halaman == "toko":
        judul_kartu("Kinerja Toko", "Pendapatan tiap toko pada filter yang dipilih")
        toko = muat_toko(mulai, akhir, toko_arg, kategori_arg)
        if toko.height == 0:
            st.warning("Tidak ada data toko untuk filter ini.")
        else:
            maks = 15
            tampil_toko = toko.head(maks).sort("revenue")
            rev_toko = tampil_toko["revenue"].to_list()
            fig = go.Figure(
                go.Bar(
                    x=rev_toko,
                    y=[f"{i} · {c}" for i, c in zip(tampil_toko["store_id"].to_list(), tampil_toko["city"].to_list())],
                    orientation="h",
                    marker=dict(color=[ORANYE_MUDA] * (tampil_toko.height - 1) + [ORANYE], cornerradius=10),
                    text=[rupiah_ringkas(v) for v in rev_toko],
                    textposition="outside",
                    textfont=dict(color=HITAM),
                    cliponaxis=False,
                    customdata=tampil_toko["store_name"].to_list(),
                    hovertemplate="%{customdata}<br>%{y}<br>Pendapatan: %{x:,.0f}<extra></extra>",
                )
            )
            fig.update_xaxes(range=[0, max(rev_toko) * 1.3 or 1])
            gaya_grafik(
                fig,
                judul=f"Pendapatan per toko ({tampil_toko.height} teratas)" if toko.height > maks else "Pendapatan per toko",
                xaxis_title="Pendapatan (Rp)",
                yaxis_title="Toko",
                height=max(280, 36 * tampil_toko.height + 120),
            )
            insight(analisis.insight_toko(toko))
            if toko.height > maks:
                st.caption(f"Grafik menampilkan {maks} dari {toko.height} toko; unduhan CSV memuat semuanya.")
            st.download_button("Unduh pendapatan toko (CSV)", csv_bytes(toko), "pendapatan_toko.csv", "text/csv")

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
            insight(analisis.insight_anomali(tampil))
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
