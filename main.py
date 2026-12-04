"""Manga Arşiv 8.0 — uygulama kabuğu.

Sorumluluklar
-------------
* Ekranları **bir kez** kurar ve asla yok etmez → durum korunur (istek 2).
* Sekme başına bağımsız gezinme yığını (`cekirdek.gezinme.Gezgin`).
* Android geri tuşu sırası: açık katman → sekme yığını → ilk sekme →
  "çıkmak için tekrar bas" (`gezinme.geri`).
* Oturum kaydı: duraklatma/durdurma/60 sn arayla; açılışta geri yükleme.
* Tema değişimi anında, arayüz yeniden kurulmadan (`T.uygula`).
* Menüler, diyaloglar, bildirim katmanı, kilit katmanı.

Başlatma hızı için ağır modüller (okuyucu, ayarlar, servisler) ilk
kullanımda içe aktarılır (tembel import).
"""
from __future__ import annotations

import os
import sys
import traceback

from kivy.clock import Clock
from kivy.config import Config
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import FadeTransition, NoTransition, ScreenManager
from kivy.uix.widget import Widget

Config.set("input", "mouse", "mouse,disable_multitouch")   # istek 1.1
Config.set("kivy", "exit_on_escape", "0")

from kivy.app import App  # noqa: E402

from bilesenler.denetimler import Bildirim, Diyalog, IkonDugme  # noqa: E402
from bilesenler.taban import TemaWidget  # noqa: E402
from cekirdek import (ag, android, arka, ayar, depo, gezinme, gunluk, oturum,
                      veri, veritabani as db)  # noqa: E402
from tema.palet import BOSLUK, T, YARICAP, sp  # noqa: E402


def _tembel(yol: str):
    """'modül.Sınıf' biçimindeki yolu ilk kullanımda içe aktar."""
    modul, _, sinif = yol.rpartition(".")
    return getattr(__import__(modul, fromlist=[sinif]), sinif)


EKRAN_YOLLARI = {
    "kesfet": "ekranlar.kesfet.KesfetEkrani",
    "arama": "ekranlar.arama.AramaEkrani",
    "seri": "ekranlar.seri.SeriEkrani",
    "kutuphane": "ekranlar.kutuphane.KutuphaneEkrani",
    "indirilenler": "ekranlar.indirilenler.IndirilenlerEkrani",
    "gecmis": "ekranlar.gecmis.GecmisEkrani",
    "listeler": "ekranlar.listeler.ListelerEkrani",
    "liste": "ekranlar.listeler.ListeEkrani",
    "ayarlar": "ekranlar.ayarlar.AyarlarEkrani",
}


# ------------------------------------------------------------------ gezinme
class _AltCubuk(TemaWidget):
    """Alt gezinme çubuğu (geniş ekranda yan ray)."""

    def __init__(self, on_sec=None, dikey=False, **kw):
        super().__init__(**kw)
        self.on_sec = on_sec
        self.dikey = dikey
        self.dugumler: dict[str, IkonDugme] = {}
        self.size_hint_y = None if not dikey else 1
        self.height = dp(64) if not dikey else 0
        if dikey:
            self.size_hint_x = None
            self.width = dp(76)
        self.kutu = BoxLayout(orientation="vertical" if dikey else "horizontal")
        self.add_widget(self.kutu)
        for anahtar, ad, ikon in gezinme.SEKMELER:
            d = IkonDugme(ikon, boyut=52, tur="sade")
            d.etiket_metni = ad
            d.bind(on_release=lambda w, a=anahtar: self._sec(a))
            self.dugumler[anahtar] = d
            self.kutu.add_widget(d)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def _sec(self, anahtar):
        if self.on_sec:
            self.on_sec(anahtar)

    def isaretle(self, anahtar):
        for a, d in self.dugumler.items():
            try:
                d.aktif = (a == anahtar)
                d._ciz()
            except Exception:  # noqa: BLE001
                pass

    def _ciz(self, *_):
        from kivy.graphics import Color, Line, Rectangle
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*T.panel)
            Rectangle(pos=self.pos, size=self.size)
            Color(*T.cizgi)
            if self.dikey:
                Line(points=[self.right, self.y, self.right, self.top], width=dp(1))
            else:
                Line(points=[self.x, self.top, self.right, self.top], width=dp(1))

    def tema_uygula(self):
        self._ciz()


# ------------------------------------------------------------------ uygulama
class MangaApp(App):
    title = "Manga Arşiv"

    # -- yaşam ---------------------------------------------------------
    def build(self):
        gunluk.kur()
        self._istisna_kancasi()
        ayar.oku()
        oturum.baslat()
        T.uygula(ayar.al("tema"), ayar.al("vurgu"), bildir=False)
        Window.clearcolor = T.arka
        if ayar.al("animasyon") == "kapali":
            Window.bind(on_draw=self._animasyon_kis)

        self.gezinme = gezinme.Gezgin()
        self.gezinme.degisince = self._sekme_degisti
        self.gezinme.yigin_degisti = self._yigin_degisti

        self.kok = BoxLayout(orientation="vertical")
        self.govde = BoxLayout(orientation="horizontal")
        self.kok.add_widget(self.govde)

        self.ray = None
        self.alt = None
        self.gezinme_cubugu_kur()

        self.yonetici = ScreenManager(transition=NoTransition())
        self.govde.add_widget(self.yonetici, index=0)

        self._ekranlar: dict[str, Widget] = {}
        self._aktif_ekran = ""
        self._secili: dict[str, str] = {}

        # diyalog / bildirim / kilit katmanı her şeyin üstünde durur
        self.katman = FloatLayout(size_hint=(1, 1))
        self.bildirim = Bildirim()
        self.katman.add_widget(self.bildirim)
        self._kok_katman = FloatLayout()
        self._kok_katman.add_widget(self.kok)
        self._kok_katman.add_widget(self.katman)

        self.okuyucu = None
        self.kilit = None
        self._acilis()

        Window.bind(on_keyboard=self._tus)
        Window.bind(on_resize=self._boyut_degisti)
        return self._kok_katman

    def _acilis(self):
        # gezinme durumunu geri yükle (uygulama sistem tarafından öldürüldüyse)
        oturum.gezinmeye_ver(self.gezinme)
        sekme = self.gezinme.aktif
        ekran = self.gezinme.yiginler[sekme].tepe()
        arg = self.gezinme.yiginler[sekme].tepe_arguman()
        self._goster(sekme, ekran, arg)
        self.alt.isaretle(sekme)
        self._kilidi_baslat()
        Clock.schedule_once(lambda dt: self._arka_isler(), 1.2)
        Clock.schedule_once(lambda dt: self._aralikli_kayit(), 60)

    def on_pause(self):
        self._hepsini_kaydet()
        return True          # arka planda yaşa; dönüşte durum korunur

    def on_resume(self):
        if self.okuyucu is not None and self.okuyucu.parent is not None:
            self.okuyucu.yeniden_ac()
        ekran = self._ekranlar.get(self._aktif_ekran)
        if ekran is not None:
            try:
                ekran.gorunur(True)
            except Exception:  # noqa: BLE001
                pass

    def on_stop(self):
        self._hepsini_kaydet()
        try:
            oturum.gezinmeden_al(self.gezinme)
            oturum.hemen_yaz()
        except Exception:  # noqa: BLE001
            pass
        try:
            db.kapat()
        except Exception:  # noqa: BLE001
            pass

    # -- gezinme çubuğu ------------------------------------------------
    def gezinme_cubugu_kur(self):
        for w in (self.alt, self.ray):
            if w is not None and w.parent is not None:
                w.parent.remove_widget(w)
        self.alt = self.ray = None
        dikey = self._ray_gerekli()
        cubuk = _AltCubuk(on_sec=self.sekme_sec, dikey=dikey)
        if dikey:
            self.ray = cubuk
            self.govde.add_widget(cubuk)      # sol taraf (index 1'e eklenir)
        else:
            self.alt = cubuk
            self.kok.add_widget(cubuk)
        self._cubuk = cubuk
        cubuk.isaretle(self.gezinme.aktif)

    def _ray_gerekli(self) -> bool:
        secim = ayar.al("gezinme")
        if secim == "ray":
            return True
        if secim == "alt":
            return False
        return Window.width >= dp(720)

    def _boyut_degisti(self, *_):
        if self._ray_gerekli() != (self.ray is not None):
            self.gezinme_cubugu_kur()

    # -- ekran yönetimi ------------------------------------------------
    def _ekran(self, anahtar: str):
        e = self._ekranlar.get(anahtar)
        if e is None:
            sinif = _tembel(EKRAN_YOLLARI[anahtar])
            e = sinif(uygulama_=self)
            self._ekranlar[anahtar] = e
            self.yonetici.add_widget(e)
        return e

    def _goster(self, sekme: str, ekran: str, arguman: dict, yon: str = "ileri"):
        hedef = self._ekran(ekran)
        self._secili[sekme] = ekran
        onceki = self._aktif_ekran
        if onceki and onceki != ekran:
            eski = self._ekranlar.get(onceki)
            if eski is not None:
                try:
                    eski.gorunur(False)
                except Exception:  # noqa: BLE001
                    pass
        try:
            if self.yonetici.current != ekran:
                self.yonetici.transition = (FadeTransition(duration=0.14)
                                            if ayar.al("animasyon") != "kapali"
                                            else NoTransition())
                self.yonetici.current = ekran
        except Exception:  # noqa: BLE001
            gunluk.hata("ekran geçişi", ekran, istisna=False)
        self._aktif_ekran = ekran
        try:
            hedef.ac(arguman, yon=yon)
        except Exception:  # noqa: BLE001
            gunluk.hata("ekran aç", ekran, istisna=True)
        self._cubuk.isaretle(sekme)

    def _sekme_degisti(self, yeni, eski):
        y = self.gezinme.yiginler[yeni]
        self._goster(yeni, y.tepe(), y.tepe_arguman(), "geri" if not eski else "ileri")

    def _yigin_degisti(self, sekme, ekran, arguman, yon):
        if sekme != self.gezinme.aktif:
            return
        self._goster(sekme, ekran, arguman, yon)

    def sekme_sec(self, anahtar: str):
        if self.okuyucu is not None and self.okuyucu.parent is not None:
            self.okuyucu.kapat()
        if anahtar == self.gezinme.aktif:
            self.gezinme.kok(anahtar)
        else:
            self.gezinme.sekme_sec(anahtar)
        self.alt and self.alt.isaretle(anahtar)
        self._cubuk.isaretle(anahtar)

    def git(self, anahtar: str):
        """Ana sekme anahtarına git (Keşfet, Kütüphane ...)."""
        self.sekme_sec(anahtar)

    # -- geri tuşu -----------------------------------------------------
    def _tus(self, _w, tus, _sc, _kod, _metin):
        if tus == 27:                     # Android geri / ESC
            self.geri()
            return True
        if ayar.al("ses_tuslari") and self.okuyucu is not None \
                and self.okuyucu.parent is not None:
            if tus in (24, 25) or _kod in (1073741951, 1073741952, 1073741950):
                self.okuyucu.ses_tusu(tus if tus in (24, 25) else (24 if _kod == 1073741951 else 25))
                return True
        return False

    def geri(self):
        if self._diyalog:
            self._diyalog.kapat(False)
            return
        if self.kilit is not None and self.kilit.opacity > 0:
            return                        # kilit açılmadan çıkılamaz
        if self.okuyucu is not None and self.okuyucu.parent is not None:
            self.okuyucu.geri()
            return
        ekran = self._ekranlar.get(self._aktif_ekran)
        sonuc = self.gezinme.geri(ekran.geri if ekran is not None else None)
        if sonuc == "bekle":
            self.bildir("Çıkmak için tekrar bas")
        elif sonuc == "cikis":
            self._hepsini_kaydet()
            self.stop()

    # -- menüler -------------------------------------------------------
    _diyalog = None

    def _menude(self, baslik, satirlar, iptal="Vazgeç"):
        from bilesenler.denetimler import AyarSatiri
        kutu = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        kutu.bind(minimum_height=kutu.setter("height"))
        d = Diyalog(baslik, kutu, tamam="", iptal=iptal)
        for metin, cb in satirlar:
            s = AyarSatiri(metin, on_bas=lambda c=cb: (d.kapat(False), c()))
            kutu.add_widget(s)
        self.katman.add_widget(d)
        self._diyalog = d
        return d

    def seri_hizli_menu(self, seri: dict):
        slug = seri.get("slug")

        def ekle():
            try:
                s = veri.seri(slug)
                veri.kutuphaneye_ekle(s)
                self.bildir("Kütüphaneye eklendi", "ok")
                self.kutuphane_tazele()
            except Exception:  # noqa: BLE001
                self.bildir("Eklenemedi", "hata")

        def ac():
            self.seri_ac(slug)

        satirlar = [("Seriyi aç", ac)]
        if veri.kutuphanede_mi(slug):
            satirlar.append(("Kütüphaneden çıkar",
                             lambda: (veri.kutuphaneden_cikar(slug),
                                      self.bildir("Çıkarıldı"),
                                      self.kutuphane_tazele())))
        else:
            satirlar.append(("Kütüphaneye ekle", ekle))
        self._menude(seri.get("ad") or slug, satirlar)

    def kutuphane_menu(self, seri: dict, ekran=None):
        slug = seri.get("slug")
        k = db.kutuphane_al(slug) or {}

        def favori():
            db.kutuphane_guncelle(slug, favori=0 if k.get("favori") else 1)
            ekran and ekran.tazele()

        def kategori():
            self._kategori_sec(slug, ekran)

        satirlar = [
            ("Seriyi aç", lambda: self.seri_ac(slug)),
            ("Favoriden çıkar" if k.get("favori") else "Favorilere ekle", favori),
            ("Kategori seç", kategori),
            ("Kütüphaneden çıkar",
             lambda: (veri.kutuphaneden_cikar(slug), ekran and ekran.tazele(),
                      self.bildir("Çıkarıldı"))),
        ]
        self._menude(seri.get("ad") or slug, satirlar)

    def _kategori_sec(self, slug, ekran=None):
        from bilesenler.denetimler import MetinAlani
        alan = MetinAlani("Kategori adı", temizle=False)
        alan.giris.text = (db.kutuphane_al(slug) or {}).get("kategori") or ""

        def kaydet():
            db.kutuphane_guncelle(slug, kategori=alan.giris.text.strip())
            ekran and ekran.tazele()
            self.bildir("Kategori kaydedildi", "ok")

        d = Diyalog("Kategori", alan, tamam="Kaydet", on_tamam=kaydet)
        self.katman.add_widget(d)
        self._diyalog = d

    def bolum_menu(self, seri, bolum, indir_cb):
        no = bolum.no
        adlar = {str(no): f"Bölüm {no:g}"}

        def indir():
            from servisler import indirme
            n = indirme.MOTOR.kuyruga_ekle(seri.slug, seri.ad, [no], adlar)
            self.bildir(f"{n} bölüm kuyruğa eklendi", "ok")

        def okundu():
            db.gorulen_yaz(seri.slug, no)
            self.bildir("Okundu olarak işaretlendi", "ok")
            e = self._ekranlar.get("seri")
            if e is not None:
                e._kuruldu = False
                e.ekrana_gir()

        self._menude(f"Bölüm {no:g}",
                     [("Oku", lambda: self.okuyucu_ac(slug=seri.slug, bolum=no,
                                                     seri_adi=seri.ad,
                                                     bolum_adi=f"Bölüm {no:g}")),
                      ("İndir", indir),
                      ("Okundu işaretle", okundu)])

    def indirme_secimi(self, seri, bolumler, cb):
        from bilesenler.denetimler import MetinAlani
        alan = MetinAlani("Ör. 1-20, 25, 30-35", temizle=False)
        alan.giris.text = ""

        def tamam():
            secili = _aralik_coz(alan.giris.text, [b.no for b in bolumler])
            if not secili:
                self.bildir("Geçerli bölüm seçilmedi", "hata")
                return
            sahte = [type("B", (), {"no": n})() for n in secili]
            cb(sahte)

        d = Diyalog("Bölüm seç", alan, tamam="İndir", on_tamam=tamam)
        self.katman.add_widget(d)
        self._diyalog = d

    def gecmis_temizle_onay(self, ekran=None):
        def sil():
            db.gecmis_sil()
            ekran and ekran.tazele()
            self.bildir("Geçmiş temizlendi", "ok")

        d = Diyalog("Geçmişi temizle",
                    Label(text="Tüm okuma geçmişi silinecek. Kütüphane ve "
                               "indirilenler korunur.", font_size=sp(13),
                          color=T.soluk, size_hint_y=None, height=dp(48)),
                    tamam="Temizle", on_tamam=sil)
        self.katman.add_widget(d)
        self._diyalog = d

    # -- geçişler ------------------------------------------------------
    def seri_ac(self, slug: str, devam: bool = False):
        if not slug:
            return
        self.gezinme.ac("seri", {"slug": slug, "devam": devam})

    def arama_ac(self, sorgu: str | None = None):
        self.gezinme.ac("arama", {"sorgu": sorgu or ""}, sekme="kesfet")

    def okuyucu_ac(self, *, slug: str = "", bolum: float = 0, seri_adi: str = "",
                   bolum_adi: str = "", baslangic=None, sonraki=None,
                   yol: str | None = None, cevrimdisi: bool = False):
        if self.okuyucu is None:
            self.okuyucu = _tembel("ekranlar.okuyucu.OkuyucuEkrani")(uygulama=self)
            self.katman.add_widget(self.okuyucu)
        self.okuyucu.ac(slug=slug, bolum=bolum, seri_adi=seri_adi,
                        bolum_adi=bolum_adi, baslangic=baslangic,
                        sonraki=sonraki, yol=yol, cevrimdisi=cevrimdisi,
                        geri=self._okuyucu_kapandi)

    def _okuyucu_kapandi(self):
        if self.okuyucu is not None:
            try:
                self.okuyucu.ekran_ayarlari(acik=False)
            except Exception:  # noqa: BLE001
                pass
        ekran = self._ekranlar.get(self._aktif_ekran)
        if ekran is not None:
            try:
                ekran.ekrana_gir()
            except Exception:  # noqa: BLE001
                pass

    def yerel_dosya_ac(self, yol: str):
        self.okuyucu_ac(yol=yol, slug="yerel", bolum=0, seri_adi="Yerel dosya",
                        bolum_adi=os.path.basename(yol), cevrimdisi=True)

    # -- tema ----------------------------------------------------------
    def tema_degisti(self):
        Window.clearcolor = T.arka
        self._cubuk.tema_uygula()
        self._cubuk._ciz()

    def _animasyon_kis(self, *_):
        pass

    # -- bildirim ------------------------------------------------------
    def bildir(self, metin: str, tur: str = "bilgi"):
        try:
            self.bildirim.goster(metin, tur)
        except Exception:  # noqa: BLE001
            gunluk.bilgi("bildirim", metin)

    # -- arka plan işleri ---------------------------------------------
    def _arka_isler(self):
        if ayar.al("yeni_bolum_kontrol"):
            self.yeni_bolum_denetle(False)
        if ayar.al("guncelleme_kontrol"):
            self.guncelleme_denetle(False)
        try:
            from servisler import indirme
            indirme.MOTOR.baslat()
        except Exception as e:  # noqa: BLE001
            gunluk.uyari("indirme motoru başlatılamadı", e)

    def yeni_bolum_denetle(self, elle: bool = False):
        from servisler import bildirim as bildirim_servisi

        def is_():
            return bildirim_servisi.denetle(zorla=elle)

        def bitti(r):
            if r.get("yeni"):
                self.bildir(f"{len(r['yeni'])} seride yeni bölüm", "ok")
                self.kutuphane_tazele()
            elif elle:
                self.bildir("Yeni bölüm yok")

        arka.arka(is_, bitti=bitti, hata=lambda e: (
            elle and self.bildir("Denetlenemedi", "hata")), ad="yeni-bolum")

    def guncelleme_denetle(self, elle: bool = False):
        from servisler import guncelleme

        def is_():
            return guncelleme.denetle()

        def bitti(r):
            if not r:
                if elle:
                    self.bildir(guncelleme.metin(None))
                return
            self._menude(f"Yeni sürüm {r['surum']}",
                         [("İndirme sayfasını aç", lambda: self._link(r.get("url"))),
                          ("Daha sonra", lambda: None)],
                         iptal="Kapat")

        arka.arka(is_, bitti=bitti, hata=lambda e: None, ad="guncelleme")

    def _link(self, url: str):
        if not url:
            return
        try:
            from jnius import autoclass  # type: ignore
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            i = Intent(Intent.ACTION_VIEW)
            i.setData(Uri.parse(url))
            android.aktivite().startActivity(i)
        except Exception as e:  # noqa: BLE001
            gunluk.uyari("link açılamadı", e)
            self.bildir("Bağlantı açılamadı", "hata")

    def kaynak_degisti(self):
        for e in self._ekranlar.values():
            for ad in ("_yuklendi", "_kuruldu", "_arandi"):
                if hasattr(e, ad):
                    setattr(e, ad, False if isinstance(getattr(e, ad), bool) else "")
        y = self.gezinme.yiginler["kesfet"]
        y.sifirla()
        self._goster("kesfet", "kesfet", {})
        self.bildir("Kaynak değişti", "ok")

    def kutuphane_tazele(self):
        e = self._ekranlar.get("kutuphane")
        if e is not None:
            try:
                e._yuklendi = False
                e.yukle()
            except Exception:  # noqa: BLE001
                pass

    # -- kilit ---------------------------------------------------------
    def _kilidi_baslat(self):
        from servisler import kilit as kilit_servisi
        if ayar.al("kilit") == "kapali" or not kilit_servisi.var_mi():
            return
        from bilesenler.kilit_ekrani import KilitKatmani
        self.kilit = KilitKatmani(uygulama_=self)
        self.kilit.size_hint = (1, 1)
        self.katman.add_widget(self.kilit)
        self.kilit.ac()
        if ayar.al("gizle_son_uygulama"):
            android.son_uygulama_gizle(True)

    def ayar_kilit(self) -> str:
        return ayar.al("kilit")

    def kilit_acildi(self):
        if self.kilit is not None:
            self.kilit.kapat()

    def kilit_ayarla(self, tur: str | None):
        from servisler import kilit as kilit_servisi
        if not tur:
            kilit_servisi.kaldir()
            self.kilit_acildi()
            return
        self.pin_belirle(tur)

    def pin_belirle(self, tur: str = "pin"):
        from bilesenler.denetimler import MetinAlani
        from servisler import kilit as kilit_servisi
        a1 = MetinAlani("Yeni PIN (en az 4 hane)", temizle=False)
        a2 = MetinAlani("PIN tekrar", temizle=False)
        kutu = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(112),
                         spacing=BOSLUK["xs"])
        kutu.add_widget(a1)
        kutu.add_widget(a2)

        def kaydet():
            p1, p2 = a1.giris.text.strip(), a2.giris.text.strip()
            if p1 != p2:
                self.bildir("PIN'ler uyuşmuyor", "hata")
                return
            if kilit_servisi.pin_belirle(p1):
                if tur == "biyometri":
                    ayar.yaz(kilit="biyometri")
                self.bildir("Kilit açıldı", "ok")
            else:
                self.bildir("PIN en az 4 hane olmalı", "hata")

        d = Diyalog("Uygulama kilidi", kutu, tamam="Kaydet", on_tamam=kaydet)
        self.katman.add_widget(d)
        self._diyalog = d

    def yedek_geri_yukle(self, yol: str):
        from servisler import yedek

        def is_():
            return yedek.ice_aktar(yol, birlestir=True)

        def bitti(r):
            self.bildir(f"Geri yüklendi · {r.get('kutuphane')} seri", "ok")
            self.kutuphane_tazele()
            e = self._ekranlar.get("gecmis")
            if e is not None:
                e.tazele()

        arka.arka(is_, bitti=bitti,
                  hata=lambda e: self.bildir("Yedek okunamadı", "hata"), ad="yedek")

    # -- oturum --------------------------------------------------------
    def _hepsini_kaydet(self):
        for anahtar, e in self._ekranlar.items():
            try:
                e.durum_kaydet()
            except Exception as ex:  # noqa: BLE001
                gunluk.uyari("durum kaydet", anahtar, ex)
        try:
            oturum.gezinmeden_al(self.gezinme)
            oturum.hemen_yaz()
        except Exception as e:  # noqa: BLE001
            gunluk.uyari("oturum yaz", e)

    def _aralikli_kayit(self):
        self._hepsini_kaydet()
        Clock.schedule_once(lambda dt: self._aralikli_kayit(), 60)

    # -- hata yakalama -------------------------------------------------
    def _istisna_kancasi(self):
        eski = sys.excepthook

        def kanca(tur, deger, iz):
            try:
                gunluk.hata("yakalanmamış istisna",
                            "".join(traceback.format_exception(tur, deger, iz))[:4000])
            except Exception:  # noqa: BLE001
                pass
            eski(tur, deger, iz)

        sys.excepthook = kanca
        try:
            from kivy.base import ExceptionHandler, ExceptionManager

            class _Yakala(ExceptionHandler):
                def handle_exception(self, inst):
                    gunluk.hata("kivy istisna", type(inst).__name__, inst)
                    return ExceptionManager.PASS

            ExceptionManager.add_handler(_Yakala())
        except Exception:  # noqa: BLE001
            pass


def _aralik_coz(metin: str, gecerli: list[float]) -> list[float]:
    """'1-5, 8, 12-14' → [1,2,3,4,5,8,12,13,14] (geçerli bölümlerle sınırlı)."""
    kume: set[float] = set()
    izinli = set(float(x) for x in gecerli)
    for parca in (metin or "").replace(";", ",").split(","):
        parca = parca.strip()
        if not parca:
            continue
        if "-" in parca:
            a, _, b = parca.partition("-")
            try:
                bas, son = float(a), float(b)
            except ValueError:
                continue
            if bas > son:
                bas, son = son, bas
            for v in izinli:
                if bas - 1e-6 <= v <= son + 1e-6:
                    kume.add(v)
        else:
            try:
                v = float(parca)
            except ValueError:
                continue
            if v in izinli:
                kume.add(v)
    return sorted(kume)


def main():
    MangaApp().run()


if __name__ == "__main__":
    main()
