"""Listeler: site küratör listeleri (En Sevilen Webtoon'lar, Efsanevi Shounen ...)."""
from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label

from bilesenler.izgara import SeriGorunumu
from bilesenler.taban import BasDugme
from ekranlar.taban import TabanEkran
from cekirdek import arka, veri
from tema.palet import BOSLUK, T, sp


class ListelerEkrani(TabanEkran):
    anahtar = "listeler"
    baslik = "Listeler"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Listeler", geri=True)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.izgara = SeriGorunumu(gorunum="liste", on_kart=self._kart_ac)
        self.govde.add_widget(self.izgara)
        self._yuklendi = False
        self._listeler = []

    def ekrana_gir(self):
        if self._yuklendi:
            return
        self.yukleniyor_goster(iskelet=False)

        def is_():
            return veri.listeler()

        def bitti(liste):
            self._listeler = liste or []
            self._yuklendi = True
            self._listeleri_ciz()

        self.arka(is_, bitti=bitti, ad="listeler")

    def yeniden_dene(self):
        self._yuklendi = False
        self.ekrana_gir()

    def _listeleri_ciz(self):
        self._durum_temizle()
        if not self._listeler:
            self.bos_goster("Liste yok", "Kaynakta küratör listesi bulunamadı.",
                            ikon="liste")
            return
        self.izgara.ayarla([
            {"slug": l.get("id"), "ad": l.get("ad"), "alt": f"{l.get('adet') or 0} seri",
             "_liste": True}
            for l in self._listeler
        ])

    def _kart_ac(self, _w, kayit: dict):
        self.app.gezinme.ac("liste", {"id": kayit.get("slug"),
                                      "ad": kayit.get("ad")})


class ListeEkrani(TabanEkran):
    anahtar = "liste"
    baslik = "Liste"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Liste", geri=True)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.izgara = SeriGorunumu(gorunum="izgara", on_kart=self._kart_ac,
                                   on_uzun=lambda w, s: self.app.seri_hizli_menu(s))
        self.govde.add_widget(self.izgara)
        self._yuklendi = ""

    def ekrana_gir(self):
        lid = self.arguman.get("id") or ""
        if self._yuklendi == lid:
            return
        self._yuklendi = lid
        self.ust.ayarla(self.arguman.get("ad") or "Liste")
        self.yukleniyor_goster(iskelet=True)

        def is_():
            return veri.liste(lid)

        def bitti(d):
            self._durum_temizle()
            seriler = d.get("seriler") or []
            self.ust.ayarla(d.get("ad") or self.arguman.get("ad"), f"{len(seriler)} seri")
            self.izgara.ayarla([{"slug": s.slug, "ad": s.ad, "kapak": s.kapak}
                                for s in seriler])
            if not seriler:
                self.bos_goster("Liste boş", "Bu listede seri yok.", ikon="liste")

        self.arka(is_, bitti=bitti, ad="liste")

    def _kart_ac(self, _w, seri: dict):
        self.app.seri_ac(seri.get("slug"))

    def geri(self) -> bool:
        return False
