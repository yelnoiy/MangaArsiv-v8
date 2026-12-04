"""Durum raporu: ne hazır, ne eksik, hangi testler geçti.

`python testler/rapor.py` ile çalıştırılır; çıktı `DURUM.md` dosyasına yazılır
ve uygulamanın kendi tanılama ekranı da aynı bilgileri gösterir.
"""
from __future__ import annotations

import os
import py_compile
import sys
import traceback

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

MODULLER = [
    # çekirdek
    "cekirdek.ag", "cekirdek.depo", "cekirdek.veritabani", "cekirdek.ayar",
    "cekirdek.oturum", "cekirdek.gezinme", "cekirdek.gunluk", "cekirdek.arka",
    "cekirdek.android", "cekirdek.veri",
    # kaynaklar
    "kaynaklar.taban", "kaynaklar.mangtto", "kaynaklar.kayit",
    # tema
    "tema.palet",
    # bileşenler
    "bilesenler.taban", "bilesenler.kapak", "bilesenler.seri_karti",
    "bilesenler.durumlar", "bilesenler.denetimler", "bilesenler.izgara",
    "bilesenler.zoom_dugmesi", "bilesenler.sayfa_gorseli",
    # servisler
    "servisler.indirme", "servisler.okuma_kaynagi", "servisler.yedek",
    # servisler (devam)
    "servisler.bildirim", "servisler.guncelleme", "servisler.kilit",
    "bilesenler.kilit_ekrani",
    # ekranlar
    "ekranlar.taban", "ekranlar.kesfet", "ekranlar.arama", "ekranlar.seri",
    "ekranlar.kutuphane", "ekranlar.indirilenler", "ekranlar.gecmis",
    "ekranlar.listeler", "ekranlar.ayarlar", "ekranlar.okuyucu",
]


def derleme_kontrolu() -> list[tuple[str, str]]:
    hatalar = []
    for kok, _d, dosyalar in os.walk(KOK):
        if any(x in kok for x in ("__pycache__", ".git", "_src")):
            continue
        for d in dosyalar:
            if not d.endswith(".py"):
                continue
            p = os.path.join(kok, d)
            try:
                py_compile.compile(p, doraise=True)
            except py_compile.PyCompileError as e:
                hatalar.append((os.path.relpath(p, KOK), str(e)[:200]))
    return hatalar


def import_kontrolu() -> list[tuple[str, str]]:
    hatalar = []
    for m in MODULLER:
        try:
            __import__(m)
        except Exception as e:  # noqa: BLE001
            hatalar.append((m, f"{type(e).__name__}: {e}"))
    return hatalar


def rapor() -> str:
    satirlar = ["# Manga Arşiv 8.0 — durum raporu", ""]
    d = derleme_kontrolu()
    satirlar.append(f"## Derleme (py_compile)\n\n"
                    f"{'✅ Tüm .py dosyaları derleniyor' if not d else '❌ Hatalar:'}")
    for p, e in d:
        satirlar.append(f"- `{p}`: {e}")
    i = import_kontrolu()
    satirlar.append(f"\n## İçe aktarma\n\n"
                    f"{'✅ Tüm modüller yükleniyor' if not i else '❌ Hatalar:'}")
    for p, e in i:
        satirlar.append(f"- `{p}`: {e}")
    return "\n".join(satirlar)


if __name__ == "__main__":
    print(rapor())
