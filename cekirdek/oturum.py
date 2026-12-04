"""Oturum: gezinme yığınları, ekran durumları, son arama, son okuma konumu.

Kalıcılık iki katmanlı:
* `durum.json` — küçük, sık yazılan: aktif sekme, yığınlar, son arama metni,
  okuyucu konumu, kaydırma oranları. Yazma 1.5 saniye debounce'lu, atomik.
* Veritabanı — kütüphane, geçmiş, konum (bkz. cekirdek/veritabani.py).

`on_pause` / `on_stop` / ekran döndürme anında `hemen_yaz()` çağrılır; böylece
sistem uygulamayı öldürse bile kullanıcı kaldığı yerde bulur.
"""
from __future__ import annotations

import json
import os
import threading
import time

from cekirdek import ayar, depo, gezinme, gunluk

KILIT = threading.RLock()
_durum: dict = {}
_yol = None
_zamanlayici = None
SURUM = 2


def dosya() -> str:
    global _yol
    if _yol is None:
        _yol = os.path.join(depo.veri_dizin(), "durum.json")
    return _yol


VARSAYILAN = {
    "surum": SURUM,
    "aktif_sekme": "kesfet",
    "yiginlar": {},
    "son_arama": "",
    "arama_kaydirma": 0.0,
    "kaydirma": {},            # ekran anahtarı -> 0..1
    "filtre": {},              # ekran anahtarı -> {"sirala":..., "kategori":...}
    "aktif_sekme": "kesfet",   # gezinme: açık sekme
    "yiginlar": {},            # gezinme: sekme -> {"oge":[...],"arguman":[...]}
    "son_seri": "",            # {"slug","ad","kaynak"}
    "son_okuma": {},           # {"slug","bolum","sayfa","mod"}
    "okuyucu": {},
    "kaynak": "mangtto",
    "sekme_ilk": False,
}


def _oku_disk() -> dict:
    d = depo.json_oku(dosya(), None)
    if not isinstance(d, dict):
        return {}
    # çok eski sürüm: yalnızca tanıdık anahtarları al
    return {k: v for k, v in d.items() if k in VARSAYILAN}


def baslat():
    """Uygulama açılışında bir kez: durumu diskten yükle."""
    with KILIT:
        if _durum:
            return _durum
        d = dict(VARSAYILAN)
        d.update(_oku_disk())
        d["surum"] = SURUM
        _durum.clear()
        _durum.update(d)
    return _durum


def al(anahtar: str, varsayilan=None):
    with KILIT:
        if not _durum:
            baslat()
        return _durum.get(anahtar, VARSAYILAN.get(anahtar, varsayilan))


def yaz(**degisiklikler):
    with KILIT:
        if not _durum:
            baslat()
        _durum.update(degisiklikler)
    _gecikmeli_yaz()


def yaz_yol(*yol, deger=None):
    """`yaz_yol("kaydirma", "seri:one-punch-man", deger=0.42)` gibi iç içe yazma."""
    with KILIT:
        if not _durum:
            baslat()
        d = _durum
        for p in yol[:-1]:
            if not isinstance(d.get(p), dict):
                d[p] = {}
            d = d[p]
        d[yol[-1]] = deger
    _gecikmeli_yaz()


def oku_yol(*yol, varsayilan=None):
    with KILIT:
        if not _durum:
            baslat()
        d = _durum
        for p in yol:
            if not isinstance(d, dict) or p not in d:
                return varsayilan
            d = d[p]
        return d


# ------------------------------------------------------------------ yazma
def _gecikmeli_yaz(gecikme: float = 1.5):
    global _zamanlayici
    try:
        from kivy.clock import Clock
    except Exception:  # noqa: BLE001
        hemen_yaz()
        return
    if _zamanlayici is not None:
        try:
            _zamanlayici.cancel()
        except Exception:  # noqa: BLE001
            pass
    _zamanlayici = Clock.schedule_once(lambda dt: hemen_yaz(), gecikme)


def hemen_yaz():
    global _zamanlayici
    _zamanlayici = None
    with KILIT:
        if not _durum:
            return
        d = dict(_durum)
    d["surum"] = SURUM
    try:
        depo.atomik_yaz(dosya(), json.dumps(d, ensure_ascii=False))
    except OSError as e:
        gunluk.uyari("durum yazılamadı", e)


# ------------------------------------------------------------------ gezinme köprüsü
def gezinmeden_al(g: gezinme.Gezgin):
    d = g.sozluk()
    yaz(aktif_sekme=d["aktif"], yiginlar=d["yiginler"])


def gezinmeye_ver(g: gezinme.Gezgin):
    g.yukle({"aktif": al("aktif_sekme"), "yiginlar": al("yiginlar") or {}})


# ------------------------------------------------------------------ kısayollar
def son_arama(q: str | None = None):
    if q is None:
        return al("son_arama") or ""
    yaz(son_arama=q[:120])


def kaydirma(anahtar: str, oran: float | None = None):
    if oran is None:
        return float((al("kaydirma") or {}).get(anahtar) or 0.0)
    yaz_yol("kaydirma", anahtar, deger=round(max(0.0, min(1.0, float(oran))), 4))


def filtre(anahtar: str, deger: dict | None = None):
    if deger is None:
        return dict((al("filtre") or {}).get(anahtar) or {})
    yaz_yol("filtre", anahtar, deger=dict(deger))


def son_seri(slug: str | None = None, ad: str = "", kaynak: str = ""):
    if slug is None:
        return al("son_seri") or {}
    yaz(son_seri={"slug": slug, "ad": ad, "kaynak": kaynak or ayar.al("kaynak")})


def son_okuma(d: dict | None = None):
    if d is None:
        return al("son_okuma") or {}
    yaz(son_okuma=dict(d))


def okuyucu_durumu(d: dict | None = None):
    if d is None:
        return al("okuyucu") or {}
    yaz(okuyucu=dict(d))


def sifirla():
    with KILIT:
        _durum.clear()
        _durum.update(dict(VARSAYILAN))
    hemen_yaz()


def yas() -> float:
    """Durum dosyasının yaşı (saniye) — bayat veri kararı için."""
    try:
        return time.time() - os.path.getmtime(dosya())
    except OSError:
        return 1e9
