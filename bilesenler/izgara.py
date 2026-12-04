"""RecycleView tabanlı sanallaştırılmış kapak ızgarası ve liste görünümü.

* Ekran genişliğine göre sütun sayısı (min kart genişliği ~108 dp).
* Görünmeyen kartlar geri dönüştürülür, kapak dokuları bırakılır → düşük RAM.
* Kaydırma konumu `scroll_y` üzerinden dışa açılır; ekranlar bunu oturuma yazar.
"""
from __future__ import annotations

from kivy.metrics import dp
from kivy.properties import NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.recycleboxlayout import RecycleBoxLayout
from kivy.uix.recyclegridlayout import RecycleGridLayout
from kivy.uix.recycleview import RecycleView
from kivy.uix.recycleview.layout import LayoutSelectionBehavior
from kivy.uix.recycleview.views import RecycleDataViewBehavior
from kivy.uix.widget import Widget

from bilesenler.seri_karti import SeriKarti
from tema.palet import BOSLUK, T


class SeriKartiRv(RecycleDataViewBehavior, SeriKarti):
    """RecycleView hücresi: veriyi alır, geri dönüşümde kapağı bırakır."""

    def refresh_view_attrs(self, rv, index, data):
        self.gorunum = data.get("gorunum", "izgara")
        self.seri = dict(data.get("seri") or {})
        self.on_kart = data.get("on_kart")
        self.on_uzun = data.get("on_uzun")
        self._kur()
        return super().refresh_view_attrs(rv, index, data)

    def on_recycle(self):
        self.birak()


SeriKartiRv.kivy_class = "SeriKartiRv"


class SeriGorunumu(RecycleView):
    """`seriler` listesini ızgara ya da liste olarak gösterir."""

    sutun = NumericProperty(3)

    def __init__(self, gorunum="izgara", on_kart=None, on_uzun=None, **kw):
        super().__init__(**kw)
        self.gorunum = gorunum
        self.on_kart = on_kart
        self.on_uzun = on_uzun
        self.seriler: list[dict] = []
        self.viewclass = SeriKartiRv
        self._duzen_kur()
        self.bind(width=self._sutun_hesapla)

    # -- düzen ---------------------------------------------------------
    def _duzen_kur(self):
        self.clear_widgets()
        if self.gorunum == "liste":
            duzen = RecycleBoxLayout(orientation="vertical", default_size=(None, dp(64)),
                                     default_size_hint=(1, None),
                                     size_hint_y=None, spacing=dp(2),
                                     padding=[BOSLUK["m"], BOSLUK["xs"]])
            duzen.bind(minimum_height=duzen.setter("height"))
        else:
            duzen = RecycleGridLayout(cols=max(1, int(self.sutun)),
                                      default_size=(dp(120), dp(190)),
                                      default_size_hint=(1, None),
                                      size_hint_y=None, spacing=BOSLUK["s"],
                                      padding=[BOSLUK["m"], BOSLUK["s"]])
            duzen.bind(minimum_height=duzen.setter("height"))
        self.duzen = duzen
        self.add_widget(duzen)

    def _sutun_hesapla(self, *_):
        if self.gorunum == "liste":
            return
        gen = max(dp(108), dp(112))
        yeni = max(2, min(8, int((self.width - BOSLUK["m"] * 2) // gen)))
        if yeni != self.sutun:
            self.sutun = yeni
            self.duzen.cols = yeni

    # -- veri ----------------------------------------------------------
    def ayarla(self, seriler: list[dict]):
        self.seriler = list(seriler or [])
        self.data = [self._kayit(s) for s in self.seriler]

    def _kayit(self, s: dict) -> dict:
        return {"seri": dict(s), "gorunum": self.gorunum,
                "on_kart": self.on_kart, "on_uzun": self.on_uzun}

    def ekle(self, seriler: list[dict]):
        self.seriler.extend(seriler or [])
        self.data = self.data + [self._kayit(s) for s in (seriler or [])]

    def temizle(self):
        self.seriler = []
        self.data = []

    # -- kaydırma ------------------------------------------------------
    def oran(self) -> float:
        try:
            return max(0.0, min(1.0, float(self.scroll_y)))
        except Exception:  # noqa: BLE001
            return 0.0

    def orana_git(self, oran: float):
        try:
            self.scroll_y = max(0.0, min(1.0, float(oran or 0)))
        except Exception:  # noqa: BLE001
            pass

    def basa_don(self):
        self.oran_git(1.0)

    def gorunum_degistir(self, gorunum: str):
        if gorunum == self.gorunum:
            return
        self.gorunum = gorunum
        self._duzen_kur()
        self._sutun_hesapla()
        self.ayarla(self.seriler)
