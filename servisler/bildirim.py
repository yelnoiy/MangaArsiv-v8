"""Yeni bölüm denetimi + bildirim.

* Kontrol açılışta ve istenirse elle yapılır; ağ trafiği düşük tutulur.
* Sonuç `kutuphane.yeni_bolum` alanına yazılır → Kütüphane'de rozet çıkar.
* Bildirim: pyjnius NotificationManager (kanal `yeni_bolum`); izin yoksa
  sessizce atlanır, uygulama içi bildirim gösterilir.
"""
from __future__ import annotations

import time

from cekirdek import android, ayar, gunluk, veri, veritabani as db

ARALIK = 6 * 3600          # aynı seriyi en fazla 6 saatte bir denetle


def _zaman_uygun(slug: str) -> bool:
    k = db.kutuphane_al(slug) or {}
    son = float(k.get("son_kontrol") or 0)
    return (time.time() - son) > ARALIK


def denetle(zorla: bool = False, ilerleme=None) -> dict:
    """Kütüphanedeki serilerde yeni bölüm ara.

    Dönen: {"yeni": [...], "denenen": n, "hata": n}
    """
    sonuc = {"yeni": [], "denenen": 0, "hata": 0}
    if not ayar.al("yeni_bolum_kontrol") and not zorla:
        return sonuc
    kayitlar = db.kutuphane_liste("guncelleme")
    for i, k in enumerate(kayitlar):
        slug = k.get("slug")
        if not slug:
            continue
        if not zorla and not _zaman_uygun(slug):
            continue
        if ilerleme:
            try:
                ilerleme(i + 1, len(kayitlar), k.get("ad") or slug)
            except Exception:  # noqa: BLE001
                pass
        sonuc["denenen"] += 1
        try:
            r = veri.yeni_bolum_kontrol(slug, k.get("kaynak") or "mangtto")
        except Exception as e:  # noqa: BLE001
            sonuc["hata"] += 1
            gunluk.uyari("yeni bölüm kontrolü", slug, e)
            continue
        db.kutuphane_guncelle(slug, son_kontrol=time.time())
        if r.get("yeni"):
            sonuc["yeni"].append({"slug": slug, "ad": k.get("ad") or slug,
                                  "bolum": r.get("son_bolum"), "adet": r.get("adet")})
    if sonuc["yeni"] and ayar.al("bildirim"):
        bildir(sonuc["yeni"])
    return sonuc


def bildir(yeniler: list[dict]) -> bool:
    if not yeniler:
        return False
    adet = len(yeniler)
    if adet == 1:
        baslik = "Yeni bölüm"
        metin = f"{yeniler[0]['ad']} · Bölüm {yeniler[0]['bolum']:g}"
    else:
        baslik = f"{adet} seride yeni bölüm"
        metin = ", ".join(y["ad"] for y in yeniler[:3])
        if adet > 3:
            metin += f" ve {adet - 3} tane daha"
    return android.bildirim(baslik, metin, id_=11)


def ozet() -> str:
    """Ayarlar ekranı için tek satır durum."""
    yeniler = [k for k in db.kutuphane_liste() if k.get("yeni_bolum")]
    if not yeniler:
        return "Yeni bölüm yok"
    return f"{len(yeniler)} seride yeni bölüm var"
