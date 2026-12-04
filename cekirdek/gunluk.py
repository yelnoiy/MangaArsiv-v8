"""Hata günlüğü: bellek içi halka tampon + diske döner dosya.

* `kaydet()` her yerden çağrılabilir (ağ, arayüz, iş parçacıkları) — kilitlidir.
* Yakalanmamış istisnalar `kur()` ile sys.excepthook'a bağlanır; çökme öncesi
  günlük diske yazılır.
* Ayarlar > Tanılama ekranı `metin()` ile günlüğü kopyalanabilir/paylaşılabilir
  biçimde alır. Kullanıcıya gösterilen hata mesajları iç ayrıntı (yol, yığın)
  içermez; ayrıntı yalnızca bu günlükte durur.
"""
from __future__ import annotations

import os
import sys
import threading
import time
import traceback

from cekirdek import depo

KILIT = threading.RLock()
TAMPON: list[dict] = []
SINIR = 500
DOSYA_SINIR = 512 * 1024     # 512 KB'tan sonra .1'e döner
_yol = None


def dosya() -> str:
    global _yol
    if _yol is None:
        _yol = os.path.join(depo.veri_dizin(), "gunluk.log")
    return _yol


def kaydet(mesaj: str, tur: str = "bilgi", *ek: object, istisna: bool = False):
    satir = {"t": time.time(), "tur": tur, "mesaj": str(mesaj)[:2000]}
    if ek:
        satir["ek"] = " | ".join(str(x)[:300] for x in ek)
    if istisna:
        satir["iz"] = traceback.format_exc()[-4000:]
    with KILIT:
        TAMPON.append(satir)
        if len(TAMPON) > SINIR:
            del TAMPON[: len(TAMPON) - SINIR]
        try:
            _doner_yaz(satir)
        except OSError:
            pass


def _doner_yaz(satir: dict):
    yol = dosya()
    try:
        if os.path.exists(yol) and os.path.getsize(yol) > DOSYA_SINIR:
            os.replace(yol, yol + ".1")
    except OSError:
        pass
    zaman = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(satir["t"]))
    metin = f"{zaman} [{satir['tur']}] {satir['mesaj']}"
    if satir.get("ek"):
        metin += f" · {satir['ek']}"
    if satir.get("iz"):
        metin += "\n" + satir["iz"]
    with open(yol, "a", encoding="utf-8") as f:
        f.write(metin + "\n")


def bilgi(mesaj: str, *ek):
    kaydet(mesaj, "bilgi", *ek)


def uyari(mesaj: str, *ek):
    kaydet(mesaj, "uyari", *ek)


def hata(mesaj: str, *ek, istisna: bool = True):
    kaydet(mesaj, "hata", *ek, istisna=istisna)


def liste(son: int = 300, tur: str | None = None) -> list[dict]:
    with KILIT:
        d = list(TAMPON)
    if tur:
        d = [x for x in d if x["tur"] == tur]
    return d[-son:]


def metin(son: int = 300) -> str:
    """Kopyalanabilir/paylaşılabilir düz metin."""
    satirlar = []
    for s in liste(son):
        zaman = time.strftime("%d.%m %H:%M:%S", time.localtime(s["t"]))
        parca = f"{zaman} [{s['tur']}] {s['mesaj']}"
        if s.get("ek"):
            parca += f" · {s['ek']}"
        if s.get("iz"):
            parca += "\n" + s["iz"]
        satirlar.append(parca)
    baslik = f"Manga Arşiv tanılama · {time.strftime('%Y-%m-%d %H:%M')}"
    return baslik + "\n" + ("\n".join(satirlar) if satirlar else "Kayıt yok.")


def temizle():
    with KILIT:
        TAMPON.clear()
        for p in (dosya(), dosya() + ".1"):
            try:
                os.remove(p)
            except OSError:
                pass


def kur():
    """Yakalanmamış istisnaları günlüğe yaz, sonra eski davranışa devam et."""
    eski = sys.excepthook

    def kanca(tip, deger, iz):
        try:
            kaydet(f"Yakalanmamış: {tip.__name__}: {deger}", "cokme",
                   istisna=False)
            with KILIT:
                satir = TAMPON[-1]
            satir["iz"] = "".join(traceback.format_exception(tip, deger, iz))[-4000:]
            _doner_yaz(satir)
        except Exception:  # noqa: BLE001
            pass
        eski(tip, deger, iz)

    sys.excepthook = kanca
    # Kivy arka plan iş parçacıkları için de
    try:
        threading.excepthook = lambda a: kaydet(
            f"İş parçacığı hatası: {a.exc_type.__name__}: {a.exc_value}", "cokme",
            istisna=False)
    except Exception:  # noqa: BLE001
        pass
