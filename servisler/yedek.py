"""Yedekleme ve geri yükleme: kütüphane + geçmiş + ayarlar tek JSON dosyasında.

* Dışa aktarma: `user_data_dir/yedek/manga-arsiv-yedek-YYYYMMDD-HHMM.json`
  üretilir, sonra Android paylaş/kaydet penceresi açılır.
* İçe aktarma: SAF dosya seçici → şema doğrulaması → birleştir ya da değiştir.
* Cihazlar arası eşitleme (isteğe bağlı, varsayılan KAPALI) aynı dosyayı
  kullanır; bulut sunucusu yoktur, kullanıcı dosyayı kendi taşır.
"""
from __future__ import annotations

import json
import os
import time

from cekirdek import android, ayar, depo, gunluk, veritabani as db

SURUM = 1


def yedek_dizini() -> str:
    return depo.alt("yedek")


def dosya_adi() -> str:
    return "manga-arsiv-yedek-" + time.strftime("%Y%m%d-%H%M") + ".json"


def disa_aktar(yol: str | None = None) -> str:
    """Tüm kullanıcı verisini JSON'a yaz; dosya yolunu döndür."""
    d = {
        "uygulama": "Manga Arşiv",
        "surum": SURUM,
        "zaman": time.time(),
        "ayarlar": {k: v for k, v in ayar.oku().items() if k != "ilk_kurulum"},
        "veri": db.tum_veri(),
    }
    hedef = yol or os.path.join(yedek_dizini(), dosya_adi())
    depo.atomik_yaz(hedef, json.dumps(d, ensure_ascii=False, indent=1))
    gunluk.bilgi("yedek alındı", os.path.basename(hedef))
    return hedef


def paylas(yol: str) -> bool:
    return android.paylas(yol, "application/json")


def dogrula(yol: str) -> dict:
    with open(yol, "r", encoding="utf-8") as f:
        d = json.load(f)
    if not isinstance(d, dict) or "veri" not in d:
        raise ValueError("Bu dosya bir Manga Arşiv yedeği değil")
    if int(d.get("surum") or 0) > SURUM:
        raise ValueError("Yedek daha yeni bir sürümden; uygulamayı güncelleyin")
    return d


def ice_aktar(yol: str, birlestir: bool = True) -> dict:
    d = dogrula(yol)
    db.veri_yukle(d.get("veri") or {}, birlestir=birlestir)
    if birlestir and isinstance(d.get("ayarlar"), dict):
        ayar.yaz(**{k: v for k, v in d["ayarlar"].items()
                    if k in ayar.VARSAYILAN and k not in ("ilk_kurulum",)})
    gunluk.bilgi("yedek geri yüklendi", os.path.basename(yol),
                 "birleştir" if birlestir else "değiştir")
    return {"kutuphane": len((d.get("veri") or {}).get("kutuphane") or []),
            "gecmis": len((d.get("veri") or {}).get("gecmis") or [])}


def esitleme_dosyasi() -> str | None:
    """Ayar açıksa en son yedeğin yolunu ver (cihazlar arası taşıma için)."""
    if not ayar.al("esitleme"):
        return None
    try:
        dosyalar = sorted((os.path.join(yedek_dizini(), f)
                           for f in os.listdir(yedek_dizini())
                           if f.endswith(".json")), key=os.path.getmtime)
        return dosyalar[-1] if dosyalar else None
    except OSError:
        return None
