"""İndirme motoru: kuyruk, duraklat/devam/iptal, kaldığı yerden sürdürme, CBZ.

* Her bölüm bir iş: sayfa görselleri `cekirdek.ag` ile indirilir, klasöre
  yazılır; tamamlanınca CBZ (zipfile, ZIP_STORED) üretilir.
* Kuyruk SQLite'ta tutulur → uygulama kapansa da "kuyrukta" işler durur ve
  açılışta devam eder.
* Yarıda kalan sayfalar `.part` ile yazılır; yeniden başlatmada yalnızca eksik
  sayfalar indirilir (kaldığı yerden devam).
* Eşzamanlı sayfa sayısı `ayar.paralel` (1-8).
"""
from __future__ import annotations

import os
import threading
import time
import zipfile

from cekirdek import ag, ayar, depo, gunluk, veri, veritabani as db
from kaynaklar.taban import KaynakHatasi

DURUMLAR = ("kuyruk", "indiriliyor", "duraklatildi", "tamam", "hata", "iptal")


def indirme_dizini() -> str:
    return depo.alt("indirilenler")


def bolum_dizini(slug: str, bolum: float) -> str:
    return os.path.join(indirme_dizini(), depo.guvenli_ad(slug), _bolum_adi(bolum))


def _bolum_adi(bolum: float) -> str:
    return f"Bolum-{int(bolum):04d}" if float(bolum).is_integer() else f"Bolum-{bolum:g}"


def cbz_yolu(slug: str, bolum: float) -> str:
    return os.path.join(indirme_dizini(), depo.guvenli_ad(slug), _bolum_adi(bolum) + ".cbz")


def id_uret(slug: str, bolum: float) -> str:
    return f"{slug}::{bolum:g}"


class IndirmeMotoru:
    def __init__(self):
        self._kilit = threading.RLock()
        self._calisan = None
        self._duraklat = False
        self._iptal = False
        self.dinleyiciler = []
        self._thread = None

    # -- gözlemciler ---------------------------------------------------
    def dinle(self, cb):
        if cb not in self.dinleyiciler:
            self.dinleyiciler.append(cb)

    def birak(self, cb):
        if cb in self.dinleyiciler:
            self.dinleyiciler.remove(cb)

    def _haber(self):
        for cb in list(self.dinleyiciler):
            try:
                cb()
            except Exception:  # noqa: BLE001
                pass

    # -- kuyruk --------------------------------------------------------
    def kuyruga_ekle(self, slug: str, seri_adi: str, bolumler: list[float],
                     bolum_adlari: dict | None = None, kaynak_anahtari: str | None = None) -> int:
        k = veri.kaynak(kaynak_anahtari)
        eklendi = 0
        for b in bolumler:
            id_ = id_uret(slug, b)
            if db.indirme_al(id_):
                mevcut = db.indirme_al(id_)
                if mevcut and mevcut["durum"] in ("tamam", "indiriliyor", "kuyruk"):
                    continue
            db.indirme_ekle({
                "id": id_, "kaynak": k.anahtar, "slug": slug, "seri": seri_adi,
                "bolum": b, "bolum_adi": (bolum_adlari or {}).get(str(b), ""),
                "durum": "kuyruk", "oncelik": int(time.time()),
            })
            eklendi += 1
        if eklendi:
            self._haber()
            self.baslat()
        return eklendi

    def baslat(self):
        with self._kilit:
            if self._thread and self._thread.is_alive():
                return
            self._duraklat = False
            self._iptal = False
            self._thread = threading.Thread(target=self._dongu, daemon=True,
                                            name="indirme-motoru")
            self._thread.start()

    def duraklat(self):
        self._duraklat = True

    def devam(self):
        self._duraklat = False
        self.baslat()

    def iptal(self, id_: str | None = None):
        if id_:
            db.indirme_guncelle(id_, durum="iptal")
            self._haber()
        else:
            self._iptal = True

    def kaldir(self, id_: str, dosyalari_sil: bool = True):
        kayit = db.indirme_al(id_)
        db.indirme_sil(id_)
        if kayit and dosyalari_sil:
            depo.sil(bolum_dizini(kayit["slug"], kayit["bolum"]))
            depo.sil(cbz_yolu(kayit["slug"], kayit["bolum"]))
        self._haber()

    # -- döngü ---------------------------------------------------------
    def _dongu(self):
        while True:
            if self._iptal:
                break
            if self._duraklat:
                time.sleep(0.4)
                continue
            bekleyen = db.indirmeler("kuyruk") + db.indirmeler("duraklatildi")
            if not bekleyen:
                time.sleep(0.5)
                # yeni iş gelene kadar bekle (baslat() yeniden çağrılabilir)
                if not db.indirmeler("kuyruk"):
                    break
                continue
            kayit = bekleyen[0]
            try:
                self._bir_bolum(kayit)
            except Exception as e:  # noqa: BLE001
                gunluk.hata("indirme", kayit.get("id"), e, istisna=False)
                db.indirme_guncelle(kayit["id"], durum="hata", hata=str(e)[:200])
            self._haber()
            time.sleep(0.1)
        self._thread = None
        self._haber()

    def _bir_bolum(self, kayit: dict):
        slug, bolum = kayit["slug"], float(kayit["bolum"])
        db.indirme_guncelle(kayit["id"], durum="indiriliyor", hata="")
        self._haber()
        try:
            urls = veri.sayfalar(slug, bolum, kayit.get("kaynak"))
        except KaynakHatasi as e:
            db.indirme_guncelle(kayit["id"], durum="hata", hata=str(e))
            return
        klasor = bolum_dizini(slug, bolum)
        depo.olustur(klasor)
        db.indirme_guncelle(kayit["id"], sayfa_toplam=len(urls))
        eksik = [(i, u) for i, u in enumerate(urls, 1)
                 if not os.path.exists(os.path.join(klasor, f"{i:03d}.img"))]
        alinan = 0
        for i, u in eksik:
            while self._duraklat and not self._iptal:
                db.indirme_guncelle(kayit["id"], durum="duraklatildi")
                time.sleep(0.4)
            if self._iptal:
                db.indirme_guncelle(kayit["id"], durum="iptal")
                return
            try:
                veri_bytes = ag.gorsel(u)
            except ag.AgHatasi as e:
                db.indirme_guncelle(kayit["id"], durum="hata", hata=str(e))
                return
            depo.atomik_yaz(os.path.join(klasor, f"{i:03d}.img"), veri_bytes, ikili=True)
            alinan += 1
            db.indirme_guncelle(kayit["id"], sayfa=i, ilerleme=round(i / len(urls), 3),
                                boyut=depo.boyut(klasor))
            if alinan % 3 == 0:
                self._haber()
        cbz = self.cbz_olustur(klasor, cbz_yolu(slug, bolum))
        boyut = depo.boyut(cbz) if cbz else depo.boyut(klasor)
        db.indirme_guncelle(kayit["id"], durum="tamam", ilerleme=1.0,
                            sayfa=len(urls), yol=cbz or klasor, boyut=boyut)
        self._okunan_sil(slug, bolum)

    # -- yardımcı ------------------------------------------------------
    @staticmethod
    def cbz_olustur(klasor: str, hedef: str) -> str | None:
        if not os.path.isdir(klasor):
            return None
        dosyalar = sorted(f for f in os.listdir(klasor) if f.endswith(".img"))
        if not dosyalar:
            return None
        depo.olustur(os.path.dirname(hedef))
        gecici = hedef + ".part"
        try:
            with zipfile.ZipFile(gecici, "w", zipfile.ZIP_STORED) as z:
                for i, f in enumerate(dosyalar, 1):
                    z.write(os.path.join(klasor, f), f"{i:03d}.webp")
            os.replace(gecici, hedef)
            return hedef
        except (OSError, zipfile.BadZipFile) as e:
            gunluk.uyari("cbz", e)
            depo.sil(gecici)
            return None

    def _okunan_sil(self, slug: str, bolum: float):
        if not ayar.al("okunan_sil"):
            return
        konum = veri.konum(slug)
        if konum and float(konum["bolum"]) > bolum:
            self._sil_dosyalar(slug, bolum)

    def _sil_dosyalar(self, slug: str, bolum: float):
        depo.sil(bolum_dizini(slug, bolum))
        depo.sil(cbz_yolu(slug, bolum))

    # -- toplu ---------------------------------------------------------
    def depolama(self) -> dict:
        kok = indirme_dizini()
        toplam = depo.boyut(kok)
        return {"boyut": toplam, "metin": depo.boyut_metni(toplam),
                "bos_mb": depo.bos_alan_mb()}

    def durum_ozeti(self) -> dict:
        hepsi = db.indirmeler()
        return {
            "toplam": len(hepsi),
            "kuyruk": sum(1 for k in hepsi if k["durum"] in ("kuyruk", "duraklatildi")),
            "aktif": sum(1 for k in hepsi if k["durum"] == "indiriliyor"),
            "tamam": sum(1 for k in hepsi if k["durum"] == "tamam"),
            "hata": sum(1 for k in hepsi if k["durum"] == "hata"),
        }


MOTOR = IndirmeMotoru()


# ---------------------------------------------------------------- yerel okuma
def yerel_bolum_listesi() -> list[dict]:
    """İndirilmiş bölümler (CBZ/klasör), seriye göre gruplu."""
    kok = indirme_dizini()
    out = []
    if not os.path.isdir(kok):
        return out
    for seri_klasor in sorted(os.listdir(kok)):
        tam = os.path.join(kok, seri_klasor)
        if not os.path.isdir(tam):
            continue
        bolumler = []
        for ad in sorted(os.listdir(tam)):
            yol = os.path.join(tam, ad)
            if ad.lower().endswith(".cbz") or os.path.isdir(yol):
                bolumler.append({"ad": ad, "yol": yol,
                                 "boyut": depo.boyut(yol),
                                 "cbz": ad.lower().endswith(".cbz")})
        if bolumler:
            out.append({"seri": seri_klasor, "bolumler": bolumler,
                        "boyut": sum(b["boyut"] for b in bolumler)})
    return out
