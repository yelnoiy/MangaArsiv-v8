"""Depo (repository): kaynak + önbellek + veritabanı arasında tek giriş noktası.

Ekranlar ağa ya da SQLite'a doğrudan dokunmaz; buradan çağırır. Böylece
* önbellek (TTL) ve bayatlama kararı tek yerde,
* kaynak değişimi tek yerden,
* kütüphane/geçmiş/konum yan etkileri tutarlı.
"""
from __future__ import annotations

import time

from cekirdek import ag, ayar, gunluk, oturum, veritabani as db
from kaynaklar import kayit
from kaynaklar.taban import Bolum, KaynakHatasi, Seri

# TTL (saniye)
TTL_ANA = 600
TTL_LISTE = 1800
TTL_ARAMA = 300
TTL_SERI = 3600
TTL_BOLUM = 900
TTL_SAYFA = 3 * 3600

_onbellek: dict[str, tuple[float, object]] = {}


def kaynak(anahtar: str | None = None):
    return kayit.al(anahtar or ayar.al("kaynak"))


def _onbellekten(anahtar: str, ttl: float, taze: bool):
    if taze:
        return None
    kayit_ = _onbellek.get(anahtar)
    if kayit_ and time.time() - kayit_[0] < ttl:
        return kayit_[1]
    return None


def _onbellege(anahtar: str, deger):
    _onbellek[anahtar] = (time.time(), deger)
    if len(_onbellek) > 400:
        for k in sorted(_onbellek, key=lambda x: _onbellek[x][0])[:120]:
            _onbellek.pop(k, None)
    return deger


def onbellek_bosalt():
    _onbellek.clear()
    ag.bellek_temizle()


# ------------------------------------------------------------------ keşfet
def ana_sayfa(taze: bool = False) -> dict:
    k = kaynak()
    anahtar = f"ana:{k.anahtar}"
    onb = _onbellekten(anahtar, TTL_ANA, taze)
    if onb is not None:
        return onb
    return _onbellege(anahtar, k.ana_sayfa())


def listeler(taze: bool = False) -> list[dict]:
    k = kaynak()
    anahtar = f"listeler:{k.anahtar}"
    onb = _onbellekten(anahtar, TTL_LISTE, taze)
    if onb is not None:
        return onb
    return _onbellege(anahtar, k.listeler())


def liste(id_: str, taze: bool = False) -> dict:
    k = kaynak()
    anahtar = f"liste:{k.anahtar}:{id_}"
    onb = _onbellekten(anahtar, TTL_LISTE, taze)
    if onb is not None:
        return onb
    return _onbellege(anahtar, k.liste(id_))


def ara(sorgu: str, taze: bool = False) -> list[Seri]:
    sorgu = (sorgu or "").strip()
    if len(sorgu) < 2:
        return []
    k = kaynak()
    anahtar = f"ara:{k.anahtar}:{sorgu.lower()}"
    onb = _onbellekten(anahtar, TTL_ARAMA, taze)
    if onb is not None:
        return onb
    sonuc = k.ara(sorgu)
    return _onbellege(anahtar, sonuc)


# ------------------------------------------------------------------ seri
def seri(slug: str, taze: bool = False, kaynak_anahtari: str | None = None) -> Seri:
    k = kaynak(kaynak_anahtari)
    anahtar = f"seri:{k.anahtar}:{slug}"
    onb = _onbellekten(anahtar, TTL_SERI, taze)
    if onb is not None:
        return onb
    s = k.seri(slug)
    # kütüphanedeki bilgileri tazele (ad/kapak değişmiş olabilir)
    if db.kutuphane_var_mi(slug, k.anahtar):
        try:
            db.kutuphane_guncelle(slug, k.anahtar, ad=s.ad, kapak=s.kapak)
        except Exception:  # noqa: BLE001
            pass
    return _onbellege(anahtar, s)


def bolumler(slug: str, taze: bool = False, kaynak_anahtari: str | None = None) -> list[Bolum]:
    k = kaynak(kaynak_anahtari)
    anahtar = f"bolum:{k.anahtar}:{slug}"
    onb = _onbellekten(anahtar, TTL_BOLUM, taze)
    if onb is not None:
        return onb
    liste_ = k.bolumler(slug, taze=taze)
    try:
        db.bolumler_yaz(slug, [b.sozluk() for b in liste_], k.anahtar)
    except Exception:  # noqa: BLE001
        pass
    return _onbellege(anahtar, liste_)


def sayfalar(slug: str, bolum: float, kaynak_anahtari: str | None = None) -> list[str]:
    k = kaynak(kaynak_anahtari)
    anahtar = f"sayfa:{k.anahtar}:{slug}:{bolum:g}"
    onb = _onbellekten(anahtar, TTL_SAYFA, False)
    if onb is not None:
        return onb
    urls = k.sayfalar(slug, bolum)
    return _onbellege(anahtar, urls)


def sayfa_onbellegi_temizle(slug: str, bolum: float | None = None):
    for a in list(_onbellek):
        if a.startswith(f"sayfa:") and f":{slug}:" in a:
            if bolum is None or a.endswith(f":{bolum:g}"):
                _onbellek.pop(a, None)


# ------------------------------------------------------------------ kütüphane
def kutuphanede_mi(slug: str, kaynak_anahtari: str | None = None) -> bool:
    return db.kutuphane_var_mi(slug, kaynak(kaynak_anahtari).anahtar)


def kutuphaneye_ekle(seri_: Seri, kaynak_anahtari: str | None = None) -> dict:
    k = kaynak(kaynak_anahtari)
    kayit_ = db.kutuphane_ekle(seri_.sozluk(), k.anahtar)
    try:
        bolumler(seri_.slug, taze=False, kaynak_anahtari=k.anahtar)
        _okunmamis_guncelle(seri_.slug, k.anahtar)
    except Exception:  # noqa: BLE001
        pass
    return kayit_


def kutuphaneden_cikar(slug: str, kaynak_anahtari: str | None = None):
    db.kutuphane_sil(slug, kaynak(kaynak_anahtari).anahtar)


def kutuphane(sirala: str = "guncelleme", kategori: str = "", favori=None,
              arama: str = "") -> list[dict]:
    return db.kutuphane_liste(sirala, kategori, favori, arama)


def _okunmamis_guncelle(slug: str, kaynak_anahtari: str) -> int:
    """Okunmamış = son okunan bölümden büyük numaralı, var olan bölümler."""
    kutuphane_kaydi = db.kutuphane_al(slug, kaynak_anahtari)
    if not kutuphane_kaydi:
        return 0
    okunan = kutuphane_kaydi.get("okunan_bolum")
    bolum_listesi = db.bolumler_al(slug, kaynak_anahtari)
    if not bolum_listesi:
        return int(kutuphane_kaydi.get("okunmamis") or 0)
    if okunan is None:
        okunmamis = len(bolum_listesi)
    else:
        okunmamis = sum(1 for b in bolum_listesi if float(b["no"]) > float(okunan))
    son = max((float(b["no"]) for b in bolum_listesi), default=None)
    db.kutuphane_guncelle(slug, kaynak_anahtari, okunmamis=okunmamis,
                          son_bolum=son)
    return okunmamis


def yeni_bolum_kontrol(slug: str, kaynak_anahtari: str | None = None) -> dict:
    """Kütüphanedeki bir seri için yeni bölüm var mı? (arka planda çağrılır)"""
    k = kaynak(kaynak_anahtari)
    kayit_ = db.kutuphane_al(slug, k.anahtar)
    if not kayit_:
        return {}
    eski_son = kayit_.get("son_bolum")
    liste_ = bolumler(slug, taze=True, kaynak_anahtari=k.anahtar)
    if not liste_:
        return {}
    yeni_son = max(b.no for b in liste_)
    yeni = bool(eski_son is None or yeni_son > float(eski_son))
    okunmamis = _okunmamis_guncelle(slug, k.anahtar)
    db.kutuphane_guncelle(slug, k.anahtar, yeni_bolum=1 if yeni else 0,
                          son_bolum=yeni_son)
    return {"yeni": yeni, "son": yeni_son, "eski_son": eski_son,
            "okunmamis": okunmamis, "ad": kayit_.get("ad") or slug}


# ------------------------------------------------------------------ okuma
def konum_kaydet(slug: str, bolum: float, sayfa: int, toplam: int = 0,
                 mod: str = "", kaynak_anahtari: str | None = None):
    k = kaynak(kaynak_anahtari)
    db.konum_yaz(slug, bolum, sayfa, toplam, mod, k.anahtar)
    db.gorulen_yaz(slug, bolum, k.anahtar)
    db.kutuphane_guncelle(slug, k.anahtar, okunan_bolum=bolum)
    if db.kutuphane_var_mi(slug, k.anahtar):
        _okunmamis_guncelle(slug, k.anahtar)
    oturum.son_okuma({"slug": slug, "bolum": bolum, "sayfa": sayfa,
                      "kaynak": k.anahtar, "toplam": toplam})
    oturum.son_seri(slug, "", k.anahtar)


def konum(slug: str, bolum: float | None = None,
          kaynak_anahtari: str | None = None) -> dict | None:
    return db.konum_al(slug, bolum, kaynak(kaynak_anahtari).anahtar)


def gecmise_yaz(slug: str, seri_adi: str, bolum: float, bolum_adi: str = "",
                sayfa: int = 0, toplam: int = 0, cevrimdisi: bool = False,
                kaynak_anahtari: str | None = None):
    k = kaynak(kaynak_anahtari)
    db.gecmis_yaz(k.anahtar, slug, seri_adi, bolum, bolum_adi, sayfa, toplam, cevrimdisi)


def gecmis(sinir: int = 200) -> list[dict]:
    return db.gecmis_liste(sinir)


def devam_eden() -> dict | None:
    """'Devam et' kartı: en son okunan (kütüphanede ya da geçmişte)."""
    g = db.gecmis_liste(1)
    return dict(g[0]) if g else None
