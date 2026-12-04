"""Kaynak arayüzü (soyutlama).

Yeni bir kaynak eklemek için `kaynaklar/` klasörüne tek bir dosya koymak yeter:
içinde `Kaynak` alt sınıfı tanımla ve `KAYNAK = Sinifin()` satırını ekle.
`kaynaklar/__init__.py` bu modülleri otomatik bulur.

Sözleşme (tüm metotlar ağ hatasında `KaynakHatasi` yükseltir):

    anahtar: str                 kısa kimlik ("mangtto")
    ad: str                      görünen ad ("Mangitto")
    dil / kapak_alanlari ...
    ara(sorgu, sayfa=1) -> list[Seri]
    ana_sayfa() -> {"raflar": [{"baslik", "seriler"}], "one_cikan": [Seri]}
    listeler() -> list[{"id","ad"}]
    liste(id) -> {"ad", "seriler"}
    seri(slug) -> Seri
    bolumler(slug, taze=False) -> list[Bolum]
    sayfalar(slug, bolum) -> list[str]      (görsel URL'leri)
    guncelleme_kontrol(slug) -> {"son": float, "okunmamis": int}
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict


class KaynakHatasi(Exception):
    """Kaynağa özgü, kullanıcıya gösterilebilir hata."""


@dataclass
class Seri:
    slug: str
    ad: str
    kapak: str = ""
    ozet: str = ""
    turler: list = field(default_factory=list)
    durum: str = ""
    yil: str = ""
    puan: float = 0.0
    kaynak: str = ""

    def sozluk(self) -> dict:
        return asdict(self)

    def kutuphane_kaydi(self) -> dict:
        d = asdict(self)
        d["turler"] = ",".join(str(t) for t in (self.turler or []))
        return d


@dataclass
class Bolum:
    no: float
    ad: str = ""
    fansub: str = ""
    tarih: str = ""
    sayfa: int | None = None

    @property
    def anahtar(self) -> str:
        n = self.no
        return str(int(n)) if float(n).is_integer() else f"{n:g}"

    def sozluk(self) -> dict:
        d = asdict(self)
        d["anahtar"] = self.anahtar
        return d


def seri_duz(ham: dict, kaynak: str = "") -> Seri:
    """Farklı kaynak çıktılarını `Seri`'ye normalize et."""
    if isinstance(ham, Seri):
        return ham
    if not isinstance(ham, dict):
        return Seri(slug="", ad="", kaynak=kaynak)
    turler = ham.get("turler") or []
    if isinstance(turler, str):
        turler = [t.strip() for t in turler.split(",") if t.strip()]
    ad = (ham.get("ad") or ham.get("title") or ham.get("slug") or "").strip()
    return Seri(
        slug=str(ham.get("slug") or ""),
        ad=ad,
        kapak=ham.get("kapak") or ham.get("coverImage") or "",
        ozet=ham.get("ozet") or ham.get("description") or "",
        turler=turler,
        durum=ham.get("durum") or ham.get("status") or "",
        yil=str(ham.get("yil") or "")[:4],
        puan=float(ham.get("puan") or ham.get("averageScore") or 0),
        kaynak=kaynak or ham.get("kaynak") or "",
    )


def bolum_duz(ham, kaynak: str = "") -> Bolum:
    if isinstance(ham, Bolum):
        return ham
    if isinstance(ham, dict):
        try:
            no = float(ham.get("no") if ham.get("no") is not None else ham.get("chapter"))
        except (TypeError, ValueError):
            no = 0.0
        return Bolum(no=no, ad=ham.get("ad") or "", fansub=ham.get("fansub") or "",
                     tarih=ham.get("tarih") or "", sayfa=ham.get("sayfa"))
    try:
        return Bolum(no=float(ham))
    except (TypeError, ValueError):
        return Bolum(no=0.0)


class Kaynak:
    """Tüm kaynakların türetildiği taban sınıf."""

    anahtar = "taban"
    ad = "Taban"
    ikon = "kitap"
    ana_dizin = ""
    dil = "tr"
    varsayilan = False
    #: kapak görselleri için ek başlık gerekiyorsa
    gorsel_basliklari: dict = {}

    # -- keşfet ---------------------------------------------------------
    def ana_sayfa(self) -> dict:
        raise KaynakHatasi("Bu kaynakta ana sayfa yok")

    def listeler(self) -> list[dict]:
        return []

    def liste(self, id_: str) -> dict:
        raise KaynakHatasi("Bu kaynakta listeler yok")

    def ara(self, sorgu: str, sayfa: int = 1) -> list[Seri]:
        raise KaynakHatasi("Bu kaynakta arama yok")

    # -- seri -----------------------------------------------------------
    def seri(self, slug: str) -> Seri:
        raise KaynakHatasi("Seri bulunamadı")

    def bolumler(self, slug: str, taze: bool = False) -> list[Bolum]:
        raise KaynakHatasi("Bölümler alınamadı")

    def sayfalar(self, slug: str, bolum: float) -> list[str]:
        raise KaynakHatasi("Sayfalar alınamadı")

    def guncelleme_kontrol(self, slug: str) -> dict:
        bl = self.bolumler(slug, taze=True)
        return {"son": max((b.no for b in bl), default=0.0), "adet": len(bl)}

    # -- yardımcı -------------------------------------------------------
    def onbellege_uygun_mu(self) -> bool:
        return True

    def zaman_damgasi(self) -> float:
        return time.time()
