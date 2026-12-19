# Laporan Pengujian — Dashboard Analitik Ritel

Pengujian frontend (Streamlit) dan backend (pipeline data dan modul kueri) pada `main` commit `5dd776a` ditambah perbaikan persentase pembanding dan tampilan ponsel, tanggal 19 Desember 2026, di Windows 11 dengan Python 3.11.9 (DuckDB 1.5.5, Streamlit 1.59.1). CI berjalan di GitHub Actions (Linux, Python 3.12, DuckDB 2.0.1).

## Ringkasan

| Bagian | Hasil | Keterangan |
|--------|:-----:|------------|
| Tes otomatis (55 tes) | ✅ Lolos | 17 aplikasi, 6 pipeline, 32 kueri |
| CI GitHub Actions pada `main` | ✅ Lolos | Kompilasi, ruff, `pytest` dengan DuckDB 2.0.1 |
| Pipeline pada data asli (±10 juta baris) | ✅ Lolos | Diuji sebelumnya, kode pipeline tidak berubah sejak itu |
| Filter dan angka halaman pada data asli | ✅ Lolos | Cocok dengan SQL terpisah |
| Persentase "vs periode sebelumnya" | ✅ Lolos | Sempat gagal, sudah diperbaiki (temuan 1) |
| Tampilan di browser | ✅ Diperiksa manual | Kelima halaman, tidak semuanya pada commit ini |
| Tampilan ponsel (lebar 390 px) | ✅ Diperiksa | Bingkai 390 px di Chrome, belum di perangkat asli |
| Pembacaan `hf://` dan deploy Streamlit Community Cloud | ⚠️ Belum teruji | Aplikasi belum di-deploy |

## 1. Tes Otomatis

| File | Jumlah | Yang diuji |
|------|:------:|------------|
| `tests/test_app.py` | 17 | Render awal, kartu KPI, lima halaman navigasi, granularitas, metrik, slider, filter, tanggal akhir sebelum tanggal awal, persentase pembanding |
| `tests/test_pipeline.py` | 6 | Karantina baris rusak, `promo_id` kosong, idempotensi, skema salah, quality gate, versi clean |
| `tests/test_queries.py` | 32 | Kontrak fungsi atas data contoh dan Parquet fixture, kecocokan nilai, rentang kosong |

Hasil lokal: **55 lolos**, 1 peringatan deprecation dari plugin pytest. Tes aplikasi sengaja memakai data contoh supaya pilihan filternya pasti.

## 2. Pipeline pada Data Asli

Perintah (`<RAW>` = folder berisi `retail_clean_dataset/` dan `retail_contaminated_dataset/`):

```bash
python src/pipeline.py --version contaminated --raw <RAW> --out <OUT> --max-reject-pct 1 --memory-limit 4GB
```

| Versi | Baris masuk | Bersih | Ditolak | Waktu |
|-------|------------:|-------:|--------:|------:|
| contaminated | 9.945.511 | 9.945.511 | 0 | 60 detik |
| clean | 9.972.038 | 9.972.038 | 0 | 53 detik |

- Menjalankan ulang versi contaminated menghasilkan `manifest.json` yang identik (idempoten).
- Ukuran keluaran per versi: `agg/` ±9,7 MB (yang diunggah ke HuggingFace), `clean/` ±77 MB.
- Kueri tren bulanan atas `agg/daily.parquet`: ±100 ms.

### Pencocokan dengan CSV mentah

Dihitung terpisah langsung dari CSV, tanpa memakai kode pipeline:

| Pemeriksaan | clean | contaminated |
|-------------|------:|-------------:|
| Jumlah baris (CSV = `daily.lines` = Parquet `clean/`) | 9.972.038 | 9.945.511 |
| Total unit (CSV = `daily` = `sku_monthly`) | 18.750.830 | 18.700.906 |
| Total pendapatan (CSV = `daily` = `sku_monthly`) | 10.917.737.293,39 | 10.885.479.492,46 |
| Baris yang menyimpang dari rumus `total_value` (toleransi 0,01) | 0 | 0 |

Rentang tanggal kedua versi: 2022-01-01 sampai 2025-12-31.

## 3. Filter dan Halaman dengan Data Asli

Skrip uji terpisah (tidak ikut di repo) menjalankan aplikasi dengan `AppTest` pada data contaminated.

- **19 pemeriksaan filter lolos:** tanggal, satu dan beberapa toko, kategori, granularitas, metrik, slider, jenis anomali, pengosongan filter, rentang satu hari, rentang belum lengkap (sebelum dipisah menjadi dua isian), dan filter yang tetap berlaku saat pindah halaman.
- **Kanal, tren bulanan, 10 produk teratas, dan flag anomali** cocok dengan SQL terpisah atas Parquet.
- **Di browser:** filter toko, kategori, granularitas, dan kalender diklik langsung; halaman Tren, Kanal, dan Data diperiksa. Halaman Produk dan Anomali diperiksa pada putaran sebelumnya. Unduhan CSV belum diperiksa.

| Kartu KPI (2022–2025, semua toko) | Nilai |
|-----------------------------------|------:|
| Total pendapatan | Rp 10,89 M |
| Unit terjual | 18,70 jt |
| Baris transaksi | 9,95 jt |
| Rata-rata per baris | Rp 1,1 rb |

## 4. Skenario Uji Manual

| No | Skenario | Langkah | Hasil yang diharapkan | Hasil |
|:--:|----------|---------|-----------------------|:-----:|
| 1 | Filter toko | Pilih ST01 | Total turun dari Rp 10,89 M ke Rp 258,22 jt | Lolos |
| 2 | Filter kategori | Tambah Beverages | Total turun ke Rp 4,39 jt | Lolos |
| 3 | Granularitas | Klik Harian | Grafik harian, rata-rata bergerak 7 periode | Lolos |
| 4 | Rentang tanggal | Pilih tanggal awal dan akhir lewat kalender | KPI dan grafik mengikuti rentang | Lolos |
| 5 | Halaman Kanal | Klik menu Kanal | Diagram dan tabel tiga kanal tampil | Lolos |
| 6 | Halaman Data | Klik menu Data | Tabel tren dan tombol unduh tampil | Lolos |
| 7 | Tanggal terbalik | Tanggal akhir sebelum tanggal awal | Muncul pesan, tidak error | Lolos |
| 8 | Rentang satu hari | Pilih tanggal awal = akhir | Angka sesuai SQL | Lolos |
| 9 | Periode pembanding tidak utuh | Pilih 4-20 Januari 2022 | Persentase disembunyikan | Lolos |
| 10 | Menu di ponsel | Buka pada lebar 390 px | Menu menjadi satu baris di atas | Lolos |
| 11 | KPI di ponsel | Buka pada lebar 390 px | Empat kartu tersusun 2 x 2 | Lolos |
| 12 | Grafik Produk di ponsel | Buka halaman Produk | Label kode SKU, nilai tidak terpotong | Lolos |
| 13 | Tabel Anomali di ponsel | Buka halaman Anomali | Kolom catatan dapat digeser ke samping | Lolos |

Skenario 7 dan 8 dijalankan dengan `AppTest`, sisanya di browser.

## Temuan

1. **Persentase pembanding menyesatkan (sudah diperbaiki).** Untuk rentang 4–20 Januari 2022, kartu pendapatan menampilkan naik 473,5% karena periode pembandingnya hanya sebagian ada di data. Kini persentase disembunyikan jika periode sebelumnya tidak utuh.
2. **Satu produk sangat dominan.** `SKU04321` menyumbang sekitar Rp 1,07 miliar, kira-kira 10% dari total pendapatan.
3. **Jumlah baris berbeda dari dokumentasi.** Versi clean berisi 9.972.038 baris, sedangkan `data/README.md` dan `docs/architecture.md` menyebut 10.000.000.
4. **Jumlah flag anomali berbeda.** Ada 600 baris (400 `SLOW_MOVER`, 200 `STOCKOUT_RISK`), sedangkan dokumentasi menyebut ±240.
5. **Data asli tidak memicu karantina.** Aturan penolakan hanya teruji lewat fixture kecil.
6. **Peringkat produk beresolusi bulanan.** Rentang tanggal dibulatkan ke bulan penuh dan filter toko tidak berlaku.
7. **Tampilan:** nama toko di dropdown terpotong sehingga kota tidak terlihat, dan placeholder filter masih berbahasa Inggris.
8. **DuckDB 2.0.1 tidak bisa dimuat di komputer uji** (diblokir kebijakan Windows). Versi ini hanya teruji lewat CI, yang sempat menemukan satu kegagalan (`.pl()` tidak tersedia) dan sudah diperbaiki.

## Cara Mengulang

```bash
pip install -r requirements.txt
python -m pytest -v
# data asli:
python data/autodownload.py
python src/pipeline.py --version contaminated --raw data --out data/processed --max-reject-pct 1 --memory-limit 4GB
streamlit run app.py
```

## Langkah Berikutnya

1. Deploy ke Streamlit Community Cloud dengan `DATA_DIR = "hf://datasets/MipowHF/abd-mipowretail/agg"`, lalu pastikan label "Mode contoh" tidak muncul.
2. Pasang branch protection di `main`.
3. Koreksi angka pada temuan 3 dan 4 di dokumen.
