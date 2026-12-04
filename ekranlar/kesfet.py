"""Keşfet: devam et kartı, öne çıkanlar, tür rafları ve listeler.

* Ağ yenilemesi yalnızca kullanıcı isterse (aşağı çek) ya da veri bayatsa.
* Ekrandan çıkıp dönüşte yeniden yükleme YOK; kaydırma konumu korunur.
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

from bilesenler.denetimler import Dugme, IkonDugme
from bilesenler.kapak import CoverImage
from bilesenler.seri_karti import IlerlemeCubugu, SeriKarti
from bilesenler.taban import BasDugme, TemaWidget
from ekranlar.taban import TabanEkran
from cekirdek import arka, gunluk, oturum, veri
from tema.palet import BOSLUK, T, YARICAP, sp

RAF_YUKSEKLIK = 250


class _Baslik(TemaWidget):
    """Raf başlığı: ad + 'Tümü' bağlantısı."""

    def __init__(self, baslik="", aksiyon=None, aksiyon_metni="Tümü", **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(40)
        y = BoxLayout(padding=[BOSLUK["l"], 0, BOSLUK["m"], 0])
        self.etiket = Label(text=baslik, font_size=sp(16), bold=True, color=T.metin,
                            halign="left", valign="middle", shorten=True)
        self.etiket.bind(size=lambda *_: setattr(self.etiket, "text_size", self.etiket.size))
        y.add_widget(self.etiket)
        if aksiyon:
            d = Dugme(aksiyon_metni, "sade", yukseklik=36, genislik=72)
            d.etiket.font_size = sp(12)
            d.bind(on_release=lambda *_: aksiyon())
            y.add_widget(d)
        self.add_widget(y)
        T.dinle(self.tema_uygula)

    def tema_uygula(self):
        self.etiket.color = T.metin


class _DevamKarti(BasDugme):
    """'Devam et' kartı: son okunan seri ve bölüm."""

    def __init__(self, kayit: dict, on_ac=None, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(96)
        self.kayit = kayit
        self.on_ac = on_ac
        y = BoxLayout(padding=BOSLUK["m"], spacing=BOSLUK["m"])
        self.kapak = CoverImage(kayit.get("kapak") or "", oran=1.45, yaricap="s")
        self.kapak.size_hint = (None, 1)
        self.kapak.width = dp(56)
        y.add_widget(self.kapak)
        orta = BoxLayout(orientation="vertical", spacing=dp(2))
        self.ad = Label(text=kayit.get("ad") or kayit.get("seri") or "Devam et",
                        font_size=sp(15), bold=True, color=T.metin, halign="left",
                        valign="middle", shorten=True)
        self.ad.bind(size=lambda *_: setattr(self.ad, "text_size", self.ad.size))
        orta.add_widget(self.ad)
        alt = kayit.get("alt") or ""
        self.alt = Label(text=alt, font_size=sp(12), color=T.soluk, halign="left",
                         valign="middle", shorten=True)
        self.alt.bind(size=lambda *_: setattr(self.alt, "text_size", self.alt.size))
        orta.add_widget(self.alt)
        self.cubuk = IlerlemeCubugu(3)
        self.cubuk.deger = float(kayit.get("ilerleme") or 0)
        orta.add_widget(self.cubuk)
        y.add_widget(orta)
        d = IkonDugme("ileri", boyut=44, tur="dolu")
        y.add_widget(d)
        self.add_widget(y)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def tema_uygula(self):
        self._ciz()
        self.ad.color = T.metin
        self.alt.color = T.soluk

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*T.panel)
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(YARICAP["m"], YARICAP["m"])] * 4)
            Color(*T.cizgi)
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height,
                                    YARICAP["m"]), width=dp(1))

    def on_release(self):
        if self.on_ac:
            self.on_ac(self.kayit)


class KesfetEkrani(TabanEkran):
    anahtar = "kesfet"
    baslik = "Keşfet"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Keşfet", alt_baslik="Mangitto",
                                   aksiyonlar=[self._arama_btn(), self._liste_btn()])
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.kaydir = ScrollView(do_scroll_x=False)
        self.icerik = BoxLayout(orientation="vertical", size_hint_y=None,
                                padding=[0, BOSLUK["s"], 0, BOSLUK["xl"]],
                                spacing=BOSLUK["xs"])
        self.icerik.bind(minimum_height=self.icerik.setter("height"))
        self.kaydir.add_widget(self.icerik)
        self.govde.add_widget(self.kaydir)
        self._veri = None
        self._yuklendi = False

    def _arama_btn(self):
        d = IkonDugme("ara", boyut=48)
        d.bind(on_release=lambda *_: self.app.arama_ac())
        return d

    def _liste_btn(self):
        d = IkonDugme("liste", boyut=48)
        d.bind(on_release=lambda *_: self.app.gezinme.ac("listeler", {}))
        return d

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        self._devam_karti()
        if self._yuklendi and self._veri:
            return          # geri dönüşte yeniden yükleme yok
        self.yukle()

    def durum_kaydet(self):
        try:
            self.kaydirma_kaydet("kesfet", 1.0 - self.kaydir.scroll_y)
        except Exception:  # noqa: BLE001
            pass

    def durum_yukle(self):
        Clock.schedule_once(lambda dt: self._kaydirma_uygula(), 0.05)

    def _kaydirma_uygula(self):
        try:
            self.kaydir.scroll_y = 1.0 - self.kaydirma_al("kesfet")
        except Exception:  # noqa: BLE001
            pass

    # -- veri ----------------------------------------------------------
    def yukle(self, taze: bool = False):
        if not self._yuklendi:
            self.yukleniyor_goster(iskelet=True)

        def is_():
            return veri.ana_sayfa(taze=taze)

        def bitti(d):
            self._veri = d
            self._yuklendi = True
            self._ciz()

        self.arka(is_, bitti=bitti, ad="ana-sayfa")

    def yeniden_dene(self):
        self.yukle(taze=True)

    # -- çizim ---------------------------------------------------------
    def _devam_karti(self):
        if getattr(self, "_devam", None) is not None and self._devam.parent:
            self._devam.parent.remove_widget(self._devam)
        self._devam = None
        gecmis = veri.devam_eden()
        if not gecmis:
            return
        kayit = {
            "slug": gecmis.get("slug"), "ad": gecmis.get("seri"),
            "kapak": (veri.veritabani.kutuphane_al(gecmis.get("slug") or "") or {}).get("kapak", ""),
            "alt": f"Bölüm {gecmis.get('bolum'):g}" + (f" · sayfa {gecmis.get('sayfa')}"
                                                       if gecmis.get("sayfa") else ""),
            "ilerleme": (float(gecmis.get("sayfa") or 0) / float(gecmis.get("toplam") or 1))
            if gecmis.get("toplam") else 0.0,
            "bolum": gecmis.get("bolum"),
        }
        self._devam = _DevamKarti(kayit, on_ac=self._devam_ac)
        self.icerik.add_widget(self._devam, index=0) if self.icerik.children else \
            self.icerik.add_widget(self._devam)

    def _devam_ac(self, kayit):
        self.app.seri_ac(kayit.get("slug"), devam=True)

    def _ciz(self):
        self._durum_temizle()
        self.icerik.clear_widgets()
        d = self._veri or {}
        raflar = d.get("raflar") or []
        if not raflar:
            self.bos_goster("İçerik gelmedi", "Bağlantıyı denetleyip yeniden deneyin.",
                            aksiyon=self.yeniden_dene, aksiyon_metni="Yenile")
            return
        self._devam_karti()
        for raf in raflar:
            self.icerik.add_widget(_Baslik(raf.get("baslik") or "Raf"))
            self.icerik.add_widget(self._raf(raf.get("seriler") or []))

    def _raf(self, seriler: list) -> ScrollView:
        sv = ScrollView(size_hint_y=None, height=dp(RAF_YUKSEKLIK),
                        do_scroll_y=False, do_scroll_x=True,
                        scroll_type=["content"], bar_width=0)
        kutu = BoxLayout(orientation="horizontal", size_hint_x=None,
                         spacing=BOSLUK["s"], padding=[BOSLUK["l"], 0])
        kutu.bind(minimum_width=kutu.setter("width"))
        gen = dp(112)
        for s in seriler[:20]:
            kart = SeriKarti({"slug": s.slug, "ad": s.ad, "kapak": s.kapak})
            kart.size_hint = (None, None)
            kart.width = gen
            kart.height = gen * 1.45 + dp(34) + dp(16) + dp(3) + BOSLUK["xs"] * 3
            kart.on_kart = lambda w, sd: self.app.seri_ac(sd.get("slug"))
            kutu.add_widget(kart)
        sv.add_widget(kutu)
        return sv
