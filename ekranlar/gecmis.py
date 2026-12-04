"""Geçmiş: son okunan bölümler, kaldığın yerden devam, geçmişi temizleme."""
from __future__ import annotations

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from bilesenler.denetimler import Dugme, IkonDugme
from bilesenler.kapak import CoverImage
from bilesenler.taban import BasDugme, TemaWidget
from ekranlar.taban import TabanEkran
from cekirdek import arka, oturum, veri
from tema.palet import BOSLUK, T, YARICAP, sp


def _zaman_metni(t: float) -> str:
    import time
    fark = max(0, time.time() - float(t or 0))
    if fark < 60:
        return "az önce"
    if fark < 3600:
        return f"{int(fark // 60)} dk önce"
    if fark < 86400:
        return f"{int(fark // 3600)} sa önce"
    if fark < 86400 * 7:
        return f"{int(fark // 86400)} gün önce"
    return time.strftime("%d.%m.%Y", time.localtime(t))


class _GecmisSatiri(BasDugme):
    def __init__(self, kayit: dict, kapak: str = "", on_ac=None, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(76)
        self.kayit = kayit
        self.on_ac = on_ac
        y = BoxLayout(padding=[BOSLUK["m"], BOSLUK["xs"]], spacing=BOSLUK["m"])
        k = CoverImage(kapak, oran=1.45, yaricap="xs")
        k.size_hint = (None, 1)
        k.width = dp(42)
        y.add_widget(k)
        orta = BoxLayout(orientation="vertical", spacing=dp(2))
        ad = Label(text=kayit.get("seri") or kayit.get("slug") or "",
                   font_size=sp(14), bold=True, color=T.metin, halign="left",
                   valign="middle", shorten=True)
        ad.bind(size=lambda *_: setattr(ad, "text_size", ad.size))
        orta.add_widget(ad)
        bolum = float(kayit.get("bolum") or 0)
        alt = f"Bölüm {bolum:g}"
        if kayit.get("sayfa"):
            alt += f" · sayfa {kayit['sayfa']}"
        if kayit.get("cevrimdisi"):
            alt += " · çevrimdışı"
        alt += " · " + _zaman_metni(kayit.get("zaman"))
        a = Label(text=alt, font_size=sp(11), color=T.soluk, halign="left",
                  valign="middle", shorten=True)
        a.bind(size=lambda *_: setattr(a, "text_size", a.size))
        orta.add_widget(a)
        y.add_widget(orta)
        y.add_widget(IkonDugme("ileri", boyut=40))
        self.add_widget(y)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*T.panel)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(YARICAP["s"], YARICAP["s"])] * 4)

    def on_release(self):
        if self.on_ac:
            self.on_ac(self.kayit)


class GecmisEkrani(TabanEkran):
    anahtar = "gecmis"
    baslik = "Geçmiş"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Geçmiş", geri=False,
                                   aksiyonlar=[self._temizle_btn()])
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
        self._yuklendi = False

    def _temizle_btn(self):
        d = IkonDugme("sil", boyut=48)
        d.bind(on_release=lambda *_: self.app.gecmis_temizle_onay(self))
        return d

    def ekrana_gir(self):
        self._ciz()
        Clock.schedule_once(lambda dt: self._kaydirma_uygula(), 0.1)

    def durum_kaydet(self):
        try:
            self.kaydirma_kaydet("gecmis", 1.0 - self.kaydir.scroll_y)
        except Exception:  # noqa: BLE001
            pass

    def _kaydirma_uygula(self):
        oran = self.kaydirma_al("gecmis")
        if oran:
            self.kaydir.scroll_y = 1.0 - float(oran)

    def _ciz(self):
        self._durum_temizle()
        self.icerik.clear_widgets()
        kayitlar = veri.gecmis(200)
        if not kayitlar:
            self.bos_goster("Geçmiş boş", "Okuduğun bölümler burada listelenir.",
                            ikon="gecmis")
            return
        for k in kayitlar:
            kapak = (veri.veritabani.kutuphane_al(k.get("slug") or "") or {}).get("kapak", "")
            self.icerik.add_widget(_GecmisSatiri(k, kapak, on_ac=self._ac))

    def _ac(self, kayit: dict):
        self.durum_kaydet()
        self.app.okuyucu_ac(slug=kayit.get("slug") or "",
                            bolum=float(kayit.get("bolum") or 0),
                            seri_adi=kayit.get("seri") or "",
                            bolum_adi=kayit.get("bolum_adi") or "",
                            baslangic=int(kayit.get("sayfa") or 0))

    def tazele(self):
        self._ciz()

    def geri(self) -> bool:
        return False
