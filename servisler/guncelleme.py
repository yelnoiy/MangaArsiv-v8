"""Güncelleme denetimi (GitHub Releases).

Sunucu yok: sürüm numarası GitHub Releases API'sinden okunur. İndirme bağlantısı
kullanıcıya gösterilir; uygulama kendi kendine APK kurmaz (Android izin akışı).
"""
from __future__ import annotations

import json
import re

from cekirdek import ag, ayar, gunluk
from cekirdek.surum import SURUM

DEPO = "yelnoiy/manga-arsiv"
API = f"https://api.github.com/repos/{DEPO}/releases/latest"


def _sayi(s: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", str(s))[:3]) or (0,)


def denetle() -> dict | None:
    """Yeni sürüm varsa {"surum", "notlar", "url", "apk"} döndürür."""
    if not ayar.al("guncelleme_kontrol"):
        return None
    try:
        r = ag.istek(API, ttl=6 * 3600,
                     basliklar={"Accept": "application/vnd.github+json"})
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("güncelleme denetimi", e)
        return None
    try:
        d = json.loads(r)
    except (TypeError, ValueError):
        return None
    etiket = (d.get("tag_name") or "").lstrip("vV")
    if _sayi(etiket) <= _sayi(SURUM):
        return None
    apk = ""
    for a in d.get("assets") or []:
        if str(a.get("name", "")).endswith(".apk"):
            apk = a.get("browser_download_url") or ""
            break
    return {"surum": etiket, "notlar": (d.get("body") or "")[:800],
            "url": d.get("html_url") or "", "apk": apk}


def metin(r: dict | None) -> str:
    if not r:
        return f"Sürüm {SURUM} · güncel"
    return f"Yeni sürüm: {r['surum']} (kurulu: {SURUM})"
