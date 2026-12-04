"""Kilit katmanı: PIN girişi (+ varsa parmak izi).

Uygulamanın en üstünde yarı saydam bir katman olarak durur; açıkken alt
ekranlar görünmez ama yok edilmez (durum korunur).
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from bilesenler.denetimler import Dugme
from bilesenler.taban import TemaWidget
from servisler import kilit
from tema.palet import BOSLUK, T, YARICAP, sp


class KilitKatmani(FloatLayout):
    def __init__(self, uygulama_=None, **kw):
        super().__init__(**kw)
        self.app = uygulama_
        with self.canvas.before:
            self._renk = Color(*T.arka)
            self._dikdortgen = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._boya, size=self._boya)
        kutu = BoxLayout(orientation="vertical", size_hint=(None, None),
                         width=min(dp(340), 340), pos_hint={"center_x": 0.5,
                                                             "center_y": 0.5},
                         spacing=BOSLUK["m"], padding=BOSLUK["l"])
        kutu.bind(minimum_height=kutu.setter("height"))
        kutu.add_widget(Label(text="Manga Arşiv", font_size=sp(22), bold=True,
                              color=T.metin, size_hint_y=None, height=dp(40)))
        self.bilgi = Label(text="PIN gir", font_size=sp(13), color=T.soluk,
                           size_hint_y=None, height=dp(24))
        kutu.add_widget(self.bilgi)
        self.giris = TextInput(password=True, multiline=False, input_type="number",
                               font_size=sp(20), halign="center", size_hint_y=None,
                               height=dp(52), background_color=(0, 0, 0, 0),
                               foreground_color=T.metin, cursor_color=T.vurgu,
                               padding=[dp(12), dp(12)])
        self.giris.bind(on_text_validate=lambda *_: self.dene())
        kutu.add_widget(self.giris)
        self.dugme = Dugme("Aç", "dolgu", yukseklik=48)
        self.dugme.bind(on_release=lambda *_: self.dene())
        kutu.add_widget(self.dugme)
        if kilit.biyometri_var_mi():
            b = Dugme("Parmak izi kullan", "cizgi", yukseklik=44)
            b.bind(on_release=lambda *_: self._biyometri())
            kutu.add_widget(b)
        kutu.add_widget(Widget(size_hint_y=None, height=dp(8)))
        self._kutu = kutu
        self.add_widget(kutu)
        T.dinle(self.tema_uygula)

    def _boya(self, *_):
        self._renk.rgba = T.arka
        self._dikdortgen.pos = self.pos
        self._dikdortgen.size = self.size

    def tema_uygula(self):
        self._boya()
        self.giris.foreground_color = T.metin
        self.bilgi.color = T.soluk

    def ac(self):
        self.opacity = 1
        self.disabled = False
        self.bilgi.text = "PIN gir"
        self.giris.text = ""
        Clock.schedule_once(lambda dt: setattr(self.giris, "focus", True), 0.2)
        if self.app and self.app.ayar_kilit() == "biyometri":
            Clock.schedule_once(lambda dt: self._biyometri(), 0.4)

    def kapat(self):
        self.giris.focus = False
        self.opacity = 0
        self.disabled = True

    def dene(self):
        bekle = kilit.kalan_bekleme()
        if bekle > 0:
            self.bilgi.text = f"Çok fazla hatalı deneme · {bekle} sn bekleyin"
            return
        if kilit.dogrula(self.giris.text):
            self.giris.text = ""
            if self.app:
                self.app.kilit_acildi()
            return
        self.giris.text = ""
        self.bilgi.text = "Hatalı PIN"
        try:
            from cekirdek import android
            android.titret(60)
        except Exception:  # noqa: BLE001
            pass

    def _biyometri(self):
        def bitti(basarili):
            if basarili and self.app:
                self.app.kilit_acildi()
            else:
                self.bilgi.text = "PIN gir"
                self.giris.focus = True
        if not kilit.biyometri_iste(bitti):
            self.bilgi.text = "Parmak izi yok · PIN gir"
