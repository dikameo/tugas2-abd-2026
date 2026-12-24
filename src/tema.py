"""Gaya tampilan dashboard, mengikuti desain Finexy Pro di Penpot."""

from html import escape

ORANYE = "#ea5a24"
ORANYE_MUDA = "#f9bfa2"
HITAM = "#161616"
ABU = "#6f6f6f"
GARIS = "#f3f3f3"
FONT = "Plus Jakarta Sans, sans-serif"

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

html, body, .stApp, .stApp p, .stApp label, .stApp input, .stApp button, .stApp h1, .stApp h2, .stApp h3 {
    font-family: 'Plus Jakarta Sans', sans-serif;
}
.stApp { background: #f0f0f0; }
[data-testid="stHeader"] { background: transparent; }
.stMainBlockContainer { max-width: 1440px; padding: 2.5rem 1.5rem 1.5rem; }

/* Rail navigasi */
.st-key-rail { background: #fff; border-radius: 28px; padding: 20px 8px; position: sticky; top: 3rem; }
.st-key-rail button { width: 100%; height: 68px; border: 0; border-radius: 20px; background: transparent; color: #6f6f6f; padding: 4px; }
.st-key-rail button p { font-size: 11px; font-weight: 600; }
.st-key-rail button > div > span { display: flex; flex-direction: column; align-items: center; gap: 4px; }
.st-key-rail button span { margin: 0; }
.st-key-rail button p { white-space: nowrap; }
.st-key-rail button[kind="primary"], .st-key-rail button[kind="primary"] * { background-color: #161616; color: #fff !important; }
.st-key-rail button:hover { color: #ea5a24; }
.st-key-rail [data-testid="stElementContainer"], .st-key-rail .stButton { width: 100% !important; }

/* Judul */
.judul h1 { font-size: 28px; font-weight: 700; padding: 0; margin: 0; }
.judul p { font-size: 13px; color: #6f6f6f; margin: 0; }
.chip-contoh { display: inline-block; float: right; background: #fdebe3; color: #b93e10; font-size: 12px; font-weight: 600; padding: 9px 16px; border-radius: 18px; }

/* Kartu */
.st-key-kartu_filter, .st-key-konten { background: #fff; border-radius: 24px; padding: 20px 28px; }
.judul-filter { font-size: 15px; font-weight: 700; padding-top: 1.6rem; }
.insight { background: #fdf3ee; border-left: 4px solid #ea5a24; border-radius: 14px; padding: 12px 16px; margin: .25rem 0 1.75rem; font-size: 13px; line-height: 1.55; color: #161616; }
.insight b { color: #b93e10; margin-right: 6px; }
.stApp [data-testid="stWidgetLabel"] p { font-size: 12px; font-weight: 600; color: #6f6f6f; white-space: nowrap; }
.stApp [data-baseweb="input"], .stApp [data-baseweb="base-input"], .stApp [data-baseweb="select"] > div {
    background: #f3f3f3; border-color: #f3f3f3; border-radius: 14px;
}
.judul-kartu { font-size: 18px; font-weight: 700; margin: 0; }
.sub-kartu { font-size: 13px; color: #6f6f6f; margin: 0 0 .5rem; }

/* KPI */
[class*="st-key-kpi_"] { background: #fff; border-radius: 24px; padding: 16px 20px; position: relative; }
[class*="st-key-kpi_"] [data-testid="stMetricValue"] { font-size: 30px; font-weight: 700; }
[class*="st-key-kpi_"] [data-testid="stMetricDelta"] { background: transparent; color: #6f6f6f; padding: 0; font-size: 12px; }
[class*="st-key-kpi_"] [data-testid="stMetricDelta"] svg { display: none; }
[class*="st-key-kpi_"]::after { position: absolute; top: 14px; right: 18px; width: 36px; height: 36px; border-radius: 50%; background: #f3f3f3; display: flex; align-items: center; justify-content: center; font-size: 18px; }
.st-key-kpi_pendapatan { background: #ea5a24; }
.st-key-kpi_pendapatan * { color: #fff !important; }
.st-key-kpi_pendapatan::after { content: "◎"; background: rgba(255,255,255,.22); color: #fff; }
.st-key-kpi_unit::after { content: "▭"; }
.st-key-kpi_baris::after { content: "≡"; }
.st-key-kpi_rata::after { content: "▤"; }

/* Segmented control dari st.radio */
.st-key-grain [role="radiogroup"], .st-key-metrik [role="radiogroup"] { background: #f3f3f3; border-radius: 22px; padding: 4px; gap: 0; width: fit-content; flex-wrap: nowrap; }
.st-key-grain [role="radiogroup"] label, .st-key-metrik [role="radiogroup"] label { margin: 0; padding: 6px 14px; border-radius: 18px; }
.st-key-grain [data-testid="stRadioOption"] div:has(> [data-testid="stMarkdownContainer"]) > div:not([data-testid]),
.st-key-metrik [data-testid="stRadioOption"] div:has(> [data-testid="stMarkdownContainer"]) > div:not([data-testid]) { display: none; }
.st-key-grain [role="radiogroup"] p, .st-key-metrik [role="radiogroup"] p { font-size: 12px; font-weight: 600; color: #6f6f6f; }
.st-key-grain [role="radiogroup"] label:has(input:checked), .st-key-metrik [role="radiogroup"] label:has(input:checked) { background: #161616; }
.st-key-grain [role="radiogroup"] label:has(input:checked) p, .st-key-metrik [role="radiogroup"] label:has(input:checked) p { color: #fff; }

/* Chip multiselect */
.stApp [data-baseweb="tag"] { border-radius: 14px; }
.st-key-jenis_flag [data-baseweb="tag"]:nth-of-type(2) { background: #161616; }

/* Angka anomali */
.angka { background: #f3f3f3; border-radius: 20px; padding: 14px 20px; border-left: 6px solid #ea5a24; margin-bottom: .5rem; }
.angka.hitam { border-left-color: #161616; }
.angka span { font-size: 13px; color: #6f6f6f; }
.angka b { display: block; font-size: 30px; }

/* Tabel */
.tabel-wrap { max-height: 360px; overflow: auto; margin-bottom: 1rem; }
table.tabel { width: 100%; border-collapse: collapse; font-size: 13px; }
table.tabel th { position: sticky; top: 0; background: #f3f3f3; color: #6f6f6f; font-size: 12px; font-weight: 600; padding: 12px 16px; border: 0; text-align: left; }
table.tabel td { padding: 12px 16px; border: 0; border-bottom: 1px solid #f3f3f3; }
table.tabel .kanan { text-align: right; }
.lencana { font-size: 11px; font-weight: 700; padding: 5px 12px; border-radius: 12px; background: #ececec; }
.lencana.stockout { background: #fdebe3; color: #b93e10; }
.titik { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 10px; }

/* Tombol unduh */
.stApp [data-testid="stDownloadButton"] button { background: #161616; color: #fff; border: 0; border-radius: 22px; padding: 10px 28px; }

.st-key-produk_hp { display: none; }

/* Ponsel. 640px = batas Streamlit menumpuk kolom. */
@media (max-width: 640px) {
    .stMainBlockContainer { padding: 3.5rem .75rem 1rem; }
    /* Rail menjadi bilah menu mendatar */
    .st-key-rail { flex-direction: row; gap: 2px; position: static; padding: 6px; border-radius: 20px; }
    .st-key-rail [data-testid="stElementContainer"] { flex: 1 1 0; min-width: 0; }
    .st-key-rail button { height: 56px; border-radius: 16px; padding: 2px; }
    .judul h1 { font-size: 22px; }
    .chip-contoh { float: none; }
    .st-key-kartu_filter, .st-key-konten { padding: 14px; border-radius: 20px; }
    .judul-filter { padding-top: 0; }
    /* Kartu KPI 2 x 2 */
    [data-testid="stHorizontalBlock"]:has([class*="st-key-kpi_"]):not(:has(.st-key-rail)) { flex-direction: row; flex-wrap: wrap; gap: .5rem; }
    [data-testid="stHorizontalBlock"]:has([class*="st-key-kpi_"]):not(:has(.st-key-rail)) > [data-testid="stColumn"] { min-width: calc(50% - .25rem); flex: 1 1 calc(50% - .25rem); }
    [class*="st-key-kpi_"] { padding: 12px 14px; border-radius: 18px; height: 100%; }
    [class*="st-key-kpi_"] [data-testid="stMetricValue"] { font-size: 21px; }
    [class*="st-key-kpi_"]::after { display: none; }
    table.tabel th, table.tabel td { padding: 8px; font-size: 11px; }
    table.tabel td:nth-child(4) { min-width: 200px; }
    .st-key-produk_lebar { display: none; }
    .st-key-produk_hp { display: flex; }
}
</style>
"""


def tabel_html(judul_kolom, baris, kolom_kanan=()):
    """Susun tabel HTML. Sel berupa str di-escape; sel berupa tuple (html,) dipakai apa adanya."""

    def kelas(i):
        return ' class="kanan"' if i in kolom_kanan else ""

    kepala = "".join(f"<th{kelas(i)}>{escape(str(j))}</th>" for i, j in enumerate(judul_kolom))
    isi = ""
    for r in baris:
        sel = "".join(
            f"<td{kelas(i)}>{v[0] if isinstance(v, tuple) else escape(str(v))}</td>"
            for i, v in enumerate(r)
        )
        isi += f"<tr>{sel}</tr>"
    return f'<div class="tabel-wrap"><table class="tabel"><thead><tr>{kepala}</tr></thead><tbody>{isi}</tbody></table></div>'
