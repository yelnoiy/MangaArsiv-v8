"""Arama ekranı — durum korumanın en kritik yeri.

Eski uygulamada arama sonuçları sekmeye dönünce kayboluyordu. Burada:
* `durum` (sorgu, sonuçlar, kaydırma, seçili kaynak) ekran nesnesinde tutulur;
  ekran yok edilmediği için sekme değişiminde korunur.
* Aynı bilgiler `oturum.json`'a yazılır → uygulama kapansa da geri gelir.
* Yeniden yükleme yalnızca yeni bir arama yapıldığında olur.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from bilesenler.denetimler import Cip, Dugme, IkonDugme, MetinAlani
from bilesenler.izgara import SeriGorunumu
from ekranlar.taban import TabanEkran
from cekirdek import arka, ayar, oturum, veri
from tema.palet import BOSLUK, T, sp

GECIKME = 0.45          # yazarken arama gecikmesi (sn)


class AramaEkrani(TabanEkran):
    anahtar = "arama"
    baslik = "Ara"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Ara", geri=True,
                                   aksiyonlar=[self._gorunum_btn()])
        alan = BoxLayout(size_hint_y=None, height=dp(56),
                         padding=[BOSLUK["m"], BOSLUK["xs"]])
        self.giris = MetinAlani("Seri ara (en az 2 harf)", ikon="ara")
        self.giris.on_metin = self._metin_degisti
        self.giris.on_gonder = lambda q: self.ara(q, hemen=True)
        alan.add_widget(self.giris)
        self.kok.add_widget(alan)

        self.oneriler = BoxLayout(size_hint_y=None, height=dp(44),
                                  spacing=BOSLUK["xs"],
                                  padding=[BOSLUK["m"], 0])
        self.kok.add_widget(self.oneriler)

        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.izgara = SeriGorunumu(gorunum=ayar.al("liste_gorunum"),
                                   on_kart=self._kart_ac, on_uzun=self._kart_uzun)
        self.govde.add_widget(self.izgara)

        self._zaman = None
        self._is = None
        self.sorgu = ""
        self.sonuclar: list = []
        self._arandi = False

    def _gorunum_btn(self):
        d = IkonDugme("izgara" if ayar.al("liste_gorunum") == "liste" else "liste",
                      boyut=48)
        d.bind(on_release=lambda *_: self._gorunum_degistir())
        self._gorunum_btn_ref = d
        return d

    def _gorunum_degistir(self):
        yeni = "liste" if self.izgara.gorunum == "izgara" else "izgara"
        self.izgara.gorunum_degistir(yeni)
        ayar.yaz(liste_gorunum=yeni)
        d = getattr(self, "_gorunum_btn_ref", None)
        if d:
            d.ikon = "izgara" if yeni == "liste" else "liste"

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        self._onerileri_ciz()
        if self._arandi:
            return
        son = oturum.al("son_arama") or ""
        if son and not self.giris.giris.text:
            self.giris.ayarla(son)
        Clock.schedule_once(lambda dt: self._kaydirma_uygula(), 0.05)

    def durum_kaydet(self):
        oturum.yaz(son_arama=self.sorgu or "",
                   arama_kaydirma=self.izgara.oran())

    def durum_yukle(self):
        self.sorgu = oturum.al("son_arama") or ""
        if self.sorgu:
            self.giris.giris.text = self.sorgu

    def _kaydirma_uygula(self):
        oran = oturum.al("arama_kaydirma") or 0
        if oran:
            self.izgara.orana_git(1.0 - float(oran))

    # -- öneriler ------------------------------------------------------
    def _onerileri_ciz(self):
        self.oneriler.clear_widgets()
        gecmis = ayar.al("arama_gecmisi") or []
        for q in gecmis[:6]:
            c = Cip(q)
            c.bind(on_release=lambda w, s=q: self.ara(s, hemen=True))
            self.oneriler.add_widget(c)
        if gecmis:
            d = IkonDugme("sil", boyut=36)
            d.bind(on_release=lambda *_: self._gecmisi_temizle())
            self.oneriler.add_widget(d)

    def _gecmisi_temizle(self):
        ayar.arama_gecmisi_temizle()
        self._onerileri_ciz()

    # -- arama ---------------------------------------------------------
    def _metin_degisti(self, metin: str):
        if self._zaman:
            self._zaman.cancel()
        self.sorgu = (metin or "").strip()
        if len(self.sorgu) < 2:
            self.izgara.temizle()
            self._arandi = False
            self.bos_goster("Aramaya başla", "En az 2 harf yazın ya da geçmişten seçin.",
                            ikon="ara")
            return
        self._zaman = Clock.schedule_once(lambda dt: self.ara(self.sorgu), GECIKME)

    def ara(self, sorgu: str, hemen: bool = False):
        sorgu = (sorgu or "").strip()
        if len(sorgu) < 2:
            return
        if self._is:
            self._is.iptal()
        self.sorgu = sorgu
        oturum.son_arama(sorgu)
        ayar.arama_gecmisine_ekle(sorgu)
        self._onerileri_ciz()
        self.yukleniyor_goster(iskelet=True)

        def is_():
            return veri.ara(sorgu)

        def bitti(sonuc):
            self.sonuclar = list(sonuc or [])
            self._arandi = True
            self._durum_temizle()
            self.izgara.ayarla([self._kayit(s) for s in self.sonuclar])
            if not self.sonuclar:
                self.bos_goster("Sonuç bulunamadı",
                                f"“{sorgu}” için bir şey çıkmadı. Farklı bir yazım deneyin.",
                                ikon="ara", aksiyon=self._onerileri_ciz,
                                aksiyon_metni="Öneriler")

        self._is = self.arka(is_, bitti=bitti, ad="arama")

    def _kayit(self, s) -> dict:
        return {"slug": s.slug, "ad": s.ad, "kapak": s.kapak,
                "alt": s.durum or (str(s.yil) if s.yil else "")}

    def yeniden_dene(self):
        if self.sorgu:
            self.ara(self.sorgu, hemen=True)

    # -- etkileşim -----------------------------------------------------
    def _kart_ac(self, _w, seri: dict):
        self.durum_kaydet()
        self.app.seri_ac(seri.get("slug"))

    def _kart_uzun(self, _w, seri: dict):
        self.app.seri_hizli_menu(seri)

    def geri(self) -> bool:
        if self.app and getattr(self.app, "klavye_acik", lambda: False)():
            return False
        return False
