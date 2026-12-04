"""Ayarlar: şema, varsayılanlar, doğrulama ve kalıcı depolama.

Tüm ayarlar tek bir JSON dosyasında (kullanıcı veri klasöründe) tutulur ve
atomik olarak yazılır (önce .tmp dosyasına yaz, fsync, sonra os.replace).
Bozuk dosya okunursa .bozuk yedeği alınır ve varsayılanlar kullanılır; böylece
bir yarım yazma yüzünden uygulama asla açılamaz hale gelmez.
"""
from __future__ import annotations

import json
import os
import threading

from cekirdek import depo

KILIT = threading.RLock()

VARSAYILAN = {
    # görünüm
    "tema": "gece",                 # gece | gece_mavi | kagit | gunduz | amoled | sistem
    "vurgu": "indigo",
    "yazi_olcek": 1.0,              # 0.85 - 1.5
    "animasyon": "sistem",          # sistem | acik | kapali
    "gezinme": "otomatik",          # otomatik | alt | ray
    # kaynak
    "kaynak": "mangtto",
    "kaynak_sirasi": ["mangtto"],
    # okuyucu
    "okuma_modu": "webtoon",        # webtoon | sayfa | cift
    "okuma_yonu": "soldan",         # soldan (manga, sağdan sola) | sagdan
    "zoom_oranlari": {},            # seri slug -> 0.5..3.0
    "zoom_varsayilan": 1.0,
    "parlaklik": 1.0,               # 0.2 - 1.0
    "sari_filtre": 0.0,             # 0 - 1
    "ekran_acik": True,
    "tam_ekran": True,
    "tembel": True,
    "on_yukleme": 3,                # 0-5 sonraki sayfa
    "tile_esik": 4096,
    "bellek_tavan_mb": 220,
    "dokunma_sol": "geri",          # geri | ileri | menu | yok
    "dokunma_orta": "menu",
    "dokunma_sag": "ileri",
    "ses_tuslari": True,
    "otomatik_sonraki": True,
    # kütüphane / bildirim
    "yeni_bolum_kontrol": True,
    "bildirim": True,
    "arka_plan_kontrol_saat": 12,   # 0 = kapalı
    # indirme
    "paralel": 6,
    "okunan_sil": False,
    "depolama_uyari_mb": 500,
    # güvenlik
    "kilit": "kapali",              # kapali | pin | biyometri
    "gizle_son_uygulama": False,
    # güncelleme
    "guncelleme_kontrol": True,
    # eşitleme (isteğe bağlı; tamamen yerel)
    "esitleme": False,
    # arama
    "arama_gecmisi": [],
    "liste_gorunum": "izgara",
    "ilk_kurulum": True,
}

SINIRLAR = {
    "yazi_olcek": (0.85, 1.5),
    "parlaklik": (0.2, 1.0),
    "sari_filtre": (0.0, 1.0),
    "on_yukleme": (0, 5),
    "bellek_tavan_mb": (96, 512),
    "paralel": (1, 8),
    "depolama_uyari_mb": (100, 5000),
    "arka_plan_kontrol_saat": (0, 168),
    "tile_esik": (1024, 8192),
}

SECENEKLER = {
    "tema": ("gece", "gece_mavi", "kagit", "gunduz", "amoled", "sistem"),
    "animasyon": ("sistem", "acik", "kapali"),
    "gezinme": ("otomatik", "alt", "ray"),
    "okuma_modu": ("webtoon", "sayfa", "cift"),
    "okuma_yonu": ("soldan", "sagdan"),
    "dokunma_sol": ("geri", "ileri", "menu", "yok"),
    "dokunma_orta": ("geri", "ileri", "menu", "yok"),
    "dokunma_sag": ("geri", "ileri", "menu", "yok"),
    "kilit": ("kapali", "pin", "biyometri"),
    "liste_gorunum": ("izgara", "liste"),
}

_yol = None
_bellek: dict = {}


def yol() -> str:
    global _yol
    if _yol is None:
        _yol = os.path.join(depo.veri_dizin(), "ayarlar.json")
    return _yol


def _dogrula(d: dict) -> dict:
    """Bilinmeyen anahtarları at, tipleri ve sınırları zorla."""
    temiz = {}
    for k, v in (d or {}).items():
        if k not in VARSAYILAN:
            continue
        if k in SECENEKLER:
            if v not in SECENEKLER[k]:
                continue
        if k in SINIRLAR:
            try:
                v = type(VARSAYILAN[k])(v)
            except (TypeError, ValueError):
                continue
            a, b = SINIRLAR[k]
            v = max(a, min(b, v))
        if k == "zoom_oranlari":
            try:
                v = {str(s): max(0.5, min(3.0, float(z))) for s, z in dict(v).items()}
            except (TypeError, ValueError):
                continue
        if k == "arama_gecmisi":
            v = [str(x)[:120] for x in list(v)[:20] if str(x).strip()]
        if isinstance(VARSAYILAN[k], bool) and not isinstance(v, bool):
            continue
        if isinstance(VARSAYILAN[k], list) and not isinstance(v, list):
            continue
        temiz[k] = v
    return temiz


def oku() -> dict:
    with KILIT:
        if _bellek:
            return dict(_bellek)
        ham = {}
        try:
            with open(yol(), "r", encoding="utf-8") as f:
                ham = json.load(f)
            if not isinstance(ham, dict):
                ham = {}
        except FileNotFoundError:
            ham = {}
        except (OSError, ValueError):
            # bozuk dosya: kenara al, varsayılanla devam et
            try:
                os.replace(yol(), yol() + ".bozuk")
            except OSError:
                pass
            ham = {}
        birlesik = dict(VARSAYILAN)
        birlesik.update(_dogrula(ham))
        # ilk kurulum bayrağı kalıcı olmalı: dosyada yoksa varsayılan True gelir
        if "ilk_kurulum" in ham:
            birlesik["ilk_kurulum"] = bool(ham["ilk_kurulum"])
        _bellek.clear()
        _bellek.update(birlesik)
        return dict(_bellek)


def al(anahtar, varsayilan=None):
    return oku().get(anahtar, VARSAYILAN.get(anahtar, varsayilan))


def yaz(**degisiklikler) -> dict:
    """Verilen anahtarları güncelle ve diske yaz (atomik)."""
    with KILIT:
        d = oku()
        d.update(_dogrula(degisiklikler))
        _bellek.clear()
        _bellek.update(d)
        _diske(d)
        return dict(d)


def yaz_ham(d: dict) -> dict:
    with KILIT:
        birlesik = dict(VARSAYILAN)
        birlesik.update(_dogrula(d))
        _bellek.clear()
        _bellek.update(birlesik)
        _diske(birlesik)
        return dict(birlesik)


def _diske(d: dict):
    depo.atomik_yaz(yol(), json.dumps(d, ensure_ascii=False, indent=1))


def sifirla() -> dict:
    with KILIT:
        _bellek.clear()
        _bellek.update(dict(VARSAYILAN))
        _diske(dict(VARSAYILAN))
        return dict(VARSAYILAN)


def arama_gecmisine_ekle(q: str) -> list:
    q = (q or "").strip()
    if not q:
        return al("arama_gecmisi")
    liste = [x for x in al("arama_gecmisi") if x.lower() != q.lower()]
    liste.insert(0, q)
    return yaz(arama_gecmisi=liste[:20])["arama_gecmisi"]


def arama_gecmisi_temizle() -> list:
    return yaz(arama_gecmisi=[])["arama_gecmisi"]


def zoom_al(slug: str) -> float:
    if slug:
        v = al("zoom_oranlari").get(slug)
        if v:
            return float(v)
    return float(al("zoom_varsayilan") or 1.0)


def zoom_yaz(slug: str, oran: float):
    if not slug:
        return
    d = dict(al("zoom_oranlari"))
    d[slug] = round(max(0.5, min(3.0, float(oran))), 3)
    if len(d) > 300:
        for k in list(d)[:80]:
            d.pop(k, None)
    yaz(zoom_oranlari=d)
