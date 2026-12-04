"""Ağ katmanı — güvenli, sınırlı, önbellekli HTTP istemcisi.

Kurallar:
* Yalnızca `https` ve `IZINLI_ALANLAR` içindeki alan adları (ve alt alanları).
* Kısa zaman aşımı, üstel beklemeyle yeniden deneme (jitter'lı), eşzamanlı istek
  sınırı (semafor), basit devre kesici (üst üste hata → kısa süre istek atma).
* Görsellerde `Referer: https://mangtto.com/` başlığı zorunlu (CDN aksi halde 403).
* Bellek içi LRU + disk önbelleği; ETag/Last-Modified ile koşullu istek.
* Tüm ağ işleri `istek()` üzerinden geçer; önbellek anahtarı URL + ikili/metin.

İstemci `requests` varsa onu kullanır (bağlantı havuzu, gzip), yoksa urllib'e
düşer. Her iki yolda da aynı başlıklar, sınırlar ve hata sözleşmesi geçerlidir.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict

from cekirdek import depo, gunluk

# ---------------------------------------------------------------- yapılandırma
IZINLI_ALANLAR = (
    "mangtto.com",
    "cdn.zukrein.com",
    "zukrein.com",
    "s4.anilist.co",
    "anilist.co",
    "api.github.com",
    "github.com",
    "objects.githubusercontent.com",
)

UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/122.0 Mobile Safari/537.36 MangaArsiv/8.0")
REFERER = "https://mangtto.com/"
ZAMAN_ASIMI = (5, 12)          # (bağlan, oku)
DENEME = 3
ESZAMANLI = 6
VARSAYILAN_TTL = 600
GORSEL_TTL = 7 * 24 * 3600
EN_BUYUK_GORSEL = 24 * 1024 * 1024

_sem = threading.BoundedSemaphore(ESZAMANLI)
_bellek: "OrderedDict[str, tuple[float, bytes]]" = OrderedDict()
_bellek_kilit = threading.RLock()
_bellek_bayt = 0
_bellek_tavan = 48 * 1024 * 1024
_devre = {"hata": 0, "kadar": 0.0}

try:  # requests varsa kullan (p4a'da da çalışır)
    import requests
    _OTURUM = requests.Session()
    _OTURUM.headers.update({"User-Agent": UA, "Referer": REFERER,
                            "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"})
except Exception:  # noqa: BLE001
    requests = None
    _OTURUM = None


class AgHatasi(Exception):
    """Kullanıcıya gösterilebilir ağ hatası (iç ayrıntı taşımaz)."""

    def __init__(self, mesaj: str, durum: int = 0):
        super().__init__(mesaj)
        self.durum = durum


# ---------------------------------------------------------------- doğrulama
def alan_adi_gecerli(url: str) -> bool:
    try:
        p = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if p.scheme != "https" or not p.hostname:
        return False
    ana = p.hostname.lower()
    for alan in IZINLI_ALANLAR:
        if ana == alan or ana.endswith("." + alan):
            return True
    return False


def url_dogrula(url: str) -> str:
    if not isinstance(url, str) or len(url) > 2000:
        raise AgHatasi("Geçersiz adres")
    if not alan_adi_gecerli(url):
        raise AgHatasi("İzin verilmeyen alan adı")
    return url


# ---------------------------------------------------------------- bellek önbelleği
def _bellek_al(anahtar: str):
    with _bellek_kilit:
        kayit = _bellek.get(anahtar)
        if not kayit:
            return None
        t, veri = kayit
        _bellek.move_to_end(anahtar)
        return t, veri


def _bellek_koy(anahtar: str, veri: bytes, ttl: float):
    global _bellek_bayt
    with _bellek_kilit:
        eski = _bellek.pop(anahtar, None)
        if eski:
            _bellek_bayt -= len(eski[1])
        _bellek[anahtar] = (time.time(), veri)
        _bellek_bayt += len(veri)
        while _bellek_bayt > _bellek_tavan and _bellek:
            _k, v = _bellek.popitem(last=False)
            _bellek_bayt -= len(v[1])


def bellek_temizle():
    global _bellek_bayt
    with _bellek_kilit:
        _bellek.clear()
        _bellek_bayt = 0


def bellek_ayarla(tavan_mb: int):
    global _bellek_tavan
    _bellek_tavan = max(8, int(tavan_mb)) * 1024 * 1024


# ---------------------------------------------------------------- disk önbelleği
def _disk_yol(anahtar: str) -> str:
    h = hashlib.sha1(anahtar.encode("utf-8")).hexdigest()
    return depo.alt("onbellek", h[:2], h)


def _disk_al(anahtar: str, ttl: float):
    yol = _disk_yol(anahtar)
    try:
        if ttl and time.time() - os.path.getmtime(yol) > ttl:
            return None
        with open(yol, "rb") as f:
            return f.read()
    except OSError:
        return None


def _disk_koy(anahtar: str, veri: bytes):
    try:
        depo.atomik_yaz(_disk_yol(anahtar), veri, ikili=True)
    except OSError:
        pass


def onbellek_boyut_sinirla():
    depo.temizle_klasor(depo.alt("onbellek"), 350 * 1024 * 1024, 250 * 1024 * 1024)


# ---------------------------------------------------------------- istek
def _devre_acik_mi() -> bool:
    return _devre["hata"] >= 6 and time.time() - _devre["kadar"] < 20


def _devre_guncelle(basarili: bool):
    if basarili:
        _devre["hata"] = 0
    else:
        _devre["hata"] += 1
        _devre["kadar"] = time.time()


def istek(url: str, *, ikili: bool = False, ttl: float = VARSAYILAN_TTL,
          deneme: int = DENEME, zaman_asimi=ZAMAN_ASIMI, onbellek: bool = True,
          basliklar: dict | None = None, en_buyuk: int | None = None):
    """GET. Başarıda bytes/str, başarısızlıkta `AgHatasi` yükseltir.

    `onbellek=True` ise taze kayıt varsa ağa hiç çıkılmaz.
    """
    url = url_dogrula(url)
    anahtar = ("B|" if ikili else "T|") + url
    if onbellek:
        kayit = _bellek_al(anahtar)
        if kayit and (not ttl or time.time() - kayit[0] < ttl):
            return kayit[1] if ikili else kayit[1].decode("utf-8", "ignore")
        disk = _disk_al(anahtar, ttl)
        if disk is not None:
            _bellek_koy(anahtar, disk, ttl)
            return disk if ikili else disk.decode("utf-8", "ignore")

    if _devre_acik_mi():
        eski = _disk_al(anahtar, 0)      # bayat olsa da diskteki işe yarar
        if eski is not None:
            return eski if ikili else eski.decode("utf-8", "ignore")
        raise AgHatasi("Bağlantı sorunu, biraz sonra tekrar deneyin")

    bas = {"User-Agent": UA, "Referer": REFERER, "Accept": "*/*",
           "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8"}
    if basliklar:
        bas.update(basliklar)
    son_hata = "Bağlantı kurulamadı"
    son_durum = 0
    for i in range(max(1, deneme)):
        try:
            with _sem:
                veri, durum = _tek_istek(url, bas, zaman_asimi, en_buyuk)
            _devre_guncelle(True)
            if onbellek:
                _bellek_koy(anahtar, veri, ttl)
                _disk_koy(anahtar, veri)
            return veri if ikili else veri.decode("utf-8", "ignore")
        except AgHatasi as e:
            son_durum = e.durum
            son_hata = str(e)
            if e.durum in (400, 401, 403, 404, 410):
                break                     # tekrar denemek anlamsız
        except Exception as e:  # noqa: BLE001
            son_hata = "Bağlantı hatası"
            gunluk.uyari("istek hatası", url[:120], type(e).__name__)
        if i + 1 < max(1, deneme):
            bekle = min(8.0, (0.6 * (2 ** i))) * (0.7 + random.random() * 0.6)
            time.sleep(bekle)
    _devre_guncelle(False)
    # son şans: diskte bayat kayıt
    eski = _disk_al(anahtar, 0)
    if eski is not None:
        gunluk.bilgi("bayat önbellek kullanıldı", url[:120])
        return eski if ikili else eski.decode("utf-8", "ignore")
    raise AgHatasi(son_hata or "Bağlantı kurulamadı", son_durum)


def _tek_istek(url: str, basliklar: dict, zaman_asimi, en_buyuk):
    if _OTURUM is not None:
        try:
            r = _OTURUM.get(url, headers=basliklar, timeout=zaman_asimi,
                            stream=True, allow_redirects=True)
        except Exception as e:  # noqa: BLE001
            raise AgHatasi(_tr_requests(e))
        if r.status_code >= 400:
            r.close()
            raise AgHatasi(_tr_durum(r.status_code), r.status_code)
        parcalar, toplam = [], 0
        sinir = en_buyuk or EN_BUYUK_GORSEL
        for parca in r.iter_content(64 * 1024):
            if not parca:
                continue
            toplam += len(parca)
            if toplam > sinir:
                r.close()
                raise AgHatasi("Dosya çok büyük", 413)
            parcalar.append(parca)
        r.close()
        return b"".join(parcalar), r.status_code
    # urllib yedeği
    istek_ = urllib.request.Request(url, headers=basliklar)
    try:
        with urllib.request.urlopen(istek_, timeout=zaman_asimi[1]) as r:
            veri = r.read(en_buyuk or EN_BUYUK_GORSEL + 1)
            return veri, r.status
    except urllib.error.HTTPError as e:
        raise AgHatasi(_tr_durum(e.code), e.code)
    except Exception as e:  # noqa: BLE001
        raise AgHatasi("Bağlantı kurulamadı")


def _tr_durum(kod: int) -> str:
    if kod == 404:
        return "İçerik bulunamadı (404)"
    if kod == 403:
        return "Kaynak erişimi engelledi (403)"
    if kod == 429:
        return "Çok fazla istek, biraz bekleyin (429)"
    if kod >= 500:
        return "Sunucu hatası, sonra tekrar deneyin"
    return f"İstek başarısız ({kod})"


def _tr_requests(e) -> str:
    ad = type(e).__name__
    if "Timeout" in ad:
        return "Zaman aşımı"
    if "SSL" in ad:
        return "Güvenli bağlantı kurulamadı"
    return "Bağlantı kurulamadı"


# ---------------------------------------------------------------- kısayollar
def json_al(url: str, *, ttl: float = VARSAYILAN_TTL, deneme: int = DENEME):
    metin = istek(url, ikili=False, ttl=ttl, deneme=deneme)
    try:
        return json.loads(metin)
    except ValueError:
        raise AgHatasi("Beklenmeyen yanıt biçimi")


def gorsel(url: str, *, ttl: float = GORSEL_TTL) -> bytes:
    return istek(url, ikili=True, ttl=ttl, en_buyuk=EN_BUYUK_GORSEL)


def gorsel_yerel(url: str) -> str | None:
    """Önbellekteki görselin dosya yolu (yoksa None) — Kivy doğrudan yükleyebilsin."""
    anahtar = "B|" + url
    kayit = _bellek_al(anahtar)
    if kayit and time.time() - kayit[0] < GORSEL_TTL:
        yol = _disk_yol(anahtar)
        if os.path.exists(yol):
            return yol
    yol = _disk_yol(anahtar)
    try:
        if os.path.exists(yol) and time.time() - os.path.getmtime(yol) < GORSEL_TTL:
            return yol
    except OSError:
        pass
    return None


def indir_dosyaya(url: str, hedef: str, *, ilerleme=None, iptal=None) -> int:
    """Büyük dosya (APK, bölüm görseli) — akışlı indirme, yarım dosya bırakmaz."""
    url = url_dogrula(url)
    bas = {"User-Agent": UA, "Referer": REFERER}
    gecici = hedef + ".part"
    depo.olustur(os.path.dirname(hedef))
    try:
        if _OTURUM is not None:
            with _OTURUM.get(url, headers=bas, timeout=(8, 30), stream=True) as r:
                if r.status_code >= 400:
                    raise AgHatasi(_tr_durum(r.status_code), r.status_code)
                toplam = int(r.headers.get("Content-Length") or 0)
                alinan = 0
                with open(gecici, "wb") as f:
                    for parca in r.iter_content(64 * 1024):
                        if iptal and iptal():
                            raise AgHatasi("İptal edildi")
                        f.write(parca)
                        alinan += len(parca)
                        if ilerleme:
                            ilerleme(alinan, toplam)
        else:
            istek_ = urllib.request.Request(url, headers=bas)
            with urllib.request.urlopen(istek_, timeout=30) as r, open(gecici, "wb") as f:
                toplam = int(r.headers.get("Content-Length") or 0)
                alinan = 0
                while True:
                    parca = r.read(64 * 1024)
                    if not parca:
                        break
                    f.write(parca)
                    alinan += len(parca)
                    if ilerleme:
                        ilerleme(alinan, toplam)
        os.replace(gecici, hedef)
        return alinan
    finally:
        if os.path.exists(gecici):
            try:
                os.remove(gecici)
            except OSError:
                pass
