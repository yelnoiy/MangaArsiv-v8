"""Kütüphane: takip edilen seriler; kategori, etiket, favori; sıralama ve
filtreleme; yeni bölüm rozeti; uzun basma ile hızlı menü.

Yenileme yalnızca kullanıcı isterse (üstteki yenile düğmesi) ya da seri
detayından dönüşte veri değiştiyse yapılır.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from bilesenler.denetimler import Cip, Dugme, IkonDugme
from bilesenler.izgara import SeriGorunumu
from ekranlar.taban import TabanEkran
from cekirdek import arka, ayar, oturum, veri, veritabani as db
from tema.palet import BOSLUK, T, sp

SIRALAMALAR = [("guncelleme", "Son güncelleme"), ("ad", "Ad"),
               ("eklenme", "Eklenme"), ("okunmamis", "Okunmamış")]


class KutuphaneEkrani(TabanEkran):
    anahtar = "kutuphane"
    baslik = "Kütüphane"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Kütüphane", geri=False,
                                   aksiyonlar=[self._ara_btn(), self._yenile_btn()])
        # filtre çubuğu
        self.filtre_kap = BoxLayout(size_hint_y=None, height=dp(44),
                                    spacing=BOSLUK["xs"],
                                    padding=[BOSLUK["m"], 0])
        self.kok.add_widget(self.filtre_kap)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.izgara = SeriGorunumu(gorunum=ayar.al("liste_gorunum"),
                                   on_kart=self._kart_ac, on_uzun=self._kart_uzun)
        self.govde.add_widget(self.izgara)

        self.sirala = oturum.filtre("kutuphane").get("sirala", "guncelleme")
        self.kategori = oturum.filtre("kutuphane").get("kategori", "")
        self.sadece_favori = bool(oturum.filtre("kutuphane").get("favori"))
        self._yuklendi = False

    def _ara_btn(self):
        d = IkonDugme("ara", boyut=48)
        d.bind(on_release=lambda *_: self.app.arama_ac())
        return d

    def _yenile_btn(self):
        d = IkonDugme("yenile", boyut=48)
        d.bind(on_release=lambda *_: self.yukle(taze=True))
        return d

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        self._filtreleri_ciz()
        if self._yuklendi:
            self._ciz()       # veritabanı hızlı; yerel yenileme
            return
        self.yukle()

    def durum_kaydet(self):
        oturum.filtre("kutuphane", {"sirala": self.sirala,
                                    "kategori": self.kategori,
                                    "favori": self.sadece_favori})
        oturum.kaydirma("kutuphane", self.izgara.oran())

    def durum_yukle(self):
        Clock.schedule_once(lambda dt: self.izgara.orana_git(
            1.0 - self.kaydirma_al("kutuphane")), 0.1)

    # -- veri ----------------------------------------------------------
    def yukle(self, taze: bool = False):
        if not self._yuklendi:
            self.yukleniyor_goster(iskelet=True)

        def is_():
            liste = veri.kutuphane(self.sirala, self.kategori,
                                   True if self.sadece_favori else None)
            return liste

        def bitti(liste):
            self.kayitlar = liste
            self._yuklendi = True
            self._ciz()
            self.ust.ayarla(alt_baslik=f"{len(liste)} seri")

        self.arka(is_, bitti=bitti, ad="kutuphane")

    def _filtreleri_ciz(self):
        self.filtre_kap.clear_widgets()
        for anahtar, ad in SIRALAMALAR:
            c = Cip(ad, secili=(anahtar == self.sirala))
            c.bind(on_release=lambda w, a=anahtar: self._sirala(a))
            self.filtre_kap.add_widget(c)
        if self.sadece_favori:
            c = Cip("★ Favoriler", secili=True)
            c.bind(on_release=lambda w: self._favori(False))
            self.filtre_kap.add_widget(c)

    def _sirala(self, anahtar):
        self.sirala = anahtar
        self._filtreleri_ciz()
        self.durum_kaydet()
        self.yukle()

    def _favori(self, deger):
        self.sadece_favori = deger
        self._filtreleri_ciz()
        self.durum_kaydet()
        self.yukle()

    # -- çizim ---------------------------------------------------------
    def _ciz(self):
        self._durum_temizle()
        kayitlar = getattr(self, "kayitlar", [])
        if not kayitlar:
            self.izgara.temizle()
            self.bos_goster("Kütüphanen boş",
                            "Keşfet'ten bir seri açıp yıldız düğmesine dokun.",
                            ikon="kitap",
                            aksiyon=lambda: self.app.git("kesfet"),
                            aksiyon_metni="Keşfet")
            return
        veriler = []
        for k in kayitlar:
            bolum = k.get("okunan_bolum")
            son = k.get("son_bolum")
            ilerleme = 0.0
            if bolum and son:
                try:
                    ilerleme = max(0.0, min(1.0, float(bolum) / float(son)))
                except (TypeError, ValueError, ZeroDivisionError):
                    ilerleme = 0.0
            veriler.append({
                "slug": k["slug"], "ad": k.get("ad") or k["slug"],
                "kapak": k.get("kapak") or "",
                "okunmamis": int(k.get("okunmamis") or 0),
                "ilerleme": ilerleme,
                "favori": bool(k.get("favori")),
                "alt": "Yeni bölüm" if k.get("yeni_bolum") else "",
            })
        self.izgara.ayarla(veriler)

    def tazele(self):
        self.yukle()

    # -- etkileşim -----------------------------------------------------
    def _kart_ac(self, _w, seri: dict):
        self.durum_kaydet()
        self.app.seri_ac(seri.get("slug"))

    def _kart_uzun(self, _w, seri: dict):
        self.app.kutuphane_menu(seri, self)

    def geri(self) -> bool:
        if self.kategori:
            self.kategori = ""
            self.yukle()
            return True
        return False
