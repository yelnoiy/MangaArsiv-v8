"""Durum koruma testi (istek 2): ekranlar yok edilmiyor mu, arama korunuyor mu?

Çalıştırma: python testler/_durum.py
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("KIVY_NO_ARGS", "1")
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from kivy.config import Config  # noqa: E402
Config.set("graphics", "width", "412")
Config.set("graphics", "height", "880")

from kivy.clock import Clock  # noqa: E402

import main as uygulama_modulu  # noqa: E402
from cekirdek import oturum  # noqa: E402

HATA: list[str] = []


def kontrol(ad, kosul, ek=""):
    print(("  ok  " if kosul else "  HATA ") + ad + ("" if kosul else f"  ({ek})"))
    if not kosul:
        HATA.append(ad)


def kosum(app):
    arama = app._ekranlar.get("arama")
    kesfet = app._ekranlar["kesfet"]

    # 1) arama yap
    app.arama_ac()
    e = app._ekranlar["arama"]
    e.sorgu = "one punch"
    e.giris.giris.text = "one punch"
    e.sonuclar = [{"slug": "one-punch-man", "ad": "One Punch Man"}]
    e.izgara.ayarla([{"slug": "one-punch-man", "ad": "One Punch Man"}])
    e._arandi = True
    ilk_id = id(e)

    # 2) başka sekmeye geç ve dön
    app.sekme_sec("kutuphane")
    kontrol("sekme: kütüphane aktif", app.gezinme.aktif == "kutuphane")
    app.sekme_sec("kesfet")
    arama2 = app._ekranlar["arama"]
    kontrol("arama ekranı YOK EDİLMEDİ (aynı nesne)", id(arama2) == ilk_id)
    kontrol("arama sorgusu korundu", arama2.sorgu == "one punch", arama2.sorgu)
    kontrol("arama sonuçları korundu", len(arama2.sonuclar) == 1,
            len(arama2.sonuclar))
    kontrol("ızgara verisi korundu", len(arama2.izgara.seriler) == 1,
            len(arama2.izgara.seriler))

    # 3) Keşfet kaydırma konumu
    kesfet.kaydir.scroll_y = 0.42
    kesfet.durum_kaydet()
    kontrol("kaydırma oturuma yazıldı",
            abs(oturum.kaydirma("kesfet") - 0.58) < 0.02, oturum.kaydirma("kesfet"))

    # 4) gezinme yığını: seri ekle, geri
    app.seri_ac("one-punch-man")
    kontrol("seri yığına eklendi",
            app.gezinme.yiginler["kesfet"].tepe() == "seri",
            app.gezinme.yiginler["kesfet"].tepe())
    app.geri()
    kontrol("geri → arama", app.gezinme.yiginler["kesfet"].tepe() == "arama",
            app.gezinme.yiginler["kesfet"].tepe())
    app.geri()
    kontrol("geri → kök", app.gezinme.yiginler["kesfet"].tepe() == "kesfet",
            app.gezinme.yiginler["kesfet"].tepe())

    # 5) tüm sekmelerden geç, hiçbiri yok olmasın
    adet_once = len(app._ekranlar)
    for s in ("kutuphane", "indirilenler", "gecmis", "ayarlar", "kesfet"):
        app.sekme_sec(s)
    kontrol("ekran sayısı azalmadı", len(app._ekranlar) >= adet_once,
            f"{adet_once}→{len(app._ekranlar)}")
    kontrol("arama hâlâ aynı nesne", id(app._ekranlar["arama"]) == ilk_id)

    # 6) oturum dosyası gezinmeyi saklıyor mu
    app._hepsini_kaydet()
    kontrol("oturumda aktif sekme var", bool(oturum.al("aktif_sekme")),
            oturum.al("aktif_sekme"))
    kontrol("oturumda sekme yığınları var",
            bool((oturum.al("yiginlar") or {}).get("kesfet")),
            str((oturum.al("yiginlar") or {}).get("kesfet"))[:60])

    print("DURUM", "HATALI" if HATA else "OK")
    for h in HATA:
        print("   !", h)
    Clock.schedule_once(lambda dt: app.stop(), 0.3)


class _Uyg(uygulama_modulu.MangaApp):
    def _arka_isler(self):
        pass          # testte ağa çıkma


def baslat():
    app = _Uyg()
    Clock.schedule_once(lambda dt: kosum(app), 2.0)
    app.run()


if __name__ == "__main__":
    baslat()
