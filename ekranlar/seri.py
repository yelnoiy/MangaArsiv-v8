"""Seri detay: büyük kapak, özet (aç/kapat), türler, bölüm listesi
(okundu/okunmadı, çevrimdışı durumu), "Devam et" ve "İndir" butonları.

Bölüm listesi 60'lık partiler hâlinde eklenir (uzun serilerde donma yok).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from bilesenler.denetimler import Cip, Dugme, IkonDugme
from bilesenler.kapak import CoverImage
from bilesenler.seri_karti import IlerlemeCubugu
from bilesenler.taban import BasDugme, TemaWidget
from ekranlar.taban import TabanEkran
from cekirdek import arka, gunluk, oturum, veri, veritabani as db
from servisler import indirme
from tema.palet import BOSLUK, T, YARICAP, sp


class BolumSatiri(BasDugme):
    """Tek bölüm satırı: no, fansub, okundu işareti, çevrimdışı simgesi."""

    def __init__(self, bolum, okundu=False, yerel=False, kayitli=False, on_ac=None,
                 on_uzun=None, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(52)
        self.bolum = bolum
        self.on_ac = on_ac
        self.on_uzun = on_uzun
        y = BoxLayout(padding=[BOSLUK["l"], 0, BOSLUK["s"], 0], spacing=BOSLUK["s"])
        self.no = Label(text=f"Bölüm {bolum.anahtar}", font_size=sp(14),
                        color=T.metin if not okundu else T.soluk, bold=not okundu,
                        halign="left", valign="middle")
        y.add_widget(self.no)
        if bolum.fansub:
            f = Label(text=bolum.fansub, font_size=sp(10), color=T.cok_soluk,
                      halign="left", valign="middle", shorten=True)
            y.add_widget(f)
        if yerel:
            y.add_widget(Label(text="✓", font_size=sp(12), color=T.ok,
                               size_hint_x=None, width=dp(20)))
        if kayitli:
            y.add_widget(Label(text="↓", font_size=sp(12), color=T.vurgu,
                               size_hint_x=None, width=dp(20)))
        self.okundu = okundu
        self.add_widget(y)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def tema_uygula(self):
        self._ciz()
        self.no.color = T.metin if not self.okundu else T.soluk

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*(T.panel2 if self.okundu else T.panel))
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(YARICAP["s"], YARICAP["s"])] * 4)

    def on_release(self):
        if self.on_ac:
            self.on_ac(self.bolum)


class SeriEkrani(TabanEkran):
    anahtar = "seri"
    baslik = "Seri"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Seri", geri=True,
                                   aksiyonlar=[self._kutuphane_btn()])
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.kaydir = ScrollView(do_scroll_x=False)
        self.icerik = BoxLayout(orientation="vertical", size_hint_y=None,
                                spacing=BOSLUK["xs"],
                                padding=[0, 0, 0, BOSLUK["xl"]])
        self.icerik.bind(minimum_height=self.icerik.setter("height"))
        self.kaydir.add_widget(self.icerik)
        self.govde.add_widget(self.kaydir)

        self.seri = None
        self.bolumler = []
        self._kuruldu = False
        self._son_bolum = None
        self._acik_ozet = False
        self._parti = 60

    def _kutuphane_btn(self):
        d = IkonDugme("yildiz", boyut=48)
        d.bind(on_release=lambda *_: self._kutuphane_degistir())
        self._kutup_btn = d
        return d

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        slug = self.arguman.get("slug") or ""
        if not slug:
            self.hata_goster("Seri bulunamadı")
            return
        if self._kuruldu and self.seri and self.seri.slug == slug:
            self._kutup_btn_durum()
            return
        self._kuruldu = True
        self.yukle(slug)

    def durum_kaydet(self):
        try:
            self.kaydirma_kaydet(f"seri:{self.seri.slug if self.seri else ''}",
                                 1.0 - self.kaydir.scroll_y)
        except Exception:  # noqa: BLE001
            pass

    def durum_yukle(self):
        Clock.schedule_once(lambda dt: self._kaydirma_uygula(), 0.1)

    def _kaydirma_uygula(self):
        slug = self.arguman.get("slug") or ""
        oran = self.kaydirma_al(f"seri:{slug}")
        if oran:
            self.kaydir.scroll_y = 1.0 - float(oran)

    # -- veri ----------------------------------------------------------
    def yukle(self, slug: str, taze: bool = False):
        self.yukleniyor_goster(iskelet=False)

        def is_():
            s = veri.seri(slug, taze=taze)
            try:
                bl = veri.bolumler(slug, taze=taze)
            except Exception:  # noqa: BLE001
                bl = []
            return s, bl

        def bitti(sonuc):
            self.seri, self.bolumler = sonuc
            self.ust.ayarla(self.seri.ad, " · ".join(self.seri.turler[:3]))
            self._ciz()
            self._kaydirma_uygula()

        self.arka(is_, bitti=bitti, ad="seri")

    def yeniden_dene(self):
        self._kuruldu = False
        self.ekrana_gir()

    # -- çizim ---------------------------------------------------------
    def _ciz(self):
        self._durum_temizle()
        self.icerik.clear_widgets()
        s = self.seri
        if not s:
            return
        # üst blok: kapak + bilgi
        ust = BoxLayout(size_hint_y=None, height=dp(220), padding=BOSLUK["l"],
                        spacing=BOSLUK["l"])
        kap = CoverImage(s.kapak, oran=1.45, yaricap="m")
        kap.size_hint = (None, 1)
        kap.width = dp(140)
        ust.add_widget(kap)
        bilgi = BoxLayout(orientation="vertical", spacing=BOSLUK["xs"])
        ad = Label(text=s.ad, font_size=sp(19), bold=True, color=T.metin,
                   halign="left", valign="top")
        ad.bind(size=lambda *_: setattr(ad, "text_size", ad.size))
        bilgi.add_widget(ad)
        alt = " · ".join(x for x in (s.durum, str(s.yil) if s.yil else "") if x)
        if s.puan:
            alt += f" · ⭐ {s.puan / 10:.1f}" if s.puan > 10 else f" · ⭐ {s.puan:g}"
        a = Label(text=alt, font_size=sp(12), color=T.soluk, halign="left",
                  valign="top", size_hint_y=None, height=dp(18))
        a.bind(size=lambda *_: setattr(a, "text_size", a.size))
        bilgi.add_widget(a)
        # butonlar
        dugmeler = BoxLayout(size_hint_y=None, height=dp(44), spacing=BOSLUK["s"])
        self.devam = Dugme("Devam et" if veri.konum(s.slug) else "Okumaya başla",
                           "dolgu", yukseklik=44)
        self.devam.bind(on_release=lambda *_: self._devam())
        dugmeler.add_widget(self.devam)
        self.indir = Dugme("Bölüm seç", "cizgi", yukseklik=44)
        self.indir.bind(on_release=lambda *_: self._indirme_sec())
        dugmeler.add_widget(self.indir)
        bilgi.add_widget(dugmeler)
        bilgi.add_widget(Widget())
        ust.add_widget(bilgi)
        self.icerik.add_widget(ust)

        # özet
        if s.ozet:
            self._ozet_kutu = BasDugme(size_hint_y=None, height=dp(66))
            self._ozet_lbl = Label(text=s.ozet, font_size=sp(13), color=T.soluk,
                                   halign="left", valign="top",
                                   shorten=True, shorten_from="right")
            self._ozet_lbl.bind(size=lambda *_: setattr(self._ozet_lbl, "text_size",
                                                        (self._ozet_lbl.width, None)))
            self._ozet_kutu.add_widget(self._ozet_lbl)
            self._ozet_kutu.bind(on_release=lambda *_: self._ozet_degistir())
            self.icerik.add_widget(self._ozet_kutu)

        # türler
        if s.turler:
            tur_kutu = BoxLayout(size_hint_y=None, height=dp(36), spacing=BOSLUK["xs"],
                                 padding=[BOSLUK["l"], 0])
            for t in s.turler[:8]:
                tur_kutu.add_widget(Cip(str(t)))
            self.icerik.add_widget(tur_kutu)

        # bölüm başlığı
        bas = TemaWidget(size_hint_y=None, height=dp(40))
        lbl = Label(text=f"Bölümler ({len(self.bolumler)})", font_size=sp(15),
                    bold=True, color=T.metin, halign="left", valign="middle",
                    padding=[BOSLUK["l"], 0])
        bas.add_widget(lbl)
        self.icerik.add_widget(bas)

        if not self.bolumler:
            self.icerik.add_widget(Label(text="Bölüm bulunamadı", font_size=sp(13),
                                         color=T.soluk, size_hint_y=None, height=dp(60)))
        else:
            self._liste_kap = BoxLayout(orientation="vertical", size_hint_y=None,
                                        spacing=dp(2), padding=[BOSLUK["m"], 0])
            self._liste_kap.bind(minimum_height=self._liste_kap.setter("height"))
            self.icerik.add_widget(self._liste_kap)
            self._parti_ekle(0)

    def _ozet_degistir(self):
        self._acik_ozet = not self._acik_ozet
        self._ozet_kutu.height = dp(200) if self._acik_ozet else dp(66)
        self._ozet_lbl.shorten = not self._acik_ozet

    def _parti_ekle(self, baslangic: int):
        konum = veri.konum(self.seri.slug)
        okunan = float(konum["bolum"]) if konum else None
        indirilenler = {float(k["bolum"]) for k in db.indirmeler()
                        if k["slug"] == self.seri.slug and k["durum"] == "tamam"}
        parca = self.bolumler[baslangic:baslangic + self._parti]
        for b in parca:
            satir = BolumSatiri(
                b,
                okundu=(okunan is not None and b.no < okunan),
                kayitli=(b.no in indirilenler),
                on_ac=self._bolum_ac,
                on_uzun=self._bolum_uzun,
            )
            self._liste_kap.add_widget(satir)
        if baslangic + self._parti < len(self.bolumler):
            Clock.schedule_once(lambda dt: self._parti_ekle(baslangic + self._parti), 0.05)

    # -- eylemler ------------------------------------------------------
    def _devam(self):
        if not self.seri:
            return
        konum = veri.konum(self.seri.slug)
        if konum:
            self._bolum_ac_ozel(float(konum["bolum"]), int(konum["sayfa"] or 0))
        elif self.bolumler:
            self._bolum_ac(min(self.bolumler, key=lambda b: b.no))

    def _bolum_ac(self, bolum):
        self._bolum_ac_ozel(bolum.no, None)

    def _bolum_ac_ozel(self, no: float, sayfa):
        self.durum_kaydet()
        s = self.seri
        bl = next((b for b in self.bolumler if abs(b.no - no) < 1e-6), None)
        adi = f"Bölüm {no:g}"
        self.app.okuyucu_ac(slug=s.slug, bolum=no, seri_adi=s.ad, bolum_adi=adi,
                            baslangic=sayfa, sonraki=self._sonraki(no))

    def _sonraki(self, no: float):
        daha = [b for b in self.bolumler if b.no > no]
        if not daha:
            return None
        sonraki = min(daha, key=lambda b: b.no)
        return lambda: self._bolum_ac_ozel(sonraki.no, None)

    def _bolum_uzun(self, bolum):
        self.app.bolum_menu(self.seri, bolum, self._indir_tek)

    def _indir_tek(self, bolumler):
        if not self.seri:
            return
        adlar = {str(b.no): f"Bölüm {b.no:g}" for b in self.bolumler}
        n = indirme.MOTOR.kuyruga_ekle(self.seri.slug, self.seri.ad,
                                       [b.no for b in bolumler], adlar)
        self.app.bildir(f"{n} bölüm indirme kuyruğuna eklendi", "ok")

    def _indirme_sec(self):
        if not self.seri:
            return
        self.app.indirme_secimi(self.seri, self.bolumler, self._indir_tek)

    def _kutuphane_degistir(self):
        if not self.seri:
            return
        if veri.kutuphanede_mi(self.seri.slug):
            veri.kutuphaneden_cikar(self.seri.slug)
            self.app.bildir("Kütüphaneden çıkarıldı")
        else:
            veri.kutuphaneye_ekle(self.seri)
            self.app.bildir("Kütüphaneye eklendi", "ok")
        self._kutup_btn_durum()
        self.app.kutuphane_tazele()

    def _kutup_btn_durum(self):
        try:
            self._kutup_btn.tur = "dolu" if veri.kutuphanede_mi(self.seri.slug) else "sade"
            self._kutup_btn._ciz()
        except Exception:  # noqa: BLE001
            pass

    def geri(self) -> bool:
        return False
