"""Kapak görseli yükleyici: bellek LRU + disk önbelleği + eşzamanlı indirme.

* `CoverImage` bir URL ister; önbellekte varsa anında gösterir, yoksa arka
  planda indirir (Kivy `CoreImage` dosyadan yükler — `Texture` nesnesi
  paylaşılmaz, RAM'de tek kopya tutulur).
* Ekran dışına çıkan kapaklar `birak()` ile dokusunu serbest bırakır.
* Ağ katmanı (`cekirdek.ag`) zaten izinli alan adı + TTL + retry uygular.
"""
from __future__ import annotations

import os
import threading

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from cekirdek import ag, depo, gunluk
from tema.palet import T

_havuz = None
_havuz_kilit = threading.Lock()
_istekte: dict[str, list] = {}


def havuz():
    global _havuz
    with _havuz_kilit:
        if _havuz is None:
            from cekirdek.arka import Havuz
            _havuz = Havuz(4)
        return _havuz


class CoverImage(Widget):
    """Oransal kapak: `oran` = yükseklik/genişlik (kapak için ~1.45)."""

    def __init__(self, url: str = "", oran: float = 1.45, yaricap="s",
                 yer_tut: bool = True, **kw):
        super().__init__(**kw)
        self._url = ""
        self._doku = None
        self._yaricap = yaricap
        self._yukleniyor = False
        self._gorunur = True
        self.bind(pos=self._ciz, size=self._ciz)
        if url:
            self.yukle(url)

    # -- genel ---------------------------------------------------------
    def yukle(self, url: str):
        if url == self._url:
            return
        self._url = url or ""
        self._doku = None
        self._ciz()
        if not self._url:
            return
        yol = ag.gorsel_yerel(self._url)
        if yol and os.path.exists(yol):
            self._doku_yukle(yol)
            return
        self._arka_planda_indir()

    def birak(self):
        """Belleği boşalt (RecycleView geri dönüşümü)."""
        self._doku = None
        self._url = ""
        self._ciz()

    # -- iç ------------------------------------------------------------
    def _arka_planda_indir(self):
        if self._yukleniyor:
            return
        self._yukleniyor = True
        url = self._url

        def is_():
            try:
                ag.gorsel(url)
                return ag.gorsel_yerel(url)
            except ag.AgHatasi:
                return None

        def bitti(yol):
            self._yukleniyor = False
            if yol and self._url == url:
                self._doku_yukle(yol)

        def hata(_e):
            self._yukleniyor = False

        havuz().kos(is_, bitti=bitti, hata=hata)

    def _doku_yukle(self, yol: str):
        try:
            img = CoreImage(yol, nocache=False)
            self._doku = img.texture
        except Exception as e:  # noqa: BLE001
            gunluk.uyari("kapak yüklenemedi", str(e)[:80])
            self._doku = None
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        r = self._yaricap
        if isinstance(r, str):
            from tema.palet import YARICAP
            r = YARICAP.get(r, dp(10))
        with self.canvas:
            if self._doku is not None:
                Color(1, 1, 1, 1)
                if r:
                    RoundedRectangle(texture=self._doku, pos=self.pos, size=self.size,
                                     radius=[(r, r)] * 4)
                else:
                    Rectangle(texture=self._doku, pos=self.pos, size=self.size)
            else:
                Color(*T.panel3)
                if r:
                    RoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 4)
                else:
                    Rectangle(pos=self.pos, size=self.size)
                Color(*T.cok_soluk[:3], 0.5)
                from kivy.graphics import Line
                Line(rounded_rectangle=(self.x, self.y, self.width, self.height, r or 0),
                     width=dp(1))
