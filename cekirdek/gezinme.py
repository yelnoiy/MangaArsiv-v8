"""Sekme başına gezinme yığını — durum korumanın kalbi.

Her ana sekmenin (Keşfet, Kütüphane, İndirilenler, Geçmiş, Ayarlar) kendi
`Yigin`'i vardır. Ekranlar **yok edilmez**: sekme değişince widget ağaçta
kalır (Kivy `ScreenManager` içinde `Screen` olarak), sadece görünürlüğü
değişir. Böylece arama sonuçları, kaydırma konumu, seçili filtre kaybolmaz.

Geri tuşu sırası (`geri()`):
  1. açık menü / çubuk / diyalog (ekranların `geri()` metodu)
  2. aktif sekmenin yığını (kökten öteye)
  3. ilk sekmeye (Keşfet) dön
  4. "çıkmak için tekrar bas"
"""
from __future__ import annotations

import time

from cekirdek import gunluk

SEKMELER = [
    ("kesfet", "Keşfet", "ara"),
    ("kutuphane", "Kütüphane", "kitap"),
    ("indirilenler", "İndirilenler", "indir"),
    ("gecmis", "Geçmiş", "gecmis"),
    ("ayarlar", "Ayarlar", "ayar"),
]
SEKME_ANAHTARLARI = [s[0] for s in SEKMELER]


class Yigin:
    """Bir sekmenin ekran yığını: [kök, ...detay]."""

    def __init__(self, anahtar: str):
        self.anahtar = anahtar
        self.oge: list[str] = [anahtar]      # ekran anahtarları
        self.arguman: list[dict] = [{}]      # her öğe için parametreler

    def kok(self) -> str:
        return self.oge[0]

    def tepe(self) -> str:
        return self.oge[-1]

    def tepe_arguman(self) -> dict:
        return self.arguman[-1] if self.arguman else {}

    def it(self, ekran: str, arguman: dict | None = None):
        if self.oge and self.oge[-1] == ekran:
            self.arguman[-1] = dict(arguman or {})
            return
        self.oge.append(ekran)
        self.arguman.append(dict(arguman or {}))

    def cikar(self) -> bool:
        if len(self.oge) <= 1:
            return False
        self.oge.pop()
        self.arguman.pop()
        return True

    def sifirla(self):
        while len(self.oge) > 1:
            self.oge.pop()
            self.arguman.pop()

    def derinlik(self) -> int:
        return len(self.oge) - 1

    def sozluk(self) -> dict:
        return {"oge": list(self.oge), "arguman": [dict(a) for a in self.arguman]}

    def yukle(self, d: dict):
        if not isinstance(d, dict):
            return
        oge = [x for x in (d.get("oge") or []) if isinstance(x, str)]
        if not oge or oge[0] != self.anahtar:
            return
        arg = d.get("arguman") or []
        self.oge = oge[:20]
        self.arguman = [a if isinstance(a, dict) else {} for a in arg][: len(self.oge)]
        while len(self.arguman) < len(self.oge):
            self.arguman.append({})


class Gezgin:
    """Sekmeler ve yığınları; geçmişi de tutar (A→B→C→B)."""

    def __init__(self):
        self.yiginler = {a: Yigin(a) for a in SEKME_ANAHTARLARI}
        self.aktif = "kesfet"
        self.onceki: list[str] = []
        self._son_geri = 0.0
        self.degisince = None          # (yeni_sekme, eski_sekme)
        self.yigin_degisti = None      # (sekme, ekran, arguman, yon)

    # -- sekme ---------------------------------------------------------
    def sekme_sec(self, anahtar: str, *, kok_ac: bool = True) -> bool:
        if anahtar not in self.yiginler:
            return False
        ayni = anahtar == self.aktif
        if ayni:
            if kok_ac and self.yiginler[anahtar].derinlik() > 0:
                self.yiginler[anahtar].sifirla()
                self._haber(anahtar, self.yiginler[anahtar].tepe(), {}, "geri")
                return True
            return False
        eski = self.aktif
        self.onceki.append(eski)
        del self.onceki[:-20]
        self.aktif = anahtar
        if self.degisince:
            self.degisince(anahtar, eski)
        return True

    # -- ekran ---------------------------------------------------------
    def ac(self, ekran: str, arguman: dict | None = None, *, sekme: str | None = None):
        """Aktif (ya da verilen) sekmenin yığınına ekran it."""
        s = sekme or self.aktif
        y = self.yiginler[s]
        y.it(ekran, arguman)
        if s != self.aktif:
            self.sekme_sec(s)
        self._haber(s, ekran, arguman or {}, "ileri")

    def degistir(self, ekran: str, arguman: dict | None = None):
        """Yığının tepesini değiştir (kökten yeni akış başlatmak için)."""
        y = self.yiginler[self.aktif]
        if y.oge:
            y.oge[-1] = ekran
            y.arguman[-1] = dict(arguman or {})
        else:
            y.it(ekran, arguman)
        self._haber(self.aktif, ekran, arguman or {}, "ileri")

    def kok(self, sekme: str | None = None):
        s = sekme or self.aktif
        self.yiginler[s].sifirla()
        self._haber(s, self.yiginler[s].tepe(), {}, "geri")

    def _haber(self, sekme, ekran, arguman, yon):
        if self.yigin_degisti:
            try:
                self.yigin_degisti(sekme, ekran, arguman, yon)
            except Exception:  # noqa: BLE001
                gunluk.hata("gezinme haber", sekme, ekran, istisna=False)

    # -- geri ----------------------------------------------------------
    def geri(self, ekran_geri=None) -> str:
        """'yakalandi' | 'yigin' | 'sekme' | 'cikis' | 'bekle' döndürür."""
        if ekran_geri is not None:
            try:
                if ekran_geri():
                    return "yakalandi"
            except Exception:  # noqa: BLE001
                gunluk.hata("ekran geri", istisna=True)
        y = self.yiginler[self.aktif]
        if y.cikar():
            self._haber(self.aktif, y.tepe(), y.tepe_arguman(), "geri")
            return "yigin"
        if self.aktif != SEKME_ANAHTARLARI[0]:
            self.sekme_sec(SEKME_ANAHTARLARI[0])
            return "sekme"
        simdi = time.time()
        if simdi - self._son_geri < 2.0:
            self._son_geri = 0.0
            return "cikis"
        self._son_geri = simdi
        return "bekle"

    # -- kalıcılık -----------------------------------------------------
    def sozluk(self) -> dict:
        return {"aktif": self.aktif,
                "yiginler": {a: y.sozluk() for a, y in self.yiginler.items()}}

    def yukle(self, d: dict):
        if not isinstance(d, dict):
            return
        for a, y in self.yiginler.items():
            y.yukle((d.get("yiginler") or {}).get(a))
        a = d.get("aktif")
        if a in self.yiginler:
            self.aktif = a
