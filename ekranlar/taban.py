"""Ekran tabanı: ortak üst başlık, kaydırma konumu, yükleme/hata/boş durum,
tema yenilemesi ve `geri()` sözleşmesi.

Her ekran:
* `anahtar` — yığın/oturum anahtarı (ör. "kesfet", "arama", "seri")
* `arguman` — ekrana verilen parametreler (ör. {"slug": "one-punch-man"})
* `durum_kaydet()` / `durum_yukle()` — kaydırma, metin, filtre (oturum.json)
* `geri()` — açık bir şey varsa True döner (Android geri tuşu önce bunu çağırır)
"""
from __future__ import annotations

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.widget import Widget

from bilesenler.denetimler import Bildirim, Dugme, IkonDugme, UstBaslik
from bilesenler.durumlar import BosDurum, HataDurumu, IskeletIzgara, YukleniyorCubugu
from cekirdek import arka, oturum
from tema.palet import BOSLUK, T


def uygulama():
    return App.get_running_app()


class TabanEkran(Screen):
    anahtar = "ekran"
    baslik = ""

    def __init__(self, uygulama_=None, **kw):
        super().__init__(name=self.anahtar, **kw)
        self.app = uygulama_
        self.arguman: dict = {}
        self._kuruldu = False
        self._isler = []
        self.kok = BoxLayout(orientation="vertical")
        self.add_widget(self.kok)
        self.ust = None
        self._ilk_kur()

    # -- kurulum -------------------------------------------------------
    def _ilk_kur(self):
        if self._kuruldu:
            return
        self._kuruldu = True
        self.arayuz_kur()

    def arayuz_kur(self):
        """Alt sınıflar doldurur."""

    def ust_baslik(self, baslik="", alt_baslik="", geri=False, aksiyonlar=None):
        self.ust = UstBaslik(baslik=baslik or self.baslik, alt_baslik=alt_baslik,
                             geri=(lambda: self.app.gezinme.geri(self.geri)) if geri else None,
                             aksiyonlar=aksiyonlar or [])
        self.kok.add_widget(self.ust)
        return self.ust

    # -- yaşam döngüsü -------------------------------------------------
    def ac(self, arguman: dict | None = None, *, yon: str = "ileri"):
        self.arguman = dict(arguman or {})
        try:
            self.durum_yukle()
            self.ekrana_gir()
        except Exception as e:  # noqa: BLE001
            from cekirdek import gunluk
            gunluk.hata("ekran açılamadı", self.anahtar, e, istisna=False)
            self.hata_goster("Ekran açılamadı")

    def ekrana_gir(self):
        """Ekran görünür olduğunda çağrılır (yeniden yükleme YOK)."""

    def gorunur(self, evet: bool):
        if evet:
            self.ekrana_gir()

    def durum_kaydet(self):
        pass

    def durum_yukle(self):
        pass

    def geri(self) -> bool:
        return False

    def is_iptal(self):
        for i in self._isler:
            try:
                i.iptal()
            except Exception:  # noqa: BLE001
                pass
        self._isler = []

    def arka(self, islev, bitti=None, hata=None, ad=""):
        is_ = arka.arka(islev, bitti=bitti, hata=hata or self._hata_isle,
                        ad=ad or self.anahtar)
        self._isler.append(is_)
        return is_

    def _hata_isle(self, e):
        from cekirdek.ag import AgHatasi
        from kaynaklar.taban import KaynakHatasi
        if isinstance(e, (AgHatasi, KaynakHatasi)):
            self.hata_goster(str(e))
        else:
            self.hata_goster("Beklenmeyen bir sorun oldu")

    # -- durum görünümleri ---------------------------------------------
    def _govde(self):
        return getattr(self, "govde", None)

    def yukleniyor_goster(self, iskelet: bool = True):
        g = self._govde()
        if g is None:
            return
        self._durum_temizle()
        if iskelet:
            self._durum = IskeletIzgara(adet=6, sutun=3)
        else:
            self._durum = YukleniyorCubugu()
        g.add_widget(self._durum)

    def _durum_temizle(self):
        d = getattr(self, "_durum", None)
        if d is not None and d.parent is not None:
            d.parent.remove_widget(d)
            try:
                if hasattr(d, "durdur"):
                    d.durdur()
            except Exception:  # noqa: BLE001
                pass
        self._durum = None

    def hata_goster(self, mesaj: str, aksiyon=None):
        g = self._govde()
        if g is None:
            return
        self._durum_temizle()
        self._durum = HataDurumu(mesaj, aksiyon or self.yeniden_dene)
        g.add_widget(self._durum)

    def bos_goster(self, baslik="Burada bir şey yok", aciklama="", ikon="bos",
                   aksiyon=None, aksiyon_metni=""):
        g = self._govde()
        if g is None:
            return
        self._durum_temizle()
        self._durum = BosDurum(baslik, aciklama, ikon, aksiyon, aksiyon_metni)
        g.add_widget(self._durum)

    def yeniden_dene(self):
        self.ekrana_gir()

    # -- oturum ---------------------------------------------------------
    def kaydirma_kaydet(self, anahtar: str, deger: float):
        oturum.kaydirma(anahtar, deger)

    def kaydirma_al(self, anahtar: str) -> float:
        return oturum.kaydirma(anahtar)


class KaydirmaliEkran(TabanEkran):
    """Başlık + kaydırılabilir gövde iskeleti."""

    def arayuz_kur(self):
        self.ust_baslik(self.baslik, geri=True)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
