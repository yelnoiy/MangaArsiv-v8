"""Sayfa görseli: GPU doku sınırına saygılı, parçalı (tile) çizim.

Neden: uzun webtoon görselleri 4096 px'i (bazı cihazlarda 2048) aşınca
`Texture` oluşturulamaz, uygulama OOM ile çöker. Çözüm:

* Görsel diskteki baytlardan Pillow ile **tek seferde** açılır, gerekirse
  `tile_esik` yüksekliğinde parçalara (tile) bölünür ve her parça ayrı bir
  `Texture` olarak tutulur (Kivy `Image` + `texture` ile).
* Parçalar tembel yüklenir: yalnızca görünür olanlar + `on_yukleme` kadar
  komşu yüklenir; ekran dışına çıkanların dokusu serbest bırakılır.
* Toplam doku belleği `bellek_tavan_mb` ile sınırlanır (LRU).

Sınıf tek başına çizim yapar; okuyucu ekranı bunu bir `ScrollView` içine koyar.
"""
from __future__ import annotations

import io
import threading
from collections import OrderedDict

from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.graphics import Color, Rectangle
from kivy.metrics import dp
from kivy.uix.widget import Widget

from cekirdek import ayar, depo, gunluk
from tema.palet import T

try:
    from PIL import Image as PILImage
    PIL = True
except Exception:  # noqa: BLE001
    PIL = False


class DokuHavuzu:
    """(kaynak_kimlik, parça_no) → Texture; LRU + bayt tavanı."""

    def __init__(self):
        self._d: "OrderedDict[tuple, tuple]" = OrderedDict()
        self._bayt = 0
        self._kilit = threading.RLock()
        self.tavan = ayar.al("bellek_tavan_mb") * 1024 * 1024

    def al(self, anahtar):
        with self._kilit:
            v = self._d.get(anahtar)
            if v:
                self._d.move_to_end(anahtar)
                return v[0]
            return None

    def koy(self, anahtar, texture, boyut_bayt: int):
        with self._kilit:
            if anahtar in self._d:
                self._bayt -= self._d[anahtar][1]
                self._d.pop(anahtar, None)
            self._d[anahtar] = (texture, boyut_bayt)
            self._bayt += boyut_bayt
            while self._bayt > self.tavan and len(self._d) > 1:
                _k, (t, b) = self._d.popitem(last=False)
                self._bayt -= b
                try:
                    t.release()
                except Exception:  # noqa: BLE001
                    pass

    def birak(self, anahtar):
        with self._kilit:
            v = self._d.pop(anahtar, None)
            if v:
                self._bayt -= v[1]
                try:
                    v[0].release()
                except Exception:  # noqa: BLE001
                    pass

    def bosalt(self):
        with self._kilit:
            for _k, (t, _b) in list(self._d.items()):
                try:
                    t.release()
                except Exception:  # noqa: BLE001
                    pass
            self._d.clear()
            self._bayt = 0


HAVUZ = DokuHavuzu()


class SayfaGorseli(Widget):
    """Tek sayfa: genişliğe sığdırılmış, gerekiyorsa parçalı.

    `yukle(bytes)`: görseli çöz, ölçüyü hesapla.
    `genislik_ayarla(w)`: zoom/genişlik değişimi (yeniden çözmez, ölçekler).
    """

    def __init__(self, **kw):
        super().__init__(**kw)
        self._boyut = (0, 0)          # orijinal (w, h)
        self._olcek = 1.0
        self._parcalar: list[tuple[int, int, int]] = []   # (üst, yükseklik, anahtar_no)
        self._gosterilen = 0
        self._doku_anahtar = None
        self._kimlik = None
        self._hata = False
        self._gorunur_alan = (0, 0)   # ekranda görünen y (pencere içi)
        self.bind(pos=self._ciz, size=self._ciz)

    # -- yükleme -------------------------------------------------------
    def yukle(self, veri: bytes, kimlik: str = ""):
        self._veri = veri
        self._kimlik = kimlik or str(id(veri))
        self._boyut = (0, 0)
        self._parcalar = []
        self._hata = False
        try:
            self._boyut = self._olcu(veri)
        except Exception as e:  # noqa: BLE001
            gunluk.uyari("sayfa çözülemedi", str(e)[:100])
            self._hata = True
            self._boyut = (800, 1100)
        self._parcalari_planla()

    @staticmethod
    def _olcu(veri: bytes) -> tuple[int, int]:
        if PIL:
            try:
                with PILImage.open(io.BytesIO(veri)) as im:
                    return im.size
            except Exception:  # noqa: BLE001
                pass
        return CoreImage(io.BytesIO(veri)).size

    def _esik(self) -> int:
        return int(ayar.al("tile_esik") or 4096)

    def _parcalari_planla(self):
        w, h = self._boyut
        esik = self._esik()
        self._parcalar = []
        if h <= esik and w <= esik:
            self._parcalar = [(0, h, 0)]
            return
        n = 0
        y = 0
        while y < h:
            pay = min(esik, h - y)
            self._parcalar.append((y, pay, n))
            y += pay
            n += 1

    # -- ölçü ----------------------------------------------------------
    def genislik_ayarla(self, genislik: float):
        w, h = self._boyut
        if not w:
            return
        self._olcek = max(0.05, genislik / float(w))
        self.size = (genislik, h * self._olcek)

    def yukseklik_orani(self) -> float:
        w, h = self._boyut
        return (h / w) if w else 1.4

    def dogal_genislik(self) -> int:
        return self._boyut[0]

    def topla(self):
        if self._doku_anahtar:
            HAVUZ.birak(self._doku_anahtar)
            self._doku_anahtar = None

    # -- çizim ---------------------------------------------------------
    def gorunur_ayarla(self, pencere_y: float, pencere_h: float):
        """Hangi dikey aralık ekranda? (widget koordinatı) — tembel yükleme."""
        self._gorunur_alan = (pencere_y, pencere_h)
        self._ciz()

    def _ciz(self, *_):
        if not self._parcalar or self._boyut[0] == 0:
            self.canvas.clear()
            return
        self.canvas.clear()
        pencere_y, pencere_h = self._gorunur_alan
        on_yukleme = int(ayar.al("on_yukleme") or 2)
        esik = self._esik()
        with self.canvas:
            if self._hata:
                Color(*T.panel3)
                Rectangle(pos=self.pos, size=self.size)
                return
            for sira, (ust, pay, no) in enumerate(self._parcalar):
                y_widget = self.top - (ust + pay) * self._olcek
                gorunur = (y_widget < pencere_y + pencere_h and
                           y_widget + pay * self._olcek > pencere_y)
                if not gorunur:
                    # ekran dışı: dokusu varsa bırak (bellek)
                    HAVUZ.birak((self._kimlik, no))
                    continue
                doku = HAVUZ.al((self._kimlik, no))
                if doku is None:
                    self._parca_yukle_arka(no, ust, pay)
                    doku = HAVUZ.al((self._kimlik, no))
                if doku is None:
                    Color(*T.panel3)
                    Rectangle(pos=(self.x, y_widget),
                              size=(self.width, pay * self._olcek))
                    continue
                Color(1, 1, 1, 1)
                Rectangle(texture=doku, pos=(self.x, y_widget),
                          size=(self.width, pay * self._olcek))

    def _parca_yukle_arka(self, no: int, ust: int, pay: int):
        anahtar = (self._kimlik, no)
        if HAVUZ.al(anahtar) is not None:
            return
        veri = getattr(self, "_veri", None)
        if veri is None:
            return
        kimlik = self._kimlik

        def is_():
            return _parca_uret(veri, ust, pay, kimlik, no)

        def bitti(_t):
            self._ciz()

        from cekirdek import arka
        arka.arka(is_, bitti=bitti, ad="doku")


_uretim_kilidi = threading.Lock()


def _parca_uret(veri: bytes, ust: int, pay: int, kimlik: str, no: int):
    """Tek parçayı kes ve Texture'a çevir (arka planda)."""
    if HAVUZ.al((kimlik, no)) is not None:
        return None
    with _uretim_kilidi:
        if PIL:
            with PILImage.open(io.BytesIO(veri)) as im:
                parca = im.crop((0, ust, im.width, min(im.height, ust + pay)))
                parca = parca.convert("RGBA") if parca.mode not in ("RGB", "RGBA") else parca
                tampon = io.BytesIO()
                parca.save(tampon, format="PNG")
                tampon.seek(0)
                doku = CoreImage(tampon, ext="png", nocache=True).texture
                boyut = parca.width * parca.height * 4
        else:
            img = CoreImage(io.BytesIO(veri))
            doku = img.texture
            boyut = doku.width * doku.height * 4
    HAVUZ.koy((kimlik, no), doku, boyut)
    return doku


def sayfa_verisi_yukle(kaynak, i: int) -> tuple[bytes | None, str]:
    """Kaynaktan i. sayfayı al (arka planda çağrılır)."""
    try:
        return kaynak.sayfa(i), ""
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("sayfa alınamadı", i, str(e)[:100])
        return None, str(e)[:120] or "Sayfa yüklenemedi"
