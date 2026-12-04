"""İndirilenler: kuyruk, duraklat/devam/iptal, ilerleme, depolama kullanımı,
CBZ dışa aktarma, boş alan uyarısı ve yerel (SAF) dosya açma.

Kuyruk SQLite'ta tutulduğu için uygulama kapansa da işler durur; açılışta
`IndirmeMotoru.baslat()` ile devam eder.
"""
from __future__ import annotations

import os

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from bilesenler.denetimler import Dugme, IkonDugme
from bilesenler.seri_karti import IlerlemeCubugu
from bilesenler.taban import BasDugme, TemaWidget
from ekranlar.taban import TabanEkran
from cekirdek import ag, android, arka, ayar, depo, gunluk, veri, veritabani as db
from servisler import indirme
from tema.palet import BOSLUK, T, YARICAP, sp

DURUM_METIN = {"kuyruk": "Kuyrukta", "indiriliyor": "İndiriliyor",
               "duraklatildi": "Duraklatıldı", "tamam": "Tamam",
               "hata": "Hata", "iptal": "İptal"}


class _IsSatiri(TemaWidget):
    """Tek indirme işi: ad, durum, ilerleme, hızlı eylemler."""

    def __init__(self, kayit: dict, motor: indirme.IndirmeMotoru, on_ac=None, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(76)
        self.kayit = kayit
        self.motor = motor
        self.on_ac = on_ac
        y = BoxLayout(padding=[BOSLUK["m"], BOSLUK["xs"]], spacing=BOSLUK["xs"])
        orta = BoxLayout(orientation="vertical", spacing=dp(3))
        self.ad = Label(text=f"{kayit.get('seri') or kayit['slug']} · Bölüm "
                             f"{float(kayit['bolum']):g}",
                        font_size=sp(13), bold=True, color=T.metin, halign="left",
                        valign="middle", shorten=True)
        self.ad.bind(size=lambda *_: setattr(self.ad, "text_size", self.ad.size))
        orta.add_widget(self.ad)
        self.durum = Label(text=self._durum_metni(), font_size=sp(11), color=T.soluk,
                           halign="left", valign="middle")
        self.durum.bind(size=lambda *_: setattr(self.durum, "text_size", self.durum.size))
        orta.add_widget(self.durum)
        self.cubuk = IlerlemeCubugu(3)
        self.cubuk.deger = float(kayit.get("ilerleme") or 0)
        orta.add_widget(self.cubuk)
        y.add_widget(orta)
        self.btn = IkonDugme(self._ikon(), boyut=44)
        self.btn.bind(on_release=lambda *_: self._eylem())
        y.add_widget(self.btn)
        self.add_widget(y)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def _durum_metni(self) -> str:
        d = self.kayit.get("durum") or "kuyruk"
        metin = DURUM_METIN.get(d, d)
        if d == "indiriliyor" and self.kayit.get("sayfa_toplam"):
            metin += f" · {self.kayit.get('sayfa') or 0}/{self.kayit['sayfa_toplam']}"
        if self.kayit.get("boyut"):
            metin += " · " + depo.boyut_metni(self.kayit["boyut"])
        if self.kayit.get("hata"):
            metin += " · " + str(self.kayit["hata"])[:40]
        return metin

    def _ikon(self) -> str:
        d = self.kayit.get("durum")
        if d == "tamam":
            return "kitap-acik"
        if d == "indiriliyor":
            return "kapat"
        return "indir"

    def _eylem(self):
        d = self.kayit.get("durum")
        if d == "tamam" and self.on_ac:
            self.on_ac(self.kayit)
        elif d == "indiriliyor":
            self.motor.duraklat()
        else:
            self.motor.devam()

    def tema_uygula(self):
        self._ciz()
        self.ad.color = T.metin
        self.durum.color = T.soluk

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*T.panel)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(YARICAP["s"], YARICAP["s"])] * 4)


class IndirilenlerEkrani(TabanEkran):
    anahtar = "indirilenler"
    baslik = "İndirmeler"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("İndirmeler", geri=False,
                                   aksiyonlar=[self._dosya_btn()])
        self.depolama_kap = TemaWidget(size_hint_y=None, height=dp(64))
        self.kok.add_widget(self.depolama_kap)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.kaydir = ScrollView(do_scroll_x=False)
        self.icerik = BoxLayout(orientation="vertical", size_hint_y=None,
                                spacing=BOSLUK["xs"],
                                padding=[BOSLUK["m"], BOSLUK["xs"], BOSLUK["m"],
                                         BOSLUK["xl"]])
        self.icerik.bind(minimum_height=self.icerik.setter("height"))
        self.kaydir.add_widget(self.icerik)
        self.govde.add_widget(self.kaydir)
        self._olay = None
        indirme.MOTOR.dinle(self._degisti)

    def _dosya_btn(self):
        d = IkonDugme("klasor", boyut=48)
        d.bind(on_release=lambda *_: self._yerel_dosya())
        return d

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        self._ciz()
        if self._olay is None:
            self._olay = Clock.schedule_interval(lambda dt: self._ciz(), 1.0)
        self._depolama_ciz()

    def gorunur(self, evet: bool):
        if not evet and self._olay is not None:
            self._olay.cancel()
            self._olay = None

    def durum_kaydet(self):
        try:
            self.kaydirma_kaydet("indirilenler", 1.0 - self.kaydir.scroll_y)
        except Exception:  # noqa: BLE001
            pass

    def _degisti(self):
        Clock.schedule_once(lambda dt: self._ciz(), 0)

    # -- çizim ---------------------------------------------------------
    def _depolama_ciz(self):
        self.depolama_kap.clear_widgets()
        d = indirme.MOTOR.depolama()
        k = BoxLayout(padding=[BOSLUK["l"], BOSLUK["s"]], spacing=BOSLUK["s"])
        lbl = Label(text=f"Depolama: {d['metin']} · Boş alan: {d['bos_mb']} MB",
                    font_size=sp(12), color=T.soluk, halign="left", valign="middle")
        k.add_widget(lbl)
        if 0 <= d["bos_mb"] < int(ayar.al("depolama_uyari_mb") or 500):
            u = Label(text="⚠ Boş alan azalıyor", font_size=sp(11), color=T.uyari,
                      halign="right", valign="middle", size_hint_x=None, width=dp(150))
            k.add_widget(u)
        self.depolama_kap.add_widget(k)

    def _ciz(self):
        self._durum_temizle()
        self.icerik.clear_widgets()
        kayitlar = db.indirmeler()
        if not kayitlar:
            self.bos_goster("İndirilen bölüm yok",
                            "Bir seri açıp 'Bölüm seç' ile çevrimdışı okumaya hazırla.",
                            ikon="indir")
            return
        # üstte eylem satırı
        eylem = BoxLayout(size_hint_y=None, height=dp(44), spacing=BOSLUK["s"])
        d1 = Dugme("Hepsini duraklat", "cizgi", yukseklik=40)
        d1.bind(on_release=lambda *_: indirme.MOTOR.duraklat())
        d2 = Dugme("Devam et", "dolgu", yukseklik=40)
        d2.bind(on_release=lambda *_: indirme.MOTOR.devam())
        eylem.add_widget(d1)
        eylem.add_widget(d2)
        self.icerik.add_widget(eylem)
        for k in kayitlar:
            self.icerik.add_widget(_IsSatiri(k, indirme.MOTOR, on_ac=self._ac))

    # -- eylemler ------------------------------------------------------
    def _ac(self, kayit: dict):
        yol = kayit.get("yol") or indirme.cbz_yolu(kayit["slug"], kayit["bolum"])
        if not os.path.exists(yol):
            self.app.bildir("Dosya bulunamadı", "hata")
            return
        self.app.okuyucu_ac(slug=kayit["slug"], bolum=float(kayit["bolum"]),
                            seri_adi=kayit.get("seri") or "", yol=yol,
                            cevrimdisi=True)

    def _yerel_dosya(self):
        android.secim_geri_cagrisi(self._dosya_secildi)
        if not android.dosya_sec(tipler=("application/zip", "application/octet-stream",
                                         "image/*")):
            self.app.bildir("Dosya seçici açılamadı", "hata")

    def _dosya_secildi(self, yollar):
        if not yollar:
            return
        yol = yollar[0] if isinstance(yollar, (list, tuple)) else yollar
        self.app.yerel_dosya_ac(yol)

    def geri(self) -> bool:
        return False
