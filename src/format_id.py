"""Format angka gaya Indonesia (titik ribuan, koma desimal)."""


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


def persen(nilai, desimal=1):
    return f"{angka_id(nilai, desimal)}%"


def delta_persen(sekarang, sebelumnya):
    if not sebelumnya:
        return None
    return f"{persen((sekarang - sebelumnya) / sebelumnya * 100)} vs periode sebelumnya"
