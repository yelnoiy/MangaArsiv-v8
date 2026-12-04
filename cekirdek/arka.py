"""Arka plan işleri: ağ/disk işleri ana iş parçacığı dışında, sonuç arayüzde.

* `arka()` — tek iş: iş parçacığında çalıştır, sonucu `Clock` ile ana iş
  parçacığına ver. Ekranlar kapanmışsa geri çağrı çalıştırılmaz (`iptal`).
* `Havuz` — sınırlı eşzamanlı iş (görsel indirme, kapak yükleme).
* Tüm ağ çağrıları `cekirdek.ag` üzerinden gittiği için ek istek sınırı orada.
"""
from __future__ import annotations

import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

from cekirdek import gunluk

try:
    from kivy.clock import Clock
except Exception:  # noqa: BLE001
    Clock = None


def ana_is_parcacigi(islev, *a, **kw):
    if Clock is None:
        islev(*a, **kw)
        return
    Clock.schedule_once(lambda dt: islev(*a, **kw), 0)


class Is:
    """İptal edilebilir arka plan işi."""

    def __init__(self):
        self._iptal = threading.Event()

    def iptal(self):
        self._iptal.set()

    @property
    def iptal_mi(self) -> bool:
        return self._iptal.is_set()


def arka(islev, bitti=None, hata=None, *, ad: str = "") -> Is:
    is_ = Is()

    def sar():
        try:
            sonuc = islev()
        except Exception as e:  # noqa: BLE001
            gunluk.hata(f"arka plan: {ad or getattr(islev, '__name__', '?')}",
                        e, istisna=False)
            if hata and not is_.iptal_mi:
                ana_is_parcacigi(hata, e)
            return
        if bitti and not is_.iptal_mi:
            ana_is_parcacigi(bitti, sonuc)

    t = threading.Thread(target=sar, daemon=True, name=f"arka-{ad or 'is'}")
    t.start()
    return is_


def arka_yigin(islevler, bitti=None, hata=None, ad: str = "") -> Is:
    """Bir liste işi sırayla çalıştır; hepsi bitince `bitti(sonuclar)`."""
    is_ = Is()

    def sar():
        sonuclar = []
        try:
            for f in islevler:
                if is_.iptal_mi:
                    return
                sonuclar.append(f())
        except Exception as e:  # noqa: BLE001
            gunluk.hata(f"arka plan yığın: {ad}", e, istisna=False)
            if hata:
                ana_is_parcacigi(hata, e)
            return
        if bitti and not is_.iptal_mi:
            ana_is_parcacigi(bitti, sonuclar)

    threading.Thread(target=sar, daemon=True, name=f"yigin-{ad or 'is'}").start()
    return is_


class Havuz:
    """Sınırlı eşzamanlı iş havuzu (görsel yükleme)."""

    def __init__(self, isci: int = 4):
        self._havuz = ThreadPoolExecutor(max_workers=max(1, isci),
                                         thread_name_prefix="havuz")

    def kos(self, islev, *a, bitti=None, hata=None):
        def sar():
            try:
                sonuc = islev(*a)
            except Exception as e:  # noqa: BLE001
                gunluk.uyari("havuz işi", type(e).__name__, str(e)[:120])
                if hata:
                    ana_is_parcacigi(hata, e)
                return
            if bitti:
                ana_is_parcacigi(bitti, sonuc)

        self._havuz.submit(sar)

    def kapat(self):
        self._havuz.shutdown(wait=False, cancel_futures=True)
