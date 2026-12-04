"""Kaynak kayıt defteri: `kaynaklar/` altındaki her modülü kendiliğinden bulur.

Yeni kaynak = tek dosya. Dosya içinde `KAYNAK = Sinifin()` satırı olmalı.
Yükleme sırasında bir kaynak bozuksa yalnızca o atlanır, uygulama açılır.
"""
from __future__ import annotations

import importlib
import pkgutil

from cekirdek import gunluk
from kaynaklar.taban import (Bolum, Kaynak, KaynakHatasi, Seri,  # noqa: F401
                             bolum_duz, seri_duz)

KAYITLAR: dict[str, Kaynak] = {}
_SIRALAMA: list[str] = []
_yuklendi = False


def yukle() -> dict[str, Kaynak]:
    global _yuklendi
    if _yuklendi:
        return KAYITLAR
    paket = importlib.import_module("kaynaklar")
    for bilgi in pkgutil.iter_modules(paket.__path__):
        ad = bilgi.name
        if ad.startswith("_") or ad in ("taban", "kayit"):
            continue
        try:
            mod = importlib.import_module(f"kaynaklar.{ad}")
        except Exception as e:  # noqa: BLE001
            gunluk.hata("kaynak yüklenemedi", ad, e, istisna=False)
            continue
        k = getattr(mod, "KAYNAK", None)
        if isinstance(k, Kaynak) and k.anahtar:
            KAYITLAR[k.anahtar] = k
            _SIRALAMA.append(k.anahtar)
    _yuklendi = True
    return KAYITLAR


def hepsi() -> list[Kaynak]:
    yukle()
    return [KAYITLAR[a] for a in _SIRALAMA]


def al(anahtar: str | None = None) -> Kaynak:
    yukle()
    if anahtar and anahtar in KAYITLAR:
        return KAYITLAR[anahtar]
    for k in KAYITLAR.values():
        if k.varsayilan:
            return k
    if not KAYITLAR:
        raise KaynakHatasi("Hiç kaynak yüklenemedi")
    return KAYITLAR[_SIRALAMA[0]]


def anahtarlar() -> list[str]:
    yukle()
    return list(_SIRALAMA)
