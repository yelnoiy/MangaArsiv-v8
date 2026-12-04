"""Zoom düğmesi birim testi: tek basış, basılı tutma, hızlanma, sınır, durma."""
from __future__ import annotations

import os
import sys

os.environ.setdefault("KIVY_NO_ARGS", "1")
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from kivy.config import Config  # noqa: E402
Config.set("graphics", "width", "400")
Config.set("graphics", "height", "800")

from kivy.app import App  # noqa: E402
from kivy.clock import Clock  # noqa: E402

from bilesenler.zoom_dugmesi import (BASMA_GECIKMESI, HIZ_UST, ZOOM_MIN,
                                     ZOOM_MAKS, ZoomDugmesi)  # noqa: E402

HATA = []
deger = {"z": 1.0}


def kontrol(ad, kosul, ek=""):
    print(("  ok  " if kosul else "  HATA ") + ad + ("" if kosul else f"  ({ek})"))
    if not kosul:
        HATA.append(ad)


def kos(_dt):
    d = ZoomDugmesi(yon=1, adim=0.01, on_degis=lambda z: deger.__setitem__("z", z))
    d.deger = 1.0
    d.size = (100, 100)
    d.pos = (0, 0)

    # 1) tek basış = %1
    deger["z"] = 1.0
    d.bas(tekrar=False)
    kontrol("tek basış %1", abs(deger["z"] - 1.01) < 1e-9, deger["z"])

    # 2) 10 tek basış = %10
    for _ in range(10):
        d.bas(tekrar=False)
    kontrol("10 basış ≈ %1.10", abs(deger["z"] - 1.11) < 1e-9, deger["z"])

    # 3) sınır: 300 basış → %300
    for _ in range(300):
        d.bas(tekrar=False)
    kontrol("üst sınır %300", abs(deger["z"] - ZOOM_MAKS) < 1e-9, deger["z"])

    # 4) alt sınır
    d2 = ZoomDugmesi(yon=-1, adim=0.01, on_degis=lambda z: deger.__setitem__("z", z))
    d2.deger = 1.0
    deger["z"] = 1.0
    for _ in range(300):
        d2.bas(tekrar=False)
    kontrol("alt sınır %50", abs(deger["z"] - ZOOM_MIN) < 1e-9, deger["z"])

    # 5) basılı tutma: 400 ms bekle, sonra adım at; 2.5 s sonra hız 20/sn
    deger["z"] = 1.0
    d3 = ZoomDugmesi(yon=1, adim=0.01, on_degis=lambda z: deger.__setitem__("z", z))
    d3.size = (100, 100)
    d3.pos = (0, 0)
    d3.deger = 1.0
    d3.bas(tekrar=True)          # tekrar zamanlayıcısını başlat
    kontrol("basılı tutma: 400 ms bekler (zamanlayıcı kurulu)",
            d3._tekrar_olay is not None and d3._sayac == 1)
    adim_sayisi = {"n": 0}

    def ilerle(dt):
        adim_sayisi["n"] = d3._sayac
        print(f"      [izle] t={BASMA_GECIKMESI + 0.05:.2f} sayac={d3._sayac} "
              f"olay={type(d3._tekrar_olay).__name__} basildi={d3._basildi}")

    Clock.schedule_once(ilerle, BASMA_GECIKMESI + 0.05)
    Clock.schedule_once(lambda dt: kontrol(
        "400 ms sonra ilk tekrar adımı", adim_sayisi["n"] >= 1, adim_sayisi["n"]),
        BASMA_GECIKMESI + 0.12)
    # hızlanma: 400 ms + 1.5 s sonra ~7.5 adım (5/sn'den 20/sn'ye çıkarak)
    Clock.schedule_once(lambda dt: print(
        f"      [izle] 1.9s sayac={d3._sayac} olay={type(d3._tekrar_olay).__name__} "
        f"basildi={d3._basildi}"), BASMA_GECIKMESI + 1.5)
    Clock.schedule_once(lambda dt: kontrol(
        "hızlanma: 1.9 s içinde 5+ adım", d3._sayac >= 5, d3._sayac),
        BASMA_GECIKMESI + 1.55)

    def bitir(dt):
        n = d3._sayac
        d3.birak()               # bırakınca dursun
        kontrol("bırakınca zamanlayıcı durdu", d3._tekrar_olay is None)
        Clock.schedule_once(lambda _dt: kontrol(
            "bıraktıktan sonra adım artmıyor", d3._sayac == n,
            f"{n}->{d3._sayac}"), 0.4)
        Clock.schedule_once(lambda _dt: _son(), 0.5)

    Clock.schedule_once(bitir, BASMA_GECIKMESI + 2.6)


def _son():
    print("ZOOM", "HATALI" if HATA else "OK")
    for h in HATA:
        print("   !", h)
    Clock.schedule_once(lambda dt: _cik(), 0.1)


def _cik():
    App.get_running_app().stop()


class _Uyg(App):
    def build(self):
        from kivy.uix.widget import Widget
        w = Widget()
        Clock.schedule_once(kos, 0.3)
        return w


if __name__ == "__main__":
    _Uyg().run()
