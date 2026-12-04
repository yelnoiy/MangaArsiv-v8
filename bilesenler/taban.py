"""KivyMD / Kivy ortak taban sınıfları ve tema köprüsü.

Bu modül KivyMD'yi *opsiyonel* tutar: varsa modern bileşenler (MDTopAppBar,
MDNavigationBar, MDCard, MDDialog ...) kullanılır, yoksa (ör. masaüstü test)
saf Kivy karşılıkları devreye girer. Böylece aynı ekran kodu ikisinde de çalışır.
"""
from __future__ import annotations

from kivy.clock import Clock
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.properties import BooleanProperty, NumericProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

from tema.palet import BOSLUK, HAREKET, T, YARICAP, karistir

# ---------------------------------------------------------------- KivyMD
try:
    import kivymd  # noqa: F401
    from kivymd.uix.button import MDIconButton  # noqa: F401
    from kivymd.uix.card import MDCard  # noqa: F401
    KIVYMD = True
except Exception:  # noqa: BLE001
    KIVYMD = False


def md_ikon_adi(ad: str) -> str:
    """Uygulama içi ikon anahtarı → KivyMD ikon adı."""
    return {
        "ara": "magnify", "kitap": "bookmark", "indir": "download",
        "gecmis": "history", "ayar": "cog", "geri": "arrow-left",
        "ileri": "arrow-right", "menu": "dots-vertical", "yildiz": "star",
        "kalp": "heart", "kapat": "close", "ekle": "plus", "eksi": "minus",
        "paylas": "share-variant", "sil": "trash-can", "yenile": "refresh",
        "diske": "content-save", "kilit": "lock", "liste": "format-list-bulleted",
        "izgara": "view-grid", "kitap-acik": "book-open-page-variant",
        "hata": "alert-circle", "bos": "inbox-outline", "guncelle": "update",
        "gizle": "eye-off", "goster": "eye", "tamam": "check",
        "yukari": "chevron-up", "asagi": "chevron-down", "sag": "chevron-right",
        "sol": "chevron-left", "ay": "weather-night", "gunes": "white-balance-sunny",
        "filtre": "filter-variant", "sirala": "sort", "klasor": "folder",
        "etiket": "tag", "uyari": "alert", "bulut": "cloud-download",
        "dosya": "file-document-outline", "tara": "line-scan",
        "metin": "format-text", "damla": "water", "parlak": "brightness-6",
    }.get(ad, "circle-small")


# ---------------------------------------------------------------- tabanlar
class TemaWidget(Widget):
    """Tema değişince `tema_uygula()` çağrılan widget tabanı."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self._tema_bagli = False
        Clock.schedule_once(lambda dt: self._tema_bagla(), 0)

    def _tema_bagla(self):
        if self._tema_bagli:
            return
        self._tema_bagli = True
        T.dinle(self._tema_degisti)

    def _tema_degisti(self):
        try:
            self.tema_uygula()
        except Exception:  # noqa: BLE001
            pass

    def tema_uygula(self):
        """Alt sınıflar geçersiz kılar."""


class TemaBox(BoxLayout):
    def __init__(self, **kw):
        super().__init__(**kw)
        self._tema_bagli = False
        Clock.schedule_once(lambda dt: self._tema_bagla(), 0)

    def _tema_bagla(self):
        if self._tema_bagli:
            return
        self._tema_bagli = True
        T.dinle(self._tema_degisti)

    def _tema_degisti(self):
        try:
            self.tema_uygula()
        except Exception:  # noqa: BLE001
            pass

    def tema_uygula(self):
        pass


class TemaLabel(Label):
    def __init__(self, **kw):
        kw.setdefault("color", T.metin)
        kw.setdefault("font_size", "15sp")
        kw.setdefault("halign", "left")
        kw.setdefault("valign", "middle")
        super().__init__(**kw)
        self.bind(size=lambda *_: setattr(self, "text_size", self.size))
        T.dinle(self._tema)

    def _tema(self):
        try:
            if getattr(self, "renk_anahtar", "metin") == "metin":
                self.color = T.metin
            elif self.renk_anahtar == "soluk":
                self.color = T.soluk
            elif self.renk_anahtar == "cok_soluk":
                self.color = T.cok_soluk
            elif self.renk_anahtar == "vurgu":
                self.color = T.vurgu
            elif self.renk_anahtar == "hata":
                self.color = T.hata
            elif self.renk_anahtar == "ok":
                self.color = T.ok
        except Exception:  # noqa: BLE001
            pass

    renk_anahtar = "metin"


class Yuzey(TemaWidget):
    """Yuvarlatılmış köşeli, isteğe bağlı çerçeveli/gölgeli arka plan."""

    def __init__(self, yaricap="m", renk="panel", cerceve=False, golge=False,
                 kenar=0, **kw):
        super().__init__(**kw)
        self._yaricap = yaricap
        self._renk = renk
        self._cerceve = cerceve
        self._golge = golge
        self._kenar = kenar
        self.bind(pos=self._ciz, size=self._ciz)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            r = YARICAP.get(self._yaricap, self._yaricap if isinstance(self._yaricap, (int, float)) else dp(14))
            if self._golge:
                Color(*T.golge[:3], 0.22)
                RoundedRectangle(pos=(self.x, self.y - dp(3)),
                                 size=(self.width, self.height + dp(3)),
                                 radius=[(r, r)] * 4)
            Color(*self._renk_ver())
            RoundedRectangle(pos=self.pos, size=self.size, radius=[(r, r)] * 4)
            if self._cerceve:
                Color(*T.cizgi)
                Line(rounded_rectangle=(self.x, self.y, self.width, self.height, r),
                     width=dp(1))
            if self._kenar:
                Color(*T.vurgu)
                Rectangle(pos=(self.x + r, self.y), size=(max(0, self.width - 2 * r), self._kenar))

    def _renk_ver(self):
        if isinstance(self._renk, tuple):
            return self._renk
        return getattr(T, self._renk, T.panel)


class BasDugme(ButtonBehavior, TemaWidget):
    """Basınca hafifçe küçülen dokunma alanı (kart basma efekti).

    `animasyon_kapali` ise (sistem "animasyonları azalt") yalnızca renk değişir.
    """

    animasyon_kapali = BooleanProperty(False)
    basili = BooleanProperty(False)

    def __init__(self, **kw):
        super().__init__(**kw)
        self._olcek = 1.0
        self._anim = None

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self.basili = True
            self._kucult()
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self.basili:
            self.basili = False
            self._buyut()
        return super().on_touch_up(touch)

    def on_touch_move(self, touch):
        if self.basili and not self.collide_point(*touch.pos):
            self.basili = False
            self._buyut()
        return super().on_touch_move(touch)

    def _kucult(self):
        if self.animasyon_kapali:
            return
        try:
            from kivy.animation import Animation
            Animation.cancel_all(self, "scale")
            Animation(scale=0.97, d=HAREKET["hizli"], t=HAREKET["egri"]).start(self)
        except Exception:  # noqa: BLE001
            pass

    def _buyut(self):
        if self.animasyon_kapali:
            return
        try:
            from kivy.animation import Animation
            Animation(scale=1.0, d=HAREKET["hizli"], t=HAREKET["egri"]).start(self)
        except Exception:  # noqa: BLE001
            pass


class Cizgi(TemaWidget):
    """1 dp ayırıcı."""

    def __init__(self, dikey=False, **kw):
        super().__init__(**kw)
        self._dikey = dikey
        self.bind(pos=self._ciz, size=self._ciz)
        self.tema_uygula()

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.clear()
        with self.canvas:
            Color(*T.cizgi)
            if self._dikey:
                Rectangle(pos=self.pos, size=(dp(1), self.height))
            else:
                Rectangle(pos=self.pos, size=(self.width, dp(1)))


def golge_ekle(widget, renk=None, ofset=dp(2), yaricap="m"):
    """Bir widget'a yumuşak gölge ekle (canvas.before)."""
    def ciz(*_):
        widget.canvas.before.clear()
        with widget.canvas.before:
            Color(*(renk or T.golge)[:3], 0.18)
            r = YARICAP.get(yaricap, dp(14))
            RoundedRectangle(pos=(widget.x, widget.y - ofset),
                             size=(widget.width, widget.height + ofset),
                             radius=[(r, r)] * 4)
    widget.bind(pos=ciz, size=ciz)
    ciz()
    return widget
