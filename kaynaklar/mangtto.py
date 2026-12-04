"""Mangitto kaynağı — `_mangtto_motor.py` (eski motor.py) üzerine ince bir sarmalayıcı.

motor.py'nin çekme/ayrıştırma mantığı **değiştirilmeden** kullanılır; burada
yalnızca iki şey yapılır:

1. Sonuçlar kaynak arayüzünün tiplerine (`Seri`, `Bolum`) çevrilir.
2. Bölüm listesi için hızlı yol: eski `bolumler()` her sayfayı ayrı ayrı çekip
   ~40 saniye sürüyordu ve sitedeki JSON API varken HTML kazımaya düşüyordu.
   Önce site JSON API'si (`/api/manga/<slug>/chapters?skip=`) denenir; başarısız
   olursa **birebir eski `motor.bolumler()`** çağrılır. Böylece davranış aynı
   kalır, sadece hızlı yol eklenir.

Ağ erişimi `cekirdek.ag` üzerinden yapılır (izinli alan adı, zaman aşımı,
yeniden deneme, önbellek); motor.py'nin kendi `http()`'i yalnızca eski yolda,
HTML kazıma için kullanılır.
"""
from __future__ import annotations

import urllib.parse

from cekirdek import ag, gunluk
from kaynaklar.taban import Bolum, Kaynak, KaynakHatasi, Seri, bolum_duz, seri_duz

try:
    from kaynaklar import _mangtto_motor as motor
except Exception as e:  # noqa: BLE001
    motor = None
    gunluk.hata("motor yüklenemedi", e, istisna=False)

BASE = "https://mangtto.com"
API_SAYFA = 20
API_UST = 60          # en fazla 60 * 20 = 1200 bölüm


class Mangtto(Kaynak):
    anahtar = "mangtto"
    ad = "Mangitto"
    ikon = "kitap-acik"
    ana_dizin = "mangtto.com"
    dil = "tr"
    varsayilan = True

    # ------------------------------------------------------------ iç yardım
    def _hazir(self):
        if motor is None:
            raise KaynakHatasi("Kaynak motoru yüklenemedi")

    @staticmethod
    def _slug(slug: str) -> str:
        s = urllib.parse.quote(str(slug or "").strip().strip("/"), safe="")
        if not s:
            raise KaynakHatasi("Geçersiz seri adresi")
        return s

    def _seriler(self, ham) -> list[Seri]:
        return [s for s in (seri_duz(x, self.anahtar) for x in (ham or []))
                if s.slug and s.ad]

    # ------------------------------------------------------------ keşfet
    def ana_sayfa(self) -> dict:
        self._hazir()
        try:
            d = motor.ana_sayfa() or {}
        except Exception as e:  # noqa: BLE001
            gunluk.hata("ana sayfa", e, istisna=False)
            raise KaynakHatasi("Ana sayfa yüklenemedi")
        raflar = []
        for raf in d.get("bolumler") or []:
            seriler = self._seriler(raf.get("seriler"))
            if seriler:
                raflar.append({"baslik": raf.get("baslik") or "Raf", "seriler": seriler})
        return {"raflar": raflar,
                "one_cikan": [u for u in (d.get("gorseller") or []) if u][:8]}

    def listeler(self) -> list[dict]:
        self._hazir()
        try:
            ham = motor.listeler()
        except Exception:  # noqa: BLE001
            return []
        if isinstance(ham, dict):
            ham = ham.get("listeler") or []
        return [{"id": l.get("id") or l.get("slug"), "ad": l.get("ad") or "Liste",
                 "adet": l.get("adet") or 0}
                for l in (ham or []) if isinstance(l, dict) and (l.get("id") or l.get("slug"))]

    def liste(self, id_: str) -> dict:
        self._hazir()
        try:
            d = motor.liste_ac(id_) or {}
        except Exception:  # noqa: BLE001
            raise KaynakHatasi("Liste açılamadı")
        return {"id": d.get("id") or id_, "ad": d.get("ad") or "Liste",
                "seriler": self._seriler(d.get("seriler"))}

    def ara(self, sorgu: str, sayfa: int = 1) -> list[Seri]:
        self._hazir()
        q = (sorgu or "").strip()
        if len(q) < 2:
            return []
        try:
            ham = motor.ara(q)
        except Exception as e:  # noqa: BLE001
            gunluk.hata("arama", q, e, istisna=False)
            raise KaynakHatasi("Arama yapılamadı")
        if isinstance(ham, dict):
            ham = ham.get("sonuc") or []
        sonuc = self._seriler(ham)
        if not sonuc and getattr(motor, "SON_HATA", {}).get("mesaj"):
            raise KaynakHatasi("Arama yapılamadı, bağlantıyı denetleyin")
        return sonuc

    # ------------------------------------------------------------ seri
    def seri(self, slug: str) -> Seri:
        self._hazir()
        try:
            ham = motor.seri_bilgi(slug) or {}
        except Exception as e:  # noqa: BLE001
            gunluk.hata("seri", slug, e, istisna=False)
            raise KaynakHatasi("Seri bilgisi alınamadı")
        s = seri_duz(ham, self.anahtar)
        if not s.slug:
            s.slug = slug
        if not s.ad:
            s.ad = slug.replace("-", " ").title()
        return s

    def bolumler(self, slug: str, taze: bool = False) -> list[Bolum]:
        self._hazir()
        try:
            api = self._api_bolumler(slug)
        except Exception:  # noqa: BLE001
            api = None
        if api:
            return api
        # yavaş ama tam yol: eski motor (HTML kazıma)
        try:
            d = motor.bolumler(slug, taze=taze) or {}
        except Exception as e:  # noqa: BLE001
            gunluk.hata("bölümler", slug, e, istisna=False)
            raise KaynakHatasi("Bölüm listesi alınamadı")
        ham = d.get("bolumler") or {}
        out = []
        for no, kaynak_ad in ham.items():
            try:
                out.append(Bolum(no=float(no), fansub=str(kaynak_ad or "")))
            except (TypeError, ValueError):
                continue
        out.sort(key=lambda b: b.no, reverse=True)
        return out

    def _api_bolumler(self, slug: str) -> list[Bolum] | None:
        """Site JSON API'si: 20'lik sayfalar. Toplam `total` alanından okunur."""
        url = f"{BASE}/api/manga/{self._slug(slug)}/chapters?skip={{skip}}&order=desc"
        out: dict[float, Bolum] = {}
        toplam = None
        for i in range(API_UST):
            try:
                d = ag.json_al(url.format(skip=i * API_SAYFA), ttl=900, deneme=2)
            except ag.AgHatasi:
                if not out:
                    return None
                break
            if not isinstance(d, dict):
                return None
            toplam = d.get("total") or toplam
            parcalar = d.get("chapters") or []
            if not parcalar:
                break
            yeni = 0
            for c in parcalar:
                try:
                    no = float(c.get("chapter"))
                except (TypeError, ValueError):
                    continue
                if no in out:
                    continue
                fans = c.get("fansubs") or []
                out[no] = Bolum(no=no,
                                fansub=", ".join(fans) if isinstance(fans, list) else str(fans),
                                tarih=str(c.get("createdAt") or "")[:10])
                yeni += 1
            if yeni == 0:
                break
            if toplam and len(out) >= int(toplam):
                break
        if not out:
            return None
        return sorted(out.values(), key=lambda b: b.no, reverse=True)

    def sayfalar(self, slug: str, bolum: float) -> list[str]:
        self._hazir()
        try:
            n = int(bolum)
        except (TypeError, ValueError):
            raise KaynakHatasi("Geçersiz bölüm")
        try:
            urls = motor.sayfalar(slug, n) or []
        except Exception as e:  # noqa: BLE001
            gunluk.hata("sayfalar", slug, n, e, istisna=False)
            raise KaynakHatasi("Sayfalar alınamadı")
        temiz = []
        for u in urls:
            if isinstance(u, str) and u.startswith("https://") and ag.alan_adi_gecerli(u):
                temiz.append(u)
        if not temiz:
            raise KaynakHatasi("Bu bölümde sayfa bulunamadı")
        return temiz

    def guncelleme_kontrol(self, slug: str) -> dict:
        bl = self.bolumler(slug, taze=True)
        return {"son": max((b.no for b in bl), default=0.0), "adet": len(bl)}


KAYNAK = Mangtto()
