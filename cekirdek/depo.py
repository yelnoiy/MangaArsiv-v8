"""Depolama yardımcıları: klasörler, atomik yazma, boyut/boş alan, güvenli adlar.

Android'de yazılabilir tek yer uygulamanın kendi veri klasörüdür
(`user_data_dir`); tüm ayar, veritabanı, kapak ve bölüm dosyaları oradan geçer.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unicodedata

_VERI = None
_ISLETIM = None


# ------------------------------------------------------------------ klasörler
def isletim_sistemi() -> str:
    global _ISLETIM
    if _ISLETIM is None:
        try:
            from kivy.utils import platform
            _ISLETIM = platform
        except Exception:  # noqa: BLE001
            _ISLETIM = "win" if os.name == "nt" else "linux"
    return _ISLETIM


def android_mi() -> bool:
    return isletim_sistemi() == "android"


def veri_dizin() -> str:
    """Uygulamanın özel veri klasörü (ayarlar, db, önbellek, indirilenler)."""
    global _VERI
    if _VERI:
        return _VERI
    if android_mi():
        try:
            from android.storage import app_storage_path  # type: ignore
            _VERI = app_storage_path()
        except Exception:  # noqa: BLE001
            _VERI = os.environ.get("ANDROID_PRIVATE") or os.path.expanduser("~")
    else:
        _VERI = os.path.join(os.path.expanduser("~"), ".manga-arsiv")
    olustur(_VERI)
    return _VERI


def alt(*parcalar) -> str:
    y = os.path.join(veri_dizin(), *parcalar)
    olustur(os.path.dirname(y))
    return y


def olustur(yol: str):
    try:
        os.makedirs(yol, exist_ok=True)
    except OSError:
        pass


# ------------------------------------------------------------------ yazma
def atomik_yaz(yol: str, veri, *, ikili: bool = False):
    """Aynı klasöre .tmp yaz, fsync, sonra replace: yarım dosya kalmaz."""
    klasor = os.path.dirname(yol) or "."
    olustur(klasor)
    fd, gecici = tempfile.mkstemp(dir=klasor, prefix=".tmp-", suffix=os.path.basename(yol)[-12:])
    try:
        with os.fdopen(fd, "wb" if ikili else "w",
                       encoding=None if ikili else "utf-8") as f:
            f.write(veri)
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        os.replace(gecici, yol)
    except BaseException:
        try:
            os.unlink(gecici)
        except OSError:
            pass
        raise


def json_oku(yol: str, varsayilan=None):
    try:
        with open(yol, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return varsayilan


def json_yaz(yol: str, veri):
    atomik_yaz(yol, json.dumps(veri, ensure_ascii=False))


# ------------------------------------------------------------------ adlar
_GUVENLI = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def guvenli_ad(ad: str, uzunluk: int = 80) -> str:
    ad = unicodedata.normalize("NFC", str(ad or "")).strip()
    ad = _GUVENLI.sub(" ", ad)
    ad = re.sub(r"\s+", " ", ad).strip(" .")
    if len(ad) > uzunluk:
        ad = ad[:uzunluk].rstrip(" .")
    return ad or "adsiz"


def zip_guvenli_ad(ad: str) -> str | None:
    """zip-slip koruması: mutlak yol ve .. içeren girdileri reddet."""
    ad = str(ad or "").replace("\\", "/")
    if not ad or ad.startswith("/") or re.match(r"^[a-zA-Z]:", ad):
        return None
    parcalar = [p for p in ad.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parcalar):
        return None
    return "/".join(parcalar)


# ------------------------------------------------------------------ boyut
def boyut(yol: str) -> int:
    toplam = 0
    if os.path.isfile(yol):
        try:
            return os.path.getsize(yol)
        except OSError:
            return 0
    for kok, _d, dosyalar in os.walk(yol):
        for d in dosyalar:
            try:
                toplam += os.path.getsize(os.path.join(kok, d))
            except OSError:
                pass
    return toplam


def boyut_metni(n) -> str:
    n = float(n or 0)
    for birim in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or birim == "TB":
            return f"{n:.0f} {birim}" if birim in ("B", "KB") else f"{n:.1f} {birim}"
        n /= 1024
    return f"{n:.1f} TB"


def bos_alan_mb(yol: str | None = None) -> int:
    try:
        return int(shutil.disk_usage(yol or veri_dizin()).free / (1024 * 1024))
    except OSError:
        return -1


def sil(yol: str) -> bool:
    try:
        if os.path.isdir(yol) and not os.path.islink(yol):
            shutil.rmtree(yol, ignore_errors=True)
        elif os.path.exists(yol):
            os.remove(yol)
        return True
    except OSError:
        return False


def temizle_klasor(yol: str, sinir_bayt: int, hedef_bayt: int) -> int:
    """Klasör sınırı aşılırsa en eski dosyaları siler; silinen bayt sayısı."""
    if sinir_bayt <= 0:
        return 0
    dosyalar = []
    for kok, _d, adlar in os.walk(yol):
        for a in adlar:
            p = os.path.join(kok, a)
            try:
                st = os.stat(p)
            except OSError:
                continue
            dosyalar.append((st.st_mtime, st.st_size, p))
    toplam = sum(d[1] for d in dosyalar)
    if toplam <= sinir_bayt:
        return 0
    silinen = 0
    for _t, boy, p in sorted(dosyalar):
        try:
            os.remove(p)
            silinen += boy
        except OSError:
            pass
        if toplam - silinen <= hedef_bayt:
            break
    return silinen
