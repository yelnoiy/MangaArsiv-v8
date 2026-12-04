"""Ortak denetimler: metin alanı, düğme, anahtar, seçici, çip, sekme çubuğu,
üst başlık, bildirim (snackbar), diyalog ve alt sayfa.

Hepsi `tema.palet.T` üzerinden renk okur; `T.dinle` ile tema değişince kendini
yeniler. KivyMD varsa düğme/alan görünümü KivyMD'ye yakın (dolgu, yuvarlak),
yoksa saf Kivy ile aynı ölçülerde çizilir.
"""
from __future__ import annotations

from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from bilesenler.taban import BasDugme, TemaBox, TemaWidget, md_ikon_adi
from tema.palet import BOSLUK, DOKUNMA_MIN, HAREKET, T, YARICAP, karistir, sp


# ---------------------------------------------------------------- düğmeler
class Dugme(BasDugme):
    """Dolgu / çizgi / sade üç görünüm; yükseklik varsayılan 44 dp."""

    def __init__(self, metin="", tur="dolgu", ikon=None, yukseklik=44,
                 genislik=None, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(max(DOKUNMA_MIN / 2, yukseklik))
        if genislik:
            self.size_hint_x = None
            self.width = dp(genislik)
        self.tur = tur
        self.ikon = ikon
        self.etiket = Label(text=metin, font_size=sp(14), bold=True,
                            halign="center", valign="middle")
        self.add_widget(self.etiket)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        r = YARICAP["tam"] if self.height >= dp(36) else YARICAP["s"]
        self.canvas.before.clear()
        with self.canvas.before:
            if self.tur == "dolgu":
                Color(*T.vurgu)
            elif self.tur == "yumusak":
                Color(*T.vurgu_yumusak)
            elif self.tur == "cizgi":
                Color(*T.panel2)
            else:
                Color(0, 0, 0, 0)
            RoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 4)
            if self.tur == "cizgi":
                Color(*T.cizgi2)
                Line(rounded_rectangle=(self.x, self.y, self.width, self.height, r),
                     width=dp(1.2))
        if self.tur == "dolgu":
            self.etiket.color = T.vurgu_metin
        elif self.tur == "yumusak":
            self.etiket.color = T.vurgu
        else:
            self.etiket.color = T.metin
        self.etiket.text_size = self.size

    def ayarla(self, metin=None, tur=None):
        if metin is not None:
            self.etiket.text = metin
        if tur is not None:
            self.tur = tur
        self._ciz()


IKONLAR = {
    "menu": (0.0, 0.0), "geri": (-0.35, 0.0), "ileri": (0.35, 0.0),
    "ara": (0.0, -0.25), "liste": (0.0, -0.15), "izgara": (0.0, 0.15),
    "kitap": (0.0, -0.35), "indir": (0.0, -0.5), "gecmis": (-0.35, -0.2),
    "yildiz": (0.0, 0.25), "sil": (0.0, -0.3), "yenile": (0.0, 0.35),
    "klasor": (0.0, -0.2), "kapat": (0.0, -0.45), "ayar": (0.0, 0.1),
    "sol": (-0.45, 0.0), "sag": (0.45, 0.0), "parlak": (0.0, 0.4),
    "damla": (0.0, 0.3), "kitap-acik": (0.0, -0.3), "hata": (0.0, -0.4),
    "bos": (0.0, 0.0),
}


class IkonDugme(BasDugme):
    """Daire/sade ikon düğmesi (≥ 48 dp dokunma alanı)."""

    def __init__(self, ikon="menu", boyut=48, tur="sade", **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.size = (dp(boyut), dp(boyut))
        self.ikon = ikon
        self.tur = tur
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        with self.canvas:
            if self.tur == "dolu":
                Color(*T.vurgu_yumusak)
                RoundedRectangle(pos=self.pos, size=self.size,
                                 radius=[(self.width / 2, self.width / 2)] * 4)
            Color(*(T.metin if self.tur != "dolu" else T.vurgu))
            yaricap = min(self.width, self.height) * 0.22
            Line(circle=(self.center_x, self.center_y, yaricap), width=dp(1.6))
            # ikon adına göre çemberin içinde küçük bir işaret (glif yok, vektör)
            dx, dy = IKONLAR.get(self.ikon, (0.0, 0.0))
            Line(points=[self.center_x + yaricap * dx - yaricap * 0.22,
                         self.center_y + yaricap * dy,
                         self.center_x + yaricap * dx + yaricap * 0.22,
                         self.center_y + yaricap * dy], width=dp(2.2))


# ---------------------------------------------------------------- metin alanı
class MetinAlani(TemaWidget):
    """Yuvarlatılmış arama/metin alanı; `on_metin` değişince tetiklenir."""

    metin = StringProperty("")

    def __init__(self, ipucu="Ara", ikon="ara", temizle=True, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(48)
        self.ipucu = ipucu
        self.on_metin = None
        self.on_gonder = None
        self._odak = False
        self.giris = TextInput(text="", hint_text=ipucu, multiline=False,
                               background_color=(0, 0, 0, 0), foreground_color=T.metin,
                               cursor_color=T.vurgu, hint_text_color=T.cok_soluk,
                               padding=[dp(40), dp(13), dp(40), dp(10)],
                               font_size=sp(15), write_tab=False,
                               background_normal="", background_active="")
        self.add_widget(self.giris)
        self.giris.bind(text=self._degisti, focus=self._odaklandi)
        self.giris.bind(on_text_validate=lambda *_: self.on_gonder and self.on_gonder(self.giris.text))
        self._temizle_btn = IkonDugme("kapat", boyut=36)
        self._temizle_btn.size_hint = (None, None)
        self._temizle_btn.opacity = 0
        self._temizle_btn.bind(on_release=lambda *_: self.ayarla(""))
        self.add_widget(self._temizle_btn)
        self.bind(pos=self._yerles, size=self._yerles)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def _yerles(self, *_):
        self.giris.pos = self.pos
        self.giris.size = self.size
        self._temizle_btn.pos = (self.right - dp(44), self.center_y - dp(18))

    def _odaklandi(self, _w, deger):
        self._odak = deger
        self._ciz()

    def _degisti(self, _w, deger):
        self.metin = deger
        self._temizle_btn.opacity = 1 if deger else 0
        if self.on_metin:
            self.on_metin(deger)

    def ayarla(self, metin: str):
        self.giris.text = metin or ""
        if metin:
            self.giris.focus = True

    def tema_uygula(self):
        self.giris.foreground_color = T.metin
        self.giris.hint_text_color = T.cok_soluk
        self.giris.cursor_color = T.vurgu
        self._ciz()

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*(T.panel2 if not self._odak else T.panel3))
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(self.height / 2, self.height / 2)] * 4)
            Color(*(T.vurgu if self._odak else T.cizgi))
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height,
                                    self.height / 2), width=dp(1.2))


# ---------------------------------------------------------------- anahtar
class Anahtar(BasDugme):
    """Açma/kapama anahtarı; `aktif` özelliği ve `on_degis` olayı."""

    aktif = BooleanProperty(False)

    def __init__(self, aktif=False, on_degis=None, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.size = (dp(50), dp(30))
        self.aktif = bool(aktif)
        self.on_degis = on_degis
        self._t = 1.0 if aktif else 0.0
        self.bind(pos=self._ciz, size=self._ciz)
        self.bind(on_release=self._cevir)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def _cevir(self, *_):
        self.aktif = not self.aktif
        self._t = 1.0 if self.aktif else 0.0
        self._ciz()
        if self.on_degis:
            self.on_degis(self.aktif)

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        h = self.height
        with self.canvas:
            Color(*(karistir(T.cizgi2, T.vurgu, self._t)))
            RoundedRectangle(pos=self.pos, size=self.size, radius=[(h / 2, h / 2)] * 4)
            Color(*(T.beyaz if self._t > 0.5 else T.soluk))
            r = h / 2 - dp(3)
            cx = self.x + (self.width - h / 2 if self.aktif else h / 2)
            from kivy.graphics import Ellipse
            Ellipse(pos=(cx - r, self.center_y - r), size=(r * 2, r * 2))


# ---------------------------------------------------------------- çip
class Cip(BasDugme):
    """Seçilebilir etiket (tür, filtre)."""

    secili = BooleanProperty(False)

    def __init__(self, metin="", secili=False, on_sec=None, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.secili = secili
        self.on_sec = on_sec
        self.etiket = Label(text=metin, font_size=sp(12), halign="center",
                            valign="middle")
        self.add_widget(self.etiket)
        self.bind(pos=self._yerles, size=self._yerles)
        Clock.schedule_once(lambda dt: self._olcu(), 0)
        T.dinle(self.tema_uygula)
        self.tema_uygula()

    def _olcu(self):
        self.etiket.texture_update()
        self.width = self.etiket.texture_size[0] + dp(24)
        self.height = dp(32)
        self._yerles()

    def _yerles(self, *_):
        self.etiket.pos = self.pos
        self.etiket.size = self.size

    def tema_uygula(self):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*(T.vurgu_yumusak if self.secili else T.panel2))
            RoundedRectangle(pos=self.pos, size=self.size,
                             radius=[(self.height / 2, self.height / 2)] * 4)
            Color(*(T.vurgu if self.secili else T.cizgi))
            Line(rounded_rectangle=(self.x, self.y, self.width, self.height,
                                    self.height / 2), width=dp(1))
        self.etiket.color = T.vurgu if self.secili else T.soluk

    def _cevir(self):
        pass

    def on_release(self):
        self.secili = not self.secili
        self.tema_uygula()
        if self.on_sec:
            self.on_sec(self, self.secili)


# ---------------------------------------------------------------- seçici satır
class AyarSatiri(BasDugme):
    """Ayarlar listesindeki tek satır: başlık, açıklama, sağda değer/anahtar."""

    def __init__(self, baslik="", aciklama="", sag=None, ikon=None, on_bas=None,
                 **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(64) if aciklama else dp(52)
        self.on_bas = on_bas
        kutu = BoxLayout(orientation="vertical", padding=[0, BOSLUK["xs"]],
                         spacing=dp(1))
        self.baslik = Label(text=baslik, font_size=sp(15), color=T.metin,
                            halign="left", valign="bottom")
        self.baslik.bind(size=lambda *_: setattr(self.baslik, "text_size", self.baslik.size))
        kutu.add_widget(self.baslik)
        self.aciklama = None
        if aciklama:
            self.aciklama = Label(text=aciklama, font_size=sp(12), color=T.soluk,
                                  halign="left", valign="top")
            self.aciklama.bind(size=lambda *_: setattr(self.aciklama, "text_size",
                                                       self.aciklama.size))
            kutu.add_widget(self.aciklama)
        self.add_widget(kutu)
        self.sag = sag
        if sag is not None:
            sag.size_hint = (None, None)
            if isinstance(sag, Anahtar):
                sag.size = (dp(50), dp(30))
                sag.pos_hint = {"center_y": 0.5}
            self.add_widget(sag)
        self._cizgi = None
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def _ciz(self, *_):
        pass

    def tema_uygula(self):
        self.baslik.color = T.metin
        if self.aciklama:
            self.aciklama.color = T.soluk

    def on_release(self):
        if self.on_bas and not isinstance(self.sag, Anahtar):
            self.on_bas()


# ---------------------------------------------------------------- bildirim
class Bildirim(FloatLayout):
    """Alt ortada beliren kısa mesaj (snackbar). `goster()` ile çağrılır."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self._zaman = None
        self.kutu = None

    def goster(self, metin: str, tur: str = "bilgi", sure: float = 2.6):
        self.clear_widgets()
        renk = {"bilgi": T.panel3, "ok": T.ok, "hata": T.hata,
                "uyari": T.uyari}.get(tur, T.panel3)
        kutu = TemaWidget(size_hint=(None, None))
        etiket = Label(text=str(metin), font_size=sp(13), color=T.metin,
                       halign="left", valign="middle", size_hint=(None, None))
        etiket.texture_update()
        gen = min(Window.width - dp(32), etiket.texture_size[0] + dp(32))
        kutu.size = (gen, dp(44))
        etiket.size = (gen - dp(24), dp(44))
        kutu.add_widget(etiket)
        kutu.pos = ((Window.width - gen) / 2, dp(84))
        with kutu.canvas.before:
            Color(*renk)
            RoundedRectangle(pos=kutu.pos, size=kutu.size, radius=[(YARICAP["s"],) * 2] * 4)
            if tur != "bilgi":
                Color(*T.beyaz)
        kutu.opacity = 0
        self.add_widget(kutu)
        Animation(opacity=1, d=HAREKET["hizli"]).start(kutu)
        if self._zaman:
            self._zaman.cancel()
        self._zaman = Clock.schedule_once(lambda dt: self._kapat(kutu), sure)

    def _kapat(self, kutu):
        if kutu.parent is None:
            return
        anim = Animation(opacity=0, d=HAREKET["hizli"])
        anim.bind(on_complete=lambda *_: self.clear_widgets())
        anim.start(kutu)


# ---------------------------------------------------------------- diyalog
class Diyalog(FloatLayout):
    """Basit modal pencere: başlık, içerik widget'ı, iki düğme."""

    def __init__(self, baslik="", icerik=None, tamam="Tamam", iptal="Vazgeç",
                 on_tamam=None, on_iptal=None, genislik=0.88, **kw):
        super().__init__(**kw)
        self.on_tamam = on_tamam
        self.on_iptal = on_iptal
        self._kapandi = False
        with self.canvas.before:
            Color(0, 0, 0, 0.55)
            self._perde = Rectangle(pos=(0, 0), size=Window.size)
        Window.bind(size=self._perde_boyut)
        kart = TemaBox(orientation="vertical", size_hint=(genislik, None),
                       pos_hint={"center_x": 0.5, "center_y": 0.5},
                       spacing=BOSLUK["m"], padding=BOSLUK["l"])
        kart.bind(minimum_height=kart.setter("height"))
        b = Label(text=baslik, font_size=sp(17), bold=True, color=T.metin,
                  size_hint_y=None, height=dp(28), halign="left")
        b.bind(size=lambda *_: setattr(b, "text_size", b.size))
        kart.add_widget(b)
        if icerik is not None:
            kart.add_widget(icerik)
        dugmeler = BoxLayout(size_hint_y=None, height=dp(44), spacing=BOSLUK["s"])
        dugmeler.add_widget(Widget())
        if iptal:
            d1 = Dugme(iptal, "sade", yukseklik=44, genislik=100)
            d1.bind(on_release=lambda *_: self.kapat(False))
            dugmeler.add_widget(d1)
        if tamam:
            d2 = Dugme(tamam, "dolgu", yukseklik=44, genislik=110)
            d2.bind(on_release=lambda *_: self.kapat(True))
            dugmeler.add_widget(d2)
        kart.add_widget(dugmeler)
        self.kart = kart
        self.add_widget(kart)
        T.dinle(self._tema)

    def _tema(self):
        try:
            self.kart.canvas.before.clear()
            with self.kart.canvas.before:
                Color(*T.panel)
                RoundedRectangle(pos=self.kart.pos, size=self.kart.size,
                                 radius=[(YARICAP["l"],) * 2] * 4)
        except Exception:  # noqa: BLE001
            pass

    def _perde_boyut(self, *_):
        self._perde.size = Window.size

    def kapat(self, sonuc: bool | None = None):
        if self._kapandi:
            return
        self._kapandi = True
        try:
            Window.unbind(size=self._perde_boyut)
        except Exception:  # noqa: BLE001
            pass
        if sonuc and self.on_tamam:
            self.on_tamam()
        elif not sonuc and self.on_iptal:
            self.on_iptal()
        if self.parent is not None:
            self.parent.remove_widget(self)

    def on_touch_down(self, touch):
        if not self.kart.collide_point(*touch.pos):
            self.kapat(False)
            return True
        return super().on_touch_down(touch)


# ---------------------------------------------------------------- alt başlık
class UstBaslik(TemaWidget):
    """Üst başlık: geri (isteğe bağlı), başlık, alt başlık, sağ aksiyonlar."""

    def __init__(self, baslik="", alt_baslik="", geri=None, aksiyonlar=None,
                 **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(56)
        self.geri_cb = geri
        yatay = BoxLayout(spacing=BOSLUK["xs"], padding=[BOSLUK["xs"], 0])
        self.geri_btn = None
        if geri is not None:
            self.geri_btn = IkonDugme("geri", boyut=48)
            self.geri_btn.bind(on_release=lambda *_: self.geri_cb())
            yatay.add_widget(self.geri_btn)
        orta = BoxLayout(orientation="vertical", padding=[dp(4), dp(8)])
        self.baslik = Label(text=baslik, font_size=sp(19), bold=True, color=T.metin,
                            halign="left", valign="bottom", shorten=True)
        self.baslik.bind(size=lambda *_: setattr(self.baslik, "text_size", self.baslik.size))
        orta.add_widget(self.baslik)
        self.alt = Label(text=alt_baslik, font_size=sp(12), color=T.soluk,
                         halign="left", valign="top", shorten=True)
        self.alt.bind(size=lambda *_: setattr(self.alt, "text_size", self.alt.size))
        orta.add_widget(self.alt)
        yatay.add_widget(orta)
        for a in (aksiyonlar or []):
            yatay.add_widget(a)
        self.add_widget(yatay)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*T.arka)
            Rectangle(pos=self.pos, size=self.size)

    def tema_uygula(self):
        self.baslik.color = T.metin
        self.alt.color = T.soluk
        self._ciz()

    def ayarla(self, baslik=None, alt_baslik=None):
        if baslik is not None:
            self.baslik.text = baslik
        if alt_baslik is not None:
            self.alt.text = alt_baslik
