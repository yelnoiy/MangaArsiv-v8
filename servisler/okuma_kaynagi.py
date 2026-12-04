"""Okuyucu veri kaynakları: yerel (CBZ/ZIP/klasör/SAF) ve çevrimiçi (CDN).

Her ikisi de aynı sözleşmeyi sunar:
    hazirla() -> None            (sayfa listesini kurar; hata → KaynakHatasi)
    sayfa(i) -> bytes            (i. sayfanın görsel baytları)
    on_yukle(i)                  (arka planda indir; dönüş: yok)
    topla()                      (kaynakları kapat)
    toplam: int

Güvenlik:
* ZIP okumada zip-slip koruması (mutlak yol / `..` reddedilir).
* Doğal sıralama: `2.webp` < `10.webp`.
* SAF (content://) URI'leri yerel yola çevrilir; dosya kopyalanmaz, okunur.
"""
from __future__ import annotations

import io
import os
import re
import threading
import zipfile

from cekirdek import ag, depo, gunluk
from kaynaklar.taban import KaynakHatasi

GORSEL_UZANTI = (".webp", ".jpg", ".jpeg", ".png", ".avif", ".gif", ".bmp")


def dogal_anahtar(ad: str):
    return [int(p) if p.isdigit() else p.lower()
            for p in re.split(r"(\d+)", os.path.basename(ad))]


def _saf_yol(uri: str) -> str:
    """content:// URI'sini yerel yola çevir (pyjnius; başarısızsa aynen döner)."""
    if not uri.startswith("content://"):
        return uri
    try:
        from jnius import autoclass  # type: ignore
        Uri = autoclass("android.net.Uri")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        resolver = PythonActivity.mActivity.getContentResolver()
        # _data sütunu çoğu sağlayıcıda yolu verir
        imlec = resolver.query(Uri.parse(uri), None, None, None, None)
        if imlec is not None:
            try:
                if imlec.moveToFirst():
                    idx = imlec.getColumnIndex("_data")
                    if idx >= 0:
                        return imlec.getString(idx) or uri
            finally:
                imlec.close()
    except Exception:  # noqa: BLE001
        pass
    return uri


class YerelKaynak:
    """CBZ/ZIP, klasör ya da tek görsel dosyası."""

    def __init__(self, yol: str, ad: str = ""):
        self.yol = _saf_yol(yol)
        self.ad = ad or os.path.basename(self.yol)
        self.adlar: list[str] = []
        self.toplam = 0
        self._zip = None
        self._kilit = threading.RLock()

    def hazirla(self):
        yol = self.yol
        if not os.path.exists(yol):
            raise KaynakHatasi("Dosya bulunamadı")
        if os.path.isdir(yol):
            self.adlar = sorted(
                (a for a in os.listdir(yol) if a.lower().endswith(GORSEL_UZANTI)),
                key=dogal_anahtar)
        elif yol.lower().endswith((".cbz", ".zip")):
            try:
                self._zip = zipfile.ZipFile(yol)
            except (zipfile.BadZipFile, OSError):
                raise KaynakHatasi("Arşiv açılamadı (bozuk olabilir)")
            guvenli = []
            for ad in self._zip.namelist():
                if not ad.lower().endswith(GORSEL_UZANTI):
                    continue
                temiz = depo.zip_guvenli_ad(ad)
                if temiz is None:
                    gunluk.uyari("zip-slip engellendi", ad[:80])
                    continue
                if ad.endswith("/"):
                    continue
                guvenli.append(ad)
            self.adlar = sorted(guvenli, key=dogal_anahtar)
        elif yol.lower().endswith(GORSEL_UZANTI):
            self.adlar = [os.path.basename(yol)]
        else:
            raise KaynakHatasi("Desteklenmeyen dosya türü")
        self.toplam = len(self.adlar)
        if not self.toplam:
            raise KaynakHatasi("Arşivde görsel yok")

    def sayfa(self, i: int) -> bytes:
        with self._kilit:
            if i < 0 or i >= self.toplam:
                raise KaynakHatasi("Sayfa aralığı dışında")
            if self._zip is not None:
                try:
                    return self._zip.read(self.adlar[i])
                except (KeyError, OSError, zipfile.BadZipFile):
                    raise KaynakHatasi("Sayfa okunamadı")
            yol = (self.yol if os.path.isfile(self.yol)
                   else os.path.join(self.yol, self.adlar[i]))
            try:
                with open(yol, "rb") as f:
                    return f.read()
            except OSError:
                raise KaynakHatasi("Sayfa okunamadı")

    def on_yukle(self, i: int):
        pass

    def topla(self):
        with self._kilit:
            if self._zip is not None:
                try:
                    self._zip.close()
                except Exception:  # noqa: BLE001
                    pass
                self._zip = None


class CevrimiciKaynak:
    """Sayfalar CDN'den: bellek+disk önbelleği, ön yükleme, eşzamanlı sınır."""

    def __init__(self, slug: str, bolum: float, urls: list[str]):
        self.slug = slug
        self.bolum = bolum
        self.urls = list(urls)
        self.toplam = len(self.urls)
        self._kilit = threading.RLock()
        self._indirilen: dict[int, bytes] = {}
        self._bekleyen: set[int] = set()

    def hazirla(self):
        if not self.urls:
            raise KaynakHatasi("Bu bölümde sayfa yok")

    def sayfa(self, i: int) -> bytes:
        with self._kilit:
            if i in self._indirilen:
                return self._indirilen[i]
        if i < 0 or i >= self.toplam:
            raise KaynakHatasi("Sayfa aralığı dışında")
        veri = ag.gorsel(self.urls[i])
        with self._kilit:
            self._indirilen[i] = veri
            if len(self._indirilen) > 6:
                for k in list(self._indirilen)[:3]:
                    self._indirilen.pop(k, None)
        return veri

    def on_yukle(self, i: int):
        if i < 0 or i >= self.toplam:
            return
        with self._kilit:
            if i in self._indirilen or i in self._bekleyen:
                return
            self._bekleyen.add(i)
        url = self.urls[i]

        def is_():
            try:
                ag.gorsel(url)
            except ag.AgHatasi:
                pass
            finally:
                with self._kilit:
                    self._bekleyen.discard(i)

        from cekirdek import arka
        arka.arka(is_, ad="on-yukleme")

    def topla(self):
        with self._kilit:
            self._indirilen.clear()


class BellekKaynak:
    """Test ve paylaşım için: bellekteki görsel baytları."""

    def __init__(self, sayfalar: list[bytes]):
        self.sayfalar = list(sayfalar)
        self.toplam = len(self.sayfalar)

    def hazirla(self):
        if not self.toplam:
            raise KaynakHatasi("Sayfa yok")

    def sayfa(self, i: int) -> bytes:
        return self.sayfalar[i]

    def on_yukle(self, i: int):
        pass

    def topla(self):
        pass


def kaynak_sec(*, slug: str = "", bolum: float = 0, urls: list[str] | None = None,
               yol: str | None = None):
    """Uygun kaynağı kur (yerel varsa önce o)."""
    if yol:
        return YerelKaynak(yol)
    if urls:
        return CevrimiciKaynak(slug, bolum, urls)
    raise KaynakHatasi("Okunacak kaynak yok")
