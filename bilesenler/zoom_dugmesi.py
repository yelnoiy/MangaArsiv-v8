"""Zoom düğmesi: her basışta %1, basılı tutunca hızlanan tekrar.

Davranış (istek 1.2):
* Basış → +1 adım (varsayılan 1 → %1).
* Basılı tutma → ilk 400 ms bekle, sonra saniyede ~5 adım, tutmaya devam
  ettikçe saniyede 20 adıma kadar hızlanır.
* Parmak kalkınca ya da dokunma iptal edilince (scroll, başka parmak, ekran
  dışına çıkma) hemen durur.
* Geçerli değer alt çubukta gösterilir; sınır %50–%300.

Hızlanma eğrisi: `hiz = 5 + (20-5) * min(1, gecen_sure / 2.5)`
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from bilesenler.taban import BasDugme
from tema.palet import DOKUNMA_MIN, T, YARICAP, sp

BASMA_GECIKMESI = 0.40       # ms cinsinden ilk bekleme
HIZ_BASLANGIC = 5.0          # adım/sn
HIZ_UST = 20.0               # adım/sn
HIZLANMA_SURESI = 2.5        # saniye
ZOOM_MIN = 0.50
ZOOM_MAKS = 3.00


class ZoomDugmesi(BasDugme):
    """Basılı tutunca hızlanan +/- düğmesi."""

    def __init__(self, yon=1, adim=0.01, on_degis=None, on_bas=None, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.size = (dp(DOKUNMA_MIN), dp(DOKUNMA_MIN))
        self.yon = 1 if yon >= 0 else -1
        self.adim = abs(float(adim)) * self.yon
        self.on_degis = on_degis
        self.on_bas = on_bas
        self._ilk_zaman = 0.0
        self._son_adim = 0.0
        self._olay = None
        self._basildi = False
        self._adet = 0
        self._deger = 1.0
        self._etiket = Label(text="+" if self.yon > 0 else "−", font_size=sp(20),
                             bold=True, color=T.metin, halign="center", valign="middle")
        self.add_widget(self._etiket)
        self.bind(pos=self._yerles, size=self._yerles)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def _yerles(self, *_):
        self._etiket.pos = self.pos
        self._etiket.size = self.size

    def tema_uygula(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*T.orta_katman)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(YARICAP["s"], YARICAP["s"])] * 4)
        self._etiket.color = T.metin

    @property
    def _tekrar_olay(self):
        """Basılı tutma zamanlayıcısı (test ve tanılama için)."""
        return self._olay

    @property
    def deger(self) -> float:
        return self._deger

    @deger.setter
    def deger(self, v: float):
        self._deger = max(ZOOM_MIN, min(ZOOM_MAKS, float(v or 1.0)))

    @property
    def _sayac(self) -> int:
        return self._adet

    def bas(self, tekrar: bool = False):
        """Düğmeye bas (dokunma olayı olmadan; test ve erişilebilirlik için)."""
        self._bas(tekrar=tekrar)

    def birak(self):
        """Basılı tutmayı bitir."""
        self.durdur()

    def _bas(self, tekrar: bool = True):
        self._basildi = True
        import time
        self._ilk_zaman = time.monotonic()
        self._son_adim = self._ilk_zaman
        self._adim_uygula()
        if tekrar:
            self._olay = Clock.schedule_once(self._gecikme_bitti, BASMA_GECIKMESI)

    def _birak(self):
        self.durdur()

    # -- dokunma -------------------------------------------------------
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        # çok parmaklı hareket yok sayılır
        if getattr(touch, "multitouch_sim", False):
            return False
        self._bas(tekrar=True)
        return True

    def _gecikme_bitti(self, _dt):
        # 400 ms doldu: hızlanma eğrisi bu andan itibaren sayılır
        import time
        self._ilk_zaman = time.monotonic()
        self._son_adim = self._ilk_zaman
        self._olay = Clock.schedule_interval(self._titre, 0.05)

    def _titre(self, dt):
        if not self._basildi:
            self.durdur()
            return False
        import time
        simdi = time.monotonic()
        gecen = simdi - self._ilk_zaman
        oran = min(1.0, max(0.0, gecen / HIZLANMA_SURESI))
        hiz = HIZ_BASLANGIC + (HIZ_UST - HIZ_BASLANGIC) * oran
        aralik = 1.0 / hiz
        if simdi - self._son_adim >= aralik:
            self._son_adim = simdi
            self._adim_uygula()

    def _adim_uygula(self):
        """Bir adım uygula; `on_degis(yeni_deger)` çağrılır (sınır burada)."""
        self._adet += 1
        if self.on_bas:
            self.on_bas()
        if self.on_degis:
            self._deger = max(ZOOM_MIN, min(ZOOM_MAKS, self._deger + self.adim))
            self.on_degis(self._deger)

    def on_touch_up(self, touch):
        if self._basildi:
            self.durdur()
        return super().on_touch_up(touch)

    def on_touch_move(self, touch):
        if self._basildi and not self.collide_point(*touch.pos):
            self.durdur()
        return super().on_touch_move(touch)

    def durdur(self):
        """Basılı tutmayı bitir (parmak kalktı, iptal, ekran değişti)."""
        self._basildi = False
        if self._olay is not None:
            try:
                self._olay.cancel()
            except Exception:  # noqa: BLE001
                pass
            self._olay = None

    def iptal(self):
        """Dokunma sistemi tarafından iptal edildi (ör. ScrollView aldı)."""
        self.durdur()
