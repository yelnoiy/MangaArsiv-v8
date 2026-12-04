"""Seri kartı: oransal kapak, yumuşak köşeler, okunmamış rozeti, ilerleme
çubuğu, uzun basma ile hızlı menü. Izgara ve liste görünümü aynı kartı kullanır.

Ölçüler 4/8 dp ölçeğine uyar; dokunma hedefi her zaman ≥ 48 dp.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from bilesenler.kapak import CoverImage
from bilesenler.taban import BasDugme, TemaLabel
from tema.palet import BOSLUK, T, YARICAP, sp

UZUN_BASMA = 0.45      # saniye


class IlerlemeCubugu(Widget):
    """İnce ilerleme çubuğu (0..1)."""

    deger = NumericProperty(0.0)

    def __init__(self, yukseklik=3, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(yukseklik)
        self.bind(pos=self._ciz, size=self._ciz, deger=self._ciz)

    def _ciz(self, *_):
        self.canvas.clear()
        r = self.height / 2
        with self.canvas:
            Color(*T.orta_katman2)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 2)
            if self.deger > 0:
                Color(*T.vurgu)
                RoundedRectangle(pos=self.pos,
                                 size=(max(r * 2, self.width * min(1.0, self.deger)),
                                       self.height),
                                 radius=[(r, r)] * 2)


class Rozet(Widget):
    """Küçük yuvarlak sayaç/etiket rozeti."""

    def __init__(self, metin="", renk=None, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self._metin = str(metin)
        self._renk = renk
        self._etiket = Label(text=self._metin, font_size=sp(10), bold=True,
                             color=T.vurgu_metin, halign="center", valign="middle")
        self.add_widget(self._etiket)
        self.bind(pos=self._ciz, size=self._ciz)
        Clock.schedule_once(lambda dt: self._olcu(), 0)

    def _olcu(self):
        self._etiket.texture_update()
        self.width = max(dp(18), self._etiket.texture_size[0] + dp(8))
        self.height = dp(18)
        self._ciz()

    def ayarla(self, metin):
        self._metin = str(metin)
        self._etiket.text = self._metin
        self._olcu()

    def _ciz(self, *_):
        self._etiket.pos = self.pos
        self._etiket.size = self.size
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*(self._renk or T.vurgu))
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(self.height / 2, self.height / 2)] * 4)


class SeriKarti(BasDugme):
    """Tek seri kartı.

    `seri`: {"slug","ad","kapak","okunmamis","ilerleme","favori"}
    Olaylar: `on_kart` (kısa dokunma), `on_uzun` (uzun basma → hızlı menü).
    """

    ad = StringProperty("")
    kapak_url = StringProperty("")
    okunmamis = NumericProperty(0)
    ilerleme = NumericProperty(0.0)
    favori = BooleanProperty(False)
    alt_metin = StringProperty("")

    def __init__(self, seri: dict | None = None, gorunum: str = "izgara", **kw):
        super().__init__(**kw)
        self.gorunum = gorunum
        self.seri = dict(seri or {})
        self._uzun = None
        self._uzun_olay = None
        self.on_kart = None
        self.on_uzun = None
        self._kur()

    # -- kurulum -------------------------------------------------------
    def _kur(self):
        self.clear_widgets()
        s = self.seri
        self.ad = s.get("ad") or s.get("seri") or "Adsız"
        self.kapak_url = s.get("kapak") or ""
        self.okunmamis = int(s.get("okunmamis") or 0)
        self.ilerleme = float(s.get("ilerleme") or 0.0)
        self.favori = bool(s.get("favori"))
        self.alt_metin = s.get("alt") or ""

        if self.gorunum == "liste":
            self._kur_liste()
        else:
            self._kur_izgara()

    def _kur_izgara(self):
        kok = BoxLayout(orientation="vertical", spacing=BOSLUK["xs"],
                        size_hint_y=None)
        self._kapak_kap = FloatLayout(size_hint_y=None)
        self._kapak_kap.bind(width=self._kapak_orani)
        self.kapak = CoverImage(self.kapak_url, oran=1.45, yaricap="s")
        self._kapak_kap.add_widget(self.kapak)
        kok.add_widget(self._kapak_kap)

        self.baslik = Label(text=self.ad, font_size=sp(13), bold=True,
                            color=T.metin, halign="left", valign="top",
                            size_hint_y=None, height=dp(34), shorten=True,
                            shorten_from="right", max_lines=2)
        self.baslik.bind(size=lambda *_: setattr(self.baslik, "text_size", self.baslik.size))
        kok.add_widget(self.baslik)

        alt = BoxLayout(size_hint_y=None, height=dp(16), spacing=BOSLUK["xs"])
        self.rozet = Rozet(str(self.okunmamis)) if self.okunmamis else None
        if self.rozet:
            alt.add_widget(self.rozet)
            alt.add_widget(Widget())
        self.alt_etiket = Label(text=self.alt_metin, font_size=sp(11), color=T.soluk,
                                halign="right", valign="middle", shorten=True)
        self.alt_etiket.bind(size=lambda *_: setattr(self.alt_etiket, "text_size", self.alt_etiket.size))
        if self.alt_metin:
            alt.add_widget(self.alt_etiket)
        kok.add_widget(alt)

        self.cubuk = IlerlemeCubugu(3)
        self.cubuk.deger = self.ilerleme
        kok.add_widget(self.cubuk)
        self.add_widget(kok)
        self.bind(width=self._yukseklik)
        Clock.schedule_once(lambda dt: self._yukseklik(), 0)
        T.dinle(self.tema_uygula)

    def _kur_liste(self):
        kok = BoxLayout(orientation="horizontal", spacing=BOSLUK["m"],
                        padding=[0, BOSLUK["xs"]])
        self.kapak = CoverImage(self.kapak_url, oran=1.45, yaricap="xs")
        self.kapak.size_hint = (None, 1)
        self.kapak.width = dp(56)
        kok.add_widget(self.kapak)
        orta = BoxLayout(orientation="vertical", spacing=BOSLUK["xxs"])
        self.baslik = Label(text=self.ad, font_size=sp(14), bold=True, color=T.metin,
                            halign="left", valign="middle", shorten=True)
        self.baslik.bind(size=lambda *_: setattr(self.baslik, "text_size", self.baslik.size))
        orta.add_widget(self.baslik)
        self.alt_etiket = Label(text=self.alt_metin or ("%d yeni bölüm" % self.okunmamis
                                                        if self.okunmamis else ""),
                                font_size=sp(11), color=T.soluk, halign="left",
                                valign="middle", shorten=True)
        self.alt_etiket.bind(size=lambda *_: setattr(self.alt_etiket, "text_size", self.alt_etiket.size))
        orta.add_widget(self.alt_etiket)
        self.cubuk = IlerlemeCubugu(2)
        self.cubuk.deger = self.ilerleme
        orta.add_widget(self.cubuk)
        kok.add_widget(orta)
        self.rozet = Rozet(str(self.okunmamis)) if self.okunmamis else None
        if self.rozet:
            self.rozet.size_hint = (None, None)
            kok.add_widget(self.rozet)
        self.add_widget(kok)
        self.height = dp(64)
        self.size_hint_y = None
        T.dinle(self.tema_uygula)

    # -- ölçü ----------------------------------------------------------
    def _kapak_orani(self, *_):
        if not hasattr(self, "_kapak_kap"):
            return
        g = self.width if self.width > 1 else dp(120)
        h = g * 1.45
        self._kapak_kap.height = h
        self.kapak.size = (g, h)
        self.kapak.pos = self._kapak_kap.pos

    def _yukseklik(self, *_):
        if self.gorunum == "liste":
            return
        g = self.width if self.width > 1 else dp(120)
        self.height = g * 1.45 + dp(34) + dp(16) + dp(3) + BOSLUK["xs"] * 3

    def tema_uygula(self):
        try:
            if hasattr(self, "baslik"):
                self.baslik.color = T.metin
            if hasattr(self, "alt_etiket"):
                self.alt_etiket.color = T.soluk
            if hasattr(self, "cubuk"):
                self.cubuk._ciz()
        except Exception:  # noqa: BLE001
            pass

    # -- dokunma -------------------------------------------------------
    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._uzun_olay = Clock.schedule_once(lambda dt: self._uzun_bas(), UZUN_BASMA)
        return super().on_touch_down(touch)

    def _uzun_bas(self):
        self._uzun_olay = None
        self._uzun = True
        try:
            from cekirdek.android import titret
            titret(30)
        except Exception:  # noqa: BLE001
            pass
        if self.on_uzun:
            self.on_uzun(self, self.seri)

    def on_touch_up(self, touch):
        if self._uzun_olay is not None:
            self._uzun_olay.cancel()
            self._uzun_olay = None
        if self._uzun:
            self._uzun = False
            return True
        if self.collide_point(*touch.pos) and self.on_kart:
            self.on_kart(self, self.seri)
        return super().on_touch_up(touch)

    def on_touch_move(self, touch):
        if self._uzun_olay is not None and not self.collide_point(*touch.pos):
            self._uzun_olay.cancel()
            self._uzun_olay = None
        return super().on_touch_move(touch)

    def birak(self):
        try:
            self.kapak.birak()
        except Exception:  # noqa: BLE001
            pass
