"""Durum bileşenleri: iskelet (shimmer), boş durum, hata durumu, yükleme.

Her liste/ızgara yüklenirken `Iskelet` gösterir; sonuç boşsa `BosDurum`,
hata varsa `HataDurumu` (ikon + açıklama + aksiyon butonu) gösterilir.
`Animasyonlar azalt` açıksa shimmer durur (sabit parlaklık).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from bilesenler.taban import BasDugme, TemaBox, TemaWidget
from tema.palet import BOSLUK, T, YARICAP, sp


class IskeletKutu(TemaWidget):
    """Tek iskelet bloğu; `parlaklik` 0..1 shimmer için."""

    def __init__(self, yaricap="xs", **kw):
        super().__init__(**kw)
        self._yaricap = yaricap
        self.parlaklik = 0.0
        self.bind(pos=self._ciz, size=self._ciz)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        r = YARICAP.get(self._yaricap, dp(8)) if isinstance(self._yaricap, str) else self._yaricap
        with self.canvas:
            from tema.palet import karistir
            renk = karistir(T.iskelet, T.iskelet_parlak, self.parlaklik)
            Color(*renk)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 4)


class IskeletIzgara(TemaWidget):
    """Kapak ızgarası iskeleti (shimmer animasyonlu)."""

    def __init__(self, adet=6, sutun=3, animasyon=True, **kw):
        super().__init__(**kw)
        self.adet = adet
        self.sutun = sutun
        self.animasyon = animasyon
        self._parcalar = []
        self._olay = None
        self.bind(size=self._yerles, pos=self._yerles)
        self._kur()

    def _kur(self):
        self.clear_widgets()
        self._parcalar = []
        for _i in range(self.adet):
            k = IskeletKutu(yaricap="s")
            self._parcalar.append(k)
            self.add_widget(k)
        if self.animasyon:
            self._olay = Clock.schedule_interval(self._titre, 1 / 30)
        self._yerles()

    def _titre(self, dt):
        import math
        import time
        f = (math.sin(time.time() * 2.2) + 1) / 2
        for p in self._parcalar:
            p.parlaklik = f * 0.8
            p._ciz()

    def _yerles(self, *_):
        if not self._parcalar:
            return
        b = BOSLUK["s"]
        sutun = max(1, self.sutun)
        gen = (self.width - b * (sutun + 1)) / sutun
        yuk = gen * 1.45 + dp(30)
        for i, p in enumerate(self._parcalar):
            s, r = i % sutun, i // sutun
            p.size = (gen, yuk)
            p.pos = (self.x + b + s * (gen + b),
                     self.top - b - (r + 1) * yuk - r * b)

    def durdur(self):
        if self._olay:
            self._olay.cancel()
            self._olay = None


class _IkonYuvarlak(TemaWidget):
    def __init__(self, ikon="bos", boyut=72, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.size = (dp(boyut), dp(boyut))
        self.ikon = ikon
        self.bind(pos=self._ciz, size=self._ciz)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(*T.vurgu_yumusak)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(self.width / 2, self.width / 2)] * 4)
            Color(*T.cok_soluk)
            Line(circle=(self.center_x, self.center_y, self.width * 0.22), width=dp(2))


class DurumGorunumu(TemaBox):
    """Ortada ikon + başlık + açıklama + (isteğe bağlı) aksiyon butonu."""

    def __init__(self, ikon="bos", baslik="", aciklama="", aksiyon=None,
                 aksiyon_metni="Yeniden dene", **kw):
        super().__init__(orientation="vertical", spacing=BOSLUK["s"],
                         padding=BOSLUK["xl"], **kw)
        self.aksiyon = aksiyon
        self.add_widget(Widget(size_hint_y=0.35))
        self._ikon = _IkonYuvarlak(ikon)
        sar = BoxLayout(size_hint_y=None, height=dp(72))
        sar.add_widget(Widget())
        sar.add_widget(self._ikon)
        sar.add_widget(Widget())
        self.add_widget(sar)
        self.baslik = Label(text=baslik, font_size=sp(17), bold=True, color=T.metin,
                            halign="center", size_hint_y=None, height=dp(28))
        self.add_widget(self.baslik)
        self.aciklama = Label(text=aciklama, font_size=sp(13), color=T.soluk,
                              halign="center", valign="top", size_hint_y=None,
                              height=dp(48))
        self.add_widget(self.aciklama)
        if aksiyon and aksiyon_metni:
            self.buton = BasDugme(size_hint=(None, None), size=(dp(160), dp(44)))
            self.buton.pos_hint = {"center_x": 0.5}
            with self.buton.canvas.before:
                pass
            self.buton.bind(on_release=lambda *_: self.aksiyon())
            self._buton_metni = Label(text=aksiyon_metni, font_size=sp(14),
                                      bold=True, color=T.vurgu_metin)
            self.buton.add_widget(self._buton_metni)
            self.buton.bind(pos=self._buton_ciz, size=self._buton_ciz)
            self.add_widget(Widget(size_hint_y=None, height=BOSLUK["m"]))
            sar2 = BoxLayout(size_hint_y=None, height=dp(44))
            sar2.add_widget(Widget())
            sar2.add_widget(self.buton)
            sar2.add_widget(Widget())
            self.add_widget(sar2)
        self.add_widget(Widget(size_hint_y=0.5))
        T.dinle(self.tema_uygula)

    def _buton_ciz(self, *_):
        b = self.buton
        b.canvas.before.clear()
        with b.canvas.before:
            Color(*T.vurgu)
            RoundedRectangle(pos=b.pos, size=b.size,
                             radius=[(YARICAP["tam"], YARICAP["tam"])] * 4)

    def tema_uygula(self):
        self.baslik.color = T.metin
        self.aciklama.color = T.soluk
        self._ikon._ciz()
        if hasattr(self, "buton"):
            self._buton_ciz()
            self._buton_metni.color = T.vurgu_metni


def BosDurum(baslik="Burada bir şey yok", aciklama="", ikon="bos",
             aksiyon=None, aksiyon_metni="") -> DurumGorunumu:
    return DurumGorunumu(ikon=ikon, baslik=baslik, aciklama=aciklama,
                         aksiyon=aksiyon, aksiyon_metni=aksiyon_metni)


def HataDurumu(mesaj: str, aksiyon=None, baslik="Bir sorun oldu") -> DurumGorunumu:
    return DurumGorunumu(ikon="hata", baslik=baslik,
                         aciklama=mesaj or "Bağlantıyı denetleyip yeniden deneyin.",
                         aksiyon=aksiyon, aksiyon_metni="Yeniden dene")


class YukleniyorCubugu(TemaWidget):
    """Belirsiz (indeterminate) ince ilerleme çubuğu."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(2)
        self._t = 0.0
        self._olay = Clock.schedule_interval(self._adim, 1 / 30)
        self.bind(pos=self._ciz, size=self._ciz)

    def _adim(self, dt):
        self._t = (self._t + dt * 0.9) % 1.0
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(*T.orta_katman)
            Rectangle(pos=self.pos, size=self.size)
            w = self.width * 0.32
            x = self.x + (self.width + w) * self._t - w
            Color(*T.vurgu)
            Rectangle(pos=(max(self.x, x), self.y),
                      size=(min(w, self.x + self.width - max(self.x, x)), self.height))

    def durdur(self):
        if self._olay:
            self._olay.cancel()
            self._olay = None
