"""Analisis ringan untuk dashboard: peramalan, pola musiman, dan kalimat insight.

Semua fungsi menerima DataFrame hasil `src/queries.py` dan tidak menyentuh Streamlit
atau DuckDB, sehingga mudah diuji. Fungsi insight mengembalikan None jika data
tidak cukup untuk membuat kesimpulan yang masuk akal.
"""

from datetime import date

import numpy as np
import polars as pl
from sklearn.linear_model import LinearRegression

from src.format_id import angka_id, persen, rupiah_ringkas

NAMA_BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
MIN_BULAN_RAMAL = 12  # kurang dari ini, model tidak bermakna
MIN_BULAN_MUSIMAN = 30  # 24 bulan latih + 6 bulan uji
BULAN_UJI = 6


def tambah_bulan(tanggal, n):
    tahun, bulan = divmod(tanggal.month - 1 + n, 12)
    return date(tanggal.year + tahun, bulan + 1, 1)


def nama_periode(tanggal, grain="month"):
    if grain == "month":
        return f"{NAMA_BULAN[tanggal.month - 1]} {tanggal.year}"
    return f"{tanggal.day} {NAMA_BULAN[tanggal.month - 1]} {tanggal.year}"


def _ke_tanggal(tren):
    if tren.schema["period"] == pl.String:
        tren = tren.with_columns(pl.col("period").str.to_date(strict=False))
    return tren.with_columns(pl.col("period").cast(pl.Date))


def bulan_penuh(tren, mulai, akhir):
    """Sisakan bulan yang seluruh harinya berada dalam rentang [mulai, akhir]."""
    d = _ke_tanggal(tren)
    akhir_bulan = pl.col("period").dt.offset_by("1mo").dt.offset_by("-1d")
    return d.filter((pl.col("period") >= mulai) & (akhir_bulan <= akhir)).sort("period")


def _fitur(periode, offset, musiman):
    baris = []
    for i, p in enumerate(periode):
        fitur = [float(i + offset)]
        if musiman:
            fitur += [1.0 if p.month == m else 0.0 for m in range(2, 13)]
        baris.append(fitur)
    return np.array(baris)


def ramal(tren_bulanan, horizon=3, kolom="revenue"):
    """Regresi linear atas indeks bulan (plus dummy bulan jika data >= 30 bulan).

    Uji ke belakang: model dilatih tanpa BULAN_UJI bulan terakhir, lalu galatnya
    (MAPE) diukur pada bulan-bulan tersebut. Mengembalikan None jika data terlalu pendek.
    """
    d = _ke_tanggal(tren_bulanan).select("period", pl.col(kolom).cast(pl.Float64).alias("nilai")).sort("period")
    n = d.height
    if n < MIN_BULAN_RAMAL:
        return None
    periode = d["period"].to_list()
    y = np.array(d["nilai"].to_list(), dtype=float)
    musiman = n >= MIN_BULAN_MUSIMAN

    mape, uji = None, None
    if n >= MIN_BULAN_RAMAL + BULAN_UJI:
        k = n - BULAN_UJI
        model = LinearRegression().fit(_fitur(periode[:k], 0, musiman), y[:k])
        dugaan = np.clip(model.predict(_fitur(periode[k:], k, musiman)), 0, None)
        ada = y[k:] != 0
        if ada.any():
            mape = float(np.mean(np.abs(y[k:][ada] - dugaan[ada]) / np.abs(y[k:][ada])) * 100)
        uji = pl.DataFrame({"period": periode[k:], "nilai": dugaan.tolist()})

    model = LinearRegression().fit(_fitur(periode, 0, musiman), y)
    depan = [tambah_bulan(periode[-1], i) for i in range(1, horizon + 1)]
    dugaan = np.clip(model.predict(_fitur(depan, n, musiman)), 0, None)
    return {
        "riwayat": d,
        "prediksi": pl.DataFrame({"period": depan, "nilai": dugaan.tolist()}),
        "uji": uji,
        "mape": mape,
        "musiman": musiman,
        "kemiringan": float(model.coef_[0]),
        "n": n,
    }


def matriks_musiman(tren_bulanan, kolom="revenue"):
    """Matriks tahun x bulan (None jika bulan tidak ada) untuk heatmap."""
    d = _ke_tanggal(tren_bulanan).select("period", pl.col(kolom).cast(pl.Float64).alias("nilai"))
    tahun = sorted({p.year for p in d["period"].to_list()})
    z = [[None] * 12 for _ in tahun]
    for p, v in d.iter_rows():
        z[tahun.index(p.year)][p.month - 1] = v
    return {"tahun": tahun, "z": z}


# --- Kalimat insight ---


def insight_tren(tren, metrik, label, fmt, grain="month"):
    if tren.height < 2:
        return None
    nilai = tren[metrik].cast(pl.Float64).to_list()
    periode = tren["period"].to_list()
    i_max, i_min = int(np.argmax(nilai)), int(np.argmin(nilai))
    teks = (
        f"{label.capitalize()} tertinggi tercatat pada {nama_periode(periode[i_max], grain)} ({fmt(nilai[i_max])}) "
        f"dan terendah pada {nama_periode(periode[i_min], grain)} ({fmt(nilai[i_min])})."
    )
    if tren.height >= 4:
        tengah = tren.height // 2
        awal, akhir = np.mean(nilai[:tengah]), np.mean(nilai[-tengah:])
        if awal:
            arah = "lebih tinggi" if akhir >= awal else "lebih rendah"
            teks += (
                f" Rata-rata paruh kedua periode {persen(abs(akhir - awal) / awal * 100)} {arah} "
                "daripada paruh pertama."
            )
    return teks


def insight_musiman(matriks, fmt=rupiah_ringkas):
    per_bulan = {}
    for baris in matriks["z"]:
        for i, v in enumerate(baris):
            if v is not None:
                per_bulan.setdefault(i, []).append(v)
    if len(per_bulan) < 6:
        return None
    rata = {i: float(np.mean(v)) for i, v in per_bulan.items()}
    tinggi, rendah = max(rata, key=rata.get), min(rata, key=rata.get)
    if rata[rendah] <= 0:
        return None
    selisih = (rata[tinggi] - rata[rendah]) / rata[rendah] * 100
    return (
        f"Rata-rata per bulan paling tinggi pada {NAMA_BULAN[tinggi]} ({fmt(rata[tinggi])}) dan paling rendah "
        f"pada {NAMA_BULAN[rendah]} ({fmt(rata[rendah])}), selisih {persen(selisih)}. "
        "Pola ini menunjukkan penjualan dipengaruhi musim, bukan hanya tren naik atau turun."
    )


def insight_ramalan(hasil, fmt=rupiah_ringkas):
    if hasil is None:
        return None
    rata = float(hasil["prediksi"]["nilai"].mean())
    arah = "naik" if hasil["kemiringan"] >= 0 else "turun"
    model = "regresi linear dengan komponen musiman" if hasil["musiman"] else "regresi linear (tren saja)"
    teks = (
        f"Model {model} memperkirakan pendapatan {hasil['prediksi'].height} bulan ke depan rata-rata "
        f"{fmt(rata)} per bulan, dengan kecenderungan {arah} sekitar {fmt(abs(hasil['kemiringan']))} setiap bulan."
    )
    mape = hasil["mape"]
    if mape is None:
        return teks + " Akurasi belum dapat diuji karena riwayat data terlalu pendek."
    mutu = "cukup akurat" if mape < 10 else "cukup berguna sebagai gambaran kasar" if mape < 20 else "kurang akurat"
    return teks + f" Pada uji {BULAN_UJI} bulan terakhir, galat rata-rata (MAPE) {persen(mape)}, sehingga model {mutu}."


def insight_produk(top, fmt=rupiah_ringkas):
    """`top` terurut menurun menurut pendapatan."""
    if top.height < 2:
        return None
    rev = top["revenue"].cast(pl.Float64).to_list()
    total = sum(rev)
    if total <= 0 or rev[1] <= 0:
        return None
    pertama = top.row(0, named=True)
    tiga = sum(rev[:3]) / total * 100
    return (
        f"{pertama['sku_name']} ({pertama['sku_id']}) memimpin dengan {fmt(rev[0])}, "
        f"{persen(rev[0] / total * 100)} dari total {top.height} produk teratas dan "
        f"{angka_id(rev[0] / rev[1], 1)} kali pendapatan peringkat kedua. "
        f"Tiga produk teratas menyumbang {persen(tiga)}."
    )


def insight_kategori(kat, fmt=rupiah_ringkas):
    if kat.height < 2:
        return None
    rev = kat["revenue"].cast(pl.Float64).to_list()
    total = sum(rev)
    if total <= 0:
        return None
    atas, bawah = kat.row(0, named=True), kat.row(kat.height - 1, named=True)
    return (
        f"Kategori {atas['category']} terbesar dengan {fmt(rev[0])} ({persen(rev[0] / total * 100)} dari total), "
        f"sedangkan {bawah['category']} terkecil ({persen(rev[-1] / total * 100)}). "
        f"Tiga kategori teratas menyumbang {persen(sum(rev[:3]) / total * 100)}."
    )


def insight_kanal(kanal):
    if kanal.height < 2:
        return None
    urut = kanal.sort("share", descending=True)
    a, b = urut.row(0, named=True), urut.row(1, named=True)
    return (
        f"Kanal {a['channel']} mendominasi dengan pangsa {persen(a['share'] * 100)}, disusul {b['channel']} "
        f"({persen(b['share'] * 100)}). Selisih keduanya {persen((a['share'] - b['share']) * 100)} poin."
    )


def insight_kanal_tren(kanal_tren):
    """Bandingkan pangsa tiap kanal pada paruh pertama dan kedua periode."""
    bulan = sorted(kanal_tren["period"].unique().to_list())
    if len(bulan) < 4:
        return None
    tengah = len(bulan) // 2
    paruh = {"awal": set(bulan[:tengah]), "akhir": set(bulan[-tengah:])}
    pangsa = {}
    for nama, himpunan in paruh.items():
        d = kanal_tren.filter(pl.col("period").is_in(list(himpunan)))
        total = float(d["revenue"].cast(pl.Float64).sum())
        if total <= 0:
            return None
        for k, v in d.group_by("channel").agg(pl.col("revenue").cast(pl.Float64).sum()).iter_rows():
            pangsa.setdefault(k, {})[nama] = v / total * 100
    perubahan = {k: v.get("akhir", 0) - v.get("awal", 0) for k, v in pangsa.items()}
    kanal = max(perubahan, key=lambda k: abs(perubahan[k]))
    arah = "naik" if perubahan[kanal] >= 0 else "turun"
    return (
        f"Pangsa {kanal} {arah} dari {persen(pangsa[kanal].get('awal', 0))} pada paruh pertama periode menjadi "
        f"{persen(pangsa[kanal].get('akhir', 0))} pada paruh kedua, perubahan terbesar di antara semua kanal."
    )


def insight_toko(toko, fmt=rupiah_ringkas):
    """`toko` terurut menurun menurut pendapatan."""
    if toko.height == 0:
        return None
    rev = toko["revenue"].cast(pl.Float64).to_list()
    total = sum(rev)
    atas = toko.row(0, named=True)
    if toko.height == 1 or total <= 0:
        return f"Toko {atas['store_name']} ({atas['city']}) menyumbang seluruh pendapatan pada filter ini ({fmt(rev[0])})."
    bawah = toko.row(toko.height - 1, named=True)
    return (
        f"Toko {atas['store_name']} ({atas['city']}) tertinggi dengan {fmt(rev[0])}, {persen(rev[0] / total * 100)} "
        f"dari total {toko.height} toko. Toko terendah, {bawah['store_name']} ({bawah['city']}), meraih {fmt(rev[-1])}."
    )


def insight_anomali(flag):
    if flag.height == 0:
        return None
    jumlah = dict(flag.group_by("flag").len().iter_rows())
    return (
        f"Ada {flag.height} SKU bertanda anomali: {jumlah.get('STOCKOUT_RISK', 0)} berisiko kehabisan stok "
        f"(STOCKOUT_RISK) dan {jumlah.get('SLOW_MOVER', 0)} lambat terjual (SLOW_MOVER). "
        "SKU ini perlu ditinjau lebih dulu agar stok tidak habis atau menumpuk."
    )
