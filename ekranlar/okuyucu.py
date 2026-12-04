"""Okuyucu ekranı — webtoon (dikey), sayfa sayfa ve çift sayfa modları.

Öne çıkanlar:
* **Dokunarak zoom YOK**: `multitouch_on_demand = True`, Scatter kullanılmaz,
  çift dokunma/sıkıştırma yok sayılır. Zoom yalnızca alt çubuktaki +/− ile,
  her basışta %1, basılı tutunca hızlanarak (bkz. bilesenler/zoom_dugmesi.py).
* Zoom'da **odak noktası korunur**: yeniden ölçeklemeden önce ekranın ortasındaki
  içerik oranı hesaplanır, ölçekten sonra aynı içerik noktası aynı yerde kalacak
  şekilde `scroll_y` ayarlanır.
* Tembel yükleme + ön yükleme (ayar: 0-5 sayfa), doku belleği tavanı,
  ekran dışı dokuların serbest bırakılması, uzun görsellerde parçalı (tile) çizim.
* Tek dokunuş çubukları açar/kapatır; dokunma bölgeleri (sol/orta/sağ)
  ayarlanabilir; donanım ses tuşlarıyla sayfa çevirme.
* Parlaklık ve sarı filtre katmanı, ekranı açık tutma, immersive tam ekran.
* Bölüm/sayfa konumu oturuma ve veritabanına yazılır → geri dönüşte aynı yer.
"""
from __future__ import annotations

import time

from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Rectangle, RoundedRectangle
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.widget import Widget

from bilesenler.denetimler import Dugme, IkonDugme
from bilesenler.sayfa_gorseli import HAVUZ, SayfaGorseli, sayfa_verisi_yukle
from bilesenler.taban import BasDugme, TemaWidget
from bilesenler.zoom_dugmesi import ZOOM_MAKS, ZOOM_MIN, ZoomDugmesi
from cekirdek import ag, android, arka, ayar, gunluk, oturum, veri
from servisler import okuma_kaynagi
from tema.palet import BOSLUK, DOKUNMA_MIN, HAREKET, T, YARICAP, karistir, sp

MODLAR = ("webtoon", "sayfa", "cift")


class _SayfaKabuk(TemaWidget):
    """Bir sayfayı tutan, genişliğe göre ölçeklenen kap."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.gorsel = SayfaGorseli()
        self.add_widget(self.gorsel)
        self.bind(width=self._olcek, pos=self._yerles, size=self._yerles)

    def yukle(self, veri: bytes, kimlik: str):
        self.gorsel.yukle(veri, kimlik)
        self._olcek()

    def _olcek(self, *_):
        self.gorsel.genislik_ayarla(max(1, self.width))
        self.height = self.gorsel.height
        self._yerles()

    def _yerles(self, *_):
        self.gorsel.pos = self.pos
        self.gorsel.size = self.size

    def gorunur(self, py, ph):
        self.gorsel.gorunur_ayarla(py - self.y, ph)


class OkuyucuEkrani(Screen):
    """Tam ekran okuyucu."""

    def __init__(self, uygulama=None, **kw):
        super().__init__(**kw)
        self.uygulama = uygulama
        self.kaynak = None
        self.slug = ""
        self.seri_adi = ""
        self.bolum = 0.0
        self.bolum_adi = ""
        self.kaynak_anahtari = None
        self.cevrimdisi = False
        self.mod = "webtoon"
        self.yon = "soldan"
        self.zoom = 1.0
        self.sayfa_no = 0
        self._kabuklar: list[_SayfaKabuk] = []
        self._yuklenen: set[int] = set()
        self._bar_acik = True
        self._son_kaydetme = 0.0
        self._sonraki_bolum = None
        self._kaydirma_olay = None
        self._kapatma = None
        self.multitouch_on_demand = True
        self._arayuz_kur()

    # ================================================================ arayüz
    def _arayuz_kur(self):
        self.kok = FloatLayout()
        self.add_widget(self.kok)

        # -- içerik alanı ------------------------------------------------
        self.kaydir = ScrollView(do_scroll_x=False, do_scroll_y=True,
                                 bar_width=dp(3), scroll_type=["bars", "content"],
                                 effect_cls="ScrollEffect")
        self.icerik = BoxLayout(orientation="vertical", size_hint_y=None,
                                spacing=0)
        self.icerik.bind(minimum_height=self.icerik.setter("height"))
        self.kaydir.add_widget(self.icerik)
        self.kok.add_widget(self.kaydir)
        self.kaydir.bind(scroll_y=self._kaydirildi)

        # -- yarı saydam katmanlar (parlaklık + sarı filtre) --------------
        self.katman = TemaWidget()
        self.katman.size_hint = (None, None)
        self.katman.opacity = 0
        self.kok.add_widget(self.katman)
        self.katman.bind(pos=self._katman_ciz, size=self._katman_ciz)

        # -- dokunma bölgeleri -------------------------------------------
        self.dokunma = _DokunmaAlani(okuyucu=self)
        self.kok.add_widget(self.dokunma)

        # -- üst çubuk ---------------------------------------------------
        self.ust = _Cubuk(yukseklik=56)
        self.ust.pos_hint = {"top": 1}
        self.geri_btn = IkonDugme("geri", boyut=48)
        self.geri_btn.bind(on_release=lambda *_: self.kapat())
        self.ust.ekle(self.geri_btn)
        basliklar = BoxLayout(orientation="vertical", padding=[0, dp(8)])
        self.baslik = Label(text="", font_size=sp(15), bold=True, color=T.metin,
                            halign="left", valign="bottom", shorten=True)
        self.baslik.bind(size=lambda *_: setattr(self.baslik, "text_size", self.baslik.size))
        basliklar.add_widget(self.baslik)
        self.alt_baslik = Label(text="", font_size=sp(11), color=T.soluk,
                                halign="left", valign="top", shorten=True)
        self.alt_baslik.bind(size=lambda *_: setattr(self.alt_baslik, "text_size",
                                                     self.alt_baslik.size))
        basliklar.add_widget(self.alt_baslik)
        self.ust.ekle(basliklar)
        self.mod_btn = IkonDugme("liste", boyut=48)
        self.mod_btn.bind(on_release=lambda *_: self.mod_degistir())
        self.ust.ekle(self.mod_btn)
        self.menu_btn = IkonDugme("menu", boyut=48)
        self.menu_btn.bind(on_release=lambda *_: self.menu_ac())
        self.ust.ekle(self.menu_btn)
        self.kok.add_widget(self.ust)

        # -- alt çubuk ---------------------------------------------------
        self.alt = _Cubuk(yukseklik=92)
        self.alt.pos_hint = {"y": 0}
        satir1 = BoxLayout(size_hint_y=None, height=dp(36), spacing=BOSLUK["xs"],
                           padding=[BOSLUK["s"], 0])
        self.onceki_btn = IkonDugme("sol", boyut=40)
        self.onceki_btn.bind(on_release=lambda *_: self.sayfa_git(self.sayfa_no - 1))
        satir1.add_widget(self.onceki_btn)
        self.kaydirici = Slider(min=1, max=1, value=1, step=1,
                                cursor_size=(dp(14), dp(14)),
                                background_width=dp(3))
        self.kaydirici.bind(value=self._kaydirici_degisti)
        satir1.add_widget(self.kaydirici)
        self.sonraki_btn = IkonDugme("sag", boyut=40)
        self.sonraki_btn.bind(on_release=lambda *_: self.sayfa_git(self.sayfa_no + 1))
        satir1.add_widget(self.sonraki_btn)
        self.sayfa_etiket = Label(text="1 / 1", font_size=sp(12), color=T.soluk,
                                  size_hint=(None, 1), width=dp(64), halign="center")
        satir1.add_widget(self.sayfa_etiket)
        self.alt.ekle(satir1)

        satir2 = BoxLayout(size_hint_y=None, height=dp(52), spacing=BOSLUK["xs"],
                           padding=[BOSLUK["s"], 0])
        # düğme değeri doğrudan hedefi verir (sınır düğmede); sıçrama olmaz
        self.eksi = ZoomDugmesi(-1, 0.01, on_degis=self.zoom_ayarla)
        self.arti = ZoomDugmesi(+1, 0.01, on_degis=self.zoom_ayarla)
        self.zoom_etiket = Label(text="%100", font_size=sp(13), bold=True,
                                 color=T.metin, size_hint=(None, 1), width=dp(56),
                                 halign="center")
        self.zoom_sifirla = BasDugme(size_hint=(None, 1), width=dp(56))
        self.zoom_sifirla.add_widget(Label(text="Sığdır", font_size=sp(10), color=T.soluk))
        self.zoom_sifirla.bind(on_release=lambda *_: self.zoom_ayarla(1.0))
        satir2.add_widget(self.eksi)
        satir2.add_widget(self.arti)
        satir2.add_widget(self.zoom_etiket)
        satir2.add_widget(self.zoom_sifirla)
        satir2.add_widget(Widget())
        self.sari_btn = IkonDugme("damla", boyut=44)
        self.sari_btn.bind(on_release=lambda *_: self.sari_degistir())
        satir2.add_widget(self.sari_btn)
        self.parlak_btn = IkonDugme("parlak", boyut=44)
        self.parlak_btn.bind(on_release=lambda *_: self.parlaklik_degistir())
        satir2.add_widget(self.parlak_btn)
        self.alt.ekle(satir2)
        self.kok.add_widget(self.alt)

        self._barlari_yerlestir()
        Window.bind(size=lambda *_: self._barlari_yerlestir(),
                    on_keyboard=self._tus)
        T.dinle(self._tema)
        self._tema()

    def _tema(self):
        try:
            self.katman._ciz() if hasattr(self.katman, "_ciz") else None
            self._katman_ciz()
            self.ust._ciz()
            self.alt._ciz()
        except Exception:  # noqa: BLE001
            pass

    def _barlari_yerlestir(self, *_):
        w, h = Window.size
        self.kaydir.size_hint = (None, None)
        self.kaydir.size = (w, h)
        self.kaydir.pos = (0, 0)
        self.katman.size = (w, h)
        self.katman.pos = (0, 0)
        self.dokunma.size = (w, h)
        self.dokunma.pos = (0, 0)
        self.ust.width = w
        self.ust.y = h - self.ust.height
        self.alt.width = w
        self.alt.y = 0
        self._katman_ciz()
        self._genislik_uygula()

    def _katman_ciz(self, *_):
        self.katman.canvas.clear()
        parlak = float(ayar.al("parlaklik") or 1.0)
        sari = float(ayar.al("sari_filtre") or 0.0)
        with self.katman.canvas:
            if parlak < 0.995:
                Color(0, 0, 0, (1.0 - parlak) * 0.85)
                Rectangle(pos=(0, 0), size=self.katman.size)
            if sari > 0.005:
                Color(1.0, 0.76, 0.32, sari * 0.35)
                Rectangle(pos=(0, 0), size=self.katman.size)

    # ================================================================ açma
    def ac(self, *, slug: str, bolum: float, seri_adi: str = "", bolum_adi: str = "",
           kaynak_anahtari: str | None = None, yol: str | None = None,
           cevrimdisi: bool = False, baslangic: int | None = None,
           sonraki=None, geri=None):
        """Okuyucuyu bir bölümle aç. `yol` verilirse yerel dosya (CBZ/klasör)."""
        self._temizle()
        self._yol_verisi = yol
        self.slug = slug or ""
        self.bolum = float(bolum or 0)
        self.seri_adi = seri_adi or ""
        self.bolum_adi = bolum_adi or ""
        self.kaynak_anahtari = kaynak_anahtari
        self.cevrimdisi = cevrimdisi
        self.sonraki_bolum = sonraki
        self._geri_cb = geri
        self.mod = ayar.al("okuma_modu") if ayar.al("okuma_modu") in MODLAR else "webtoon"
        self.yon = ayar.al("okuma_yonu")
        self.zoom = ayar.zoom_al(slug) if slug else 1.0
        for d in (getattr(self, "eksi", None), getattr(self, "arti", None)):
            if d is not None:
                d.deger = self.zoom
        self.baslik.text = self.seri_adi or slug or "Okuyucu"
        self.alt_baslik.text = self._bolum_metni()
        self.ekran_ayarlari(acik=True)
        self._yukle(baslangic)

    def _bolum_metni(self) -> str:
        b = self.bolum_adi or (f"Bölüm {self.bolum:g}" if self.bolum else "")
        mod = {"webtoon": "Webtoon", "sayfa": "Sayfa", "cift": "Çift sayfa"}.get(self.mod, "")
        return " · ".join(x for x in (b, mod, "Çevrimdışı" if self.cevrimdisi else "") if x)

    def _yukle(self, baslangic: int | None):
        self._durum_goster("Yükleniyor…")

        def is_():
            if self._yol_verisi:
                k = okuma_kaynagi.YerelKaynak(self._yol_verisi)
                k.hazirla()
                return k
            urls = veri.sayfalar(self.slug, self.bolum, self.kaynak_anahtari)
            k = okuma_kaynagi.CevrimiciKaynak(self.slug, self.bolum, urls)
            k.hazirla()
            return k

        def bitti(k):
            self.kaynak = k
            self._sayfalari_kur()
            hedef = baslangic
            if hedef is None:
                konum = veri.konum(self.slug, self.bolum, self.kaynak_anahtari) if self.slug else None
                hedef = int(konum["sayfa"]) if konum else 0
            if self.mod in ("sayfa", "cift"):
                self.sayfa_git(hedef or 0, aninda=True)
            else:
                Clock.schedule_once(lambda dt: self._webtoon_konum(hedef or 0), 0.15)
            self._kaydet(zorla=True)
            veri.gecmise_yaz(self.slug, self.seri_adi, self.bolum, self.bolum_adi,
                             hedef or 0, k.toplam, self.cevrimdisi, self.kaynak_anahtari)

        def hata(e):
            self._durum_goster(str(e) or "Bölüm açılamadı", hata=True)

        self._is = arka.arka(is_, bitti=bitti, hata=hata, ad="bolum-yukle")

    def _durum_goster(self, metin: str, hata: bool = False):
        self.icerik.clear_widgets()
        lbl = Label(text=metin, font_size=sp(14), color=T.hata if hata else T.soluk,
                    halign="center", valign="middle", size_hint_y=None, height=dp(200))
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        self.icerik.add_widget(lbl)

    # ================================================================ sayfalar
    def _sayfalari_kur(self):
        self.icerik.clear_widgets()
        self._kabuklar = []
        self._yuklenen = set()
        toplam = self.kaynak.toplam if self.kaynak else 0
        for i in range(toplam):
            kab = _SayfaKabuk()
            kab.gorsel.size_hint = (None, None)
            self._kabuklar.append(kab)
            self.icerik.add_widget(kab)
        self.kaydirici.max = max(1, toplam)
        self.kaydirici.value = min(toplam, self.sayfa_no + 1) if toplam else 1
        self.sayfa_etiket.text = f"{min(toplam, self.sayfa_no + 1)} / {toplam}"
        self._genislik_uygula()
        self._gorunur_guncelle()
        self._ilk_yukleme()

    def _genislik_uygula(self):
        w, h = Window.size
        taban = w * self.zoom
        for kab in self._kabuklar:
            kab.width = taban

    def _ilk_yukleme(self):
        on = int(ayar.al("on_yukleme") or 2)
        hedef = range(0, min(len(self._kabuklar), 1 + on))
        for i in hedef:
            self._sayfa_yukle(i)

    def _sayfa_yukle(self, i: int):
        if i in self._yuklenen or i < 0 or i >= len(self._kabuklar):
            return
        self._yuklenen.add(i)
        kimlik = f"{self.slug}:{self.bolum:g}:{i}" if self.slug else f"{self._yol_verisi}:{i}"

        def is_():
            return sayfa_verisi_yukle(self.kaynak, i)

        def bitti(sonuc):
            veri_bytes, hata = sonuc
            if i >= len(self._kabuklar):
                return
            if veri_bytes:
                self._kabuklar[i].yukle(veri_bytes, kimlik)
            else:
                self._kabuklar[i].gorsel._hata = True
                gunluk.uyari("sayfa yüklenemedi", i, hata)
            self._gorunur_guncelle()

        arka.arka(is_, bitti=bitti, ad=f"sayfa-{i}")

    def _gorunur_guncelle(self, *_):
        if not self._kabuklar:
            return
        py = self.kaydir.y
        ph = self.kaydir.height
        on = int(ayar.al("on_yukleme") or 2)
        gorunen = []
        for i, kab in enumerate(self._kabuklar):
            if kab.y < py + ph and kab.top > py:
                gorunen.append(i)
        for i in gorunen:
            self._kabuklar[i].gorunur(py, ph)
        # ön yükleme: görünenlerin ±on komşusu
        if gorunen:
            ilk, son = max(0, gorunen[0] - on), min(len(self._kabuklar) - 1, gorunen[-1] + on)
            for i in range(ilk, son + 1):
                self._sayfa_yukle(i)
            self.sayfa_no = gorunen[0]

    def _kaydirildi(self, _w, deger):
        if not self._kabuklar:
            return
        if self.mod in ("sayfa", "cift"):
            return
        self._gorunur_guncelle()
        self._kaydet()
        oran = 1.0 - float(deger)
        if self.slug:
            oturum.kaydirma(f"oku:{self.slug}:{self.bolum:g}", oran)

    # ================================================================ zoom
    def zoom_degistir(self, delta: float):
        self.zoom_ayarla(self.zoom + delta)

    def zoom_ayarla(self, hedef: float):
        hedef = max(ZOOM_MIN, min(ZOOM_MAKS, float(hedef)))
        if abs(hedef - self.zoom) < 1e-6:
            self._zoom_etiketi()
            return
        # odak noktasını koru: ekran ortasındaki içerik oranı
        eski_yuk = self.icerik.height or 1
        ekran_orta = self.kaydir.y + self.kaydir.height / 2
        icerik_ust = self.icerik.top
        odak_oran = (icerik_ust - ekran_orta) / eski_yuk if eski_yuk else 0.0
        odak_oran = max(0.0, min(1.0, odak_oran))

        self.zoom = hedef
        self._genislik_uygula()
        self.icerik.do_layout()
        yeni_yuk = self.icerik.height or 1
        yeni_ust = self.icerik.top
        # aynı içerik noktası ekran ortasında kalsın
        istenen_ic_y = yeni_ust - odak_oran * yeni_yuk
        fark = istenen_ic_y - ekran_orta
        yeni_scroll = self.kaydir.scroll_y - (fark / yeni_yuk)
        self.kaydir.scroll_y = max(0.0, min(1.0, yeni_scroll))
        self._zoom_etiketi()
        self._gorunur_guncelle()
        if self.slug:
            ayar.zoom_yaz(self.slug, hedef)

    def _zoom_etiketi(self):
        self.zoom_etiket.text = f"%{int(round(self.zoom * 100))}"
        # düğmelerin iç değerini geçerli zoom ile hizala (seri başına hatırlanan)
        for d in (getattr(self, "eksi", None), getattr(self, "arti", None)):
            if d is not None:
                d.deger = self.zoom

    # ================================================================ modlar
    def mod_degistir(self, mod: str | None = None):
        sira = ["webtoon", "sayfa", "cift"]
        self.mod = mod if mod in MODLAR else sira[(sira.index(self.mod) + 1) % len(sira)]
        ayar.yaz(okuma_modu=self.mod)
        self.alt_baslik.text = self._bolum_metni()
        self.kaydir.do_scroll_x = self.mod == "cift"
        self._uygula_mod()

    def _uygula_mod(self):
        if self.mod == "webtoon":
            self.kaydir.scroll_type = ["bars", "content"]
            self.kaydir.do_scroll_y = True
            for kab in self._kabuklar:
                kab.width = Window.size[0] * self.zoom
            self.icerik.do_layout()
            self._gorunur_guncelle()
        elif self.mod == "sayfa":
            self.kaydir.do_scroll_y = False
            w = Window.size[0] * self.zoom
            for i, kab in enumerate(self._kabuklar):
                kab.width = w
                kab.gorsel.genislik_ayarla(w)
                kab.height = self.kaydir.height
            self.sayfa_git(self.sayfa_no, aninda=True)
        else:  # çift
            self.kaydir.do_scroll_y = False
            w = (Window.size[0] / 2) * self.zoom
            for kab in self._kabuklar:
                kab.width = w
                kab.gorsel.genislik_ayarla(w)
                kab.height = self.kaydir.height
            self.sayfa_git(self.sayfa_no, aninda=True)

    def sayfa_git(self, i: int, aninda: bool = False):
        if not self._kabuklar:
            return
        i = max(0, min(len(self._kabuklar) - 1, int(i)))
        if self.mod == "cift" and i % 2 == 1 and i > 0:
            i -= 1
        self.sayfa_no = i
        kab = self._kabuklar[i]
        if self.mod in ("sayfa", "cift"):
            # tek sayfa: kabı yüksekliğe sığdır, kaydırmayı başa al
            self._sayfa_yukle(i)
            oran = 0.0 if self.mod == "sayfa" else 0.0
            self.kaydir.scroll_y = 1.0 - oran
        else:
            hedef_y = self.icerik.top - kab.y - self.kaydir.height * 0.02
            ust = max(0.0, hedef_y)
            self.kaydir.scroll_y = 1.0 - (ust / max(1.0, self.icerik.height))
        self.kaydirici.value = i + 1
        self.sayfa_etiket.text = f"{i + 1} / {len(self._kabuklar)}"
        for j in range(i, min(len(self._kabuklar), i + 1 + int(ayar.al("on_yukleme") or 2))):
            self._sayfa_yukle(j)
        self._kaydet(zorla=True)

    def _kaydirici_degisti(self, _w, deger):
        if not self._kabuklar:
            return
        hedef = int(round(deger)) - 1
        if abs(hedef - self.sayfa_no) > 0:
            self.sayfa_git(hedef)

    def _webtoon_konum(self, i: int):
        if not self._kabuklar:
            return
        i = max(0, min(len(self._kabuklar) - 1, int(i)))
        kab = self._kabuklar[i]
        self.kaydir.scroll_y = max(0.0, min(1.0, 1.0 - (self.icerik.top - kab.y - self.kaydir.height * 0.02)
                                        / max(1.0, self.icerik.height)))
        self.sayfa_git(i)

    # ================================================================ çubuklar
    def barlari_degistir(self):
        self._bar_acik = not self._bar_acik
        if ayar.al("animasyon") == "kapali":
            self.ust.opacity = 1 if self._bar_acik else 0
            self.alt.opacity = 1 if self._bar_acik else 0
        else:
            from kivy.animation import Animation
            hedef = 1 if self._bar_acik else 0
            Animation(opacity=hedef, d=HAREKET["hizli"]).start(self.ust)
            Animation(opacity=hedef, d=HAREKET["hizli"]).start(self.alt)
        self.ust.disabled = not self._bar_acik
        self.alt.disabled = not self._bar_acik

    # ================================================================ ayarlar
    def ekran_ayarlari(self, acik: bool):
        try:
            if ayar.al("ekran_acik"):
                android.ekran_acik(acik)
            android.tam_ekran(bool(ayar.al("tam_ekran")) and acik)
            if acik and float(ayar.al("parlaklik") or 1.0) < 0.995:
                android.parlaklik(float(ayar.al("parlaklik")))
            elif not acik:
                android.parlaklik(None)
        except Exception:  # noqa: BLE001
            pass
        self._katman_ciz()

    def parlaklik_degistir(self):
        sira = [1.0, 0.8, 0.6, 0.45, 0.3]
        mevcut = float(ayar.al("parlaklik") or 1.0)
        yeni = sira[(min(range(len(sira)), key=lambda i: abs(sira[i] - mevcut)) + 1) % len(sira)]
        ayar.yaz(parlaklik=yeni)
        android.parlaklik(yeni if yeni < 0.995 else None)
        self._katman_ciz()
        self.uygulama.bildir(f"Parlaklık %{int(yeni * 100)}") if self.uygulama else None

    def sari_degistir(self):
        sira = [0.0, 0.35, 0.7, 1.0]
        mevcut = float(ayar.al("sari_filtre") or 0.0)
        yeni = sira[(min(range(len(sira)), key=lambda i: abs(sira[i] - mevcut)) + 1) % len(sira)]
        ayar.yaz(sari_filtre=yeni)
        self._katman_ciz()

    # ================================================================ dokunma
    def bolge_dokun(self, bolge: str):
        eylem = ayar.al(f"dokunma_{bolge}")
        if eylem == "menu":
            self.barlari_degistir()
        elif eylem == "ileri":
            self.sayfa_ileri()
        elif eylem == "geri":
            self.sayfa_geri()

    def sayfa_ileri(self):
        yon = 1 if self.yon == "sagdan" else 1
        if self.mod in ("sayfa", "cift"):
            adim = 2 if self.mod == "cift" else 1
            if self.sayfa_no + adim < len(self._kabuklar):
                self.sayfa_git(self.sayfa_no + adim)
            elif ayar.al("otomatik_sonraki"):
                self.sonraki_bolum_ac()
        else:
            # webtoon: bir sonraki sayfa yüksekliği kadar kaydır
            self.kaydir.scroll_y = max(0.0, self.kaydir.scroll_y - 0.15)

    def sayfa_geri(self):
        if self.mod in ("sayfa", "cift"):
            adim = 2 if self.mod == "cift" else 1
            if self.sayfa_no - adim >= 0:
                self.sayfa_git(self.sayfa_no - adim)
            else:
                self.kapat()
        else:
            self.kaydir.scroll_y = min(1.0, self.kaydir.scroll_y + 0.15)

    def _tus(self, _w, tus, _sc, kod=None):
        if tus == 27:            # geri
            self.kapat()
            return True
        if not ayar.al("ses_tuslari"):
            return False
        if tus in (1073741906, 79, 82):     # yukarı / ses+ (android 24/25)
            self.sayfa_geri()
            return True
        if tus in (1073741905, 80, 81):     # aşağı / ses−
            self.sayfa_ileri()
            return True
        return False

    # ================================================================ menü
    def menu_ac(self):
        if not self.uygulama:
            return
        from bilesenler.denetimler import Diyalog
        kutu = BoxLayout(orientation="vertical", spacing=BOSLUK["s"],
                         size_hint_y=None)
        kutu.bind(minimum_height=kutu.setter("height"))
        secenekler = [
            ("Okuma modu: " + {"webtoon": "Webtoon", "sayfa": "Sayfa",
                               "cift": "Çift sayfa"}[self.mod], self.mod_degistir),
            ("Okuma yönü: " + ("Sağdan sola" if self.yon == "soldan" else "Soldan sağa"),
             self._yon_degistir),
            ("Bu sayfaya yer imi", self._yerimi),
            ("Sonraki bölüm", self.sonraki_bolum_ac),
            ("Paylaş", self._paylas),
        ]
        for metin, cb in secenekler:
            d = Dugme(metin, "cizgi", yukseklik=46)
            d.bind(on_release=lambda w, c=cb: (self.uygulama.kapat_diyalog(), c()))
            kutu.add_widget(d)
        self.uygulama.diyalog_goster(Diyalog(baslik="Okuyucu", icerik=kutu,
                                             tamam="", iptal="Kapat"))

    def _yon_degistir(self):
        self.yon = "sagdan" if self.yon == "soldan" else "soldan"
        ayar.yaz(okuma_yonu=self.yon)

    def _yerimi(self):
        if not self.slug:
            return
        veri.veritabani.yerimi_ekle(self.kaynak_anahtari or ayar.al("kaynak"),
                                    self.slug, self.bolum, self.sayfa_no)
        if self.uygulama:
            self.uygulama.bildir("Yer imi eklendi", "ok")

    def _paylas(self):
        if self.slug:
            android.paylas(f"https://mangtto.com/manga/{self.slug}/{int(self.bolum)}",
                           "text/plain")

    def sonraki_bolum_ac(self):
        if self.sonraki_bolum:
            try:
                self.sonraki_bolum()
            except Exception:  # noqa: BLE001
                gunluk.hata("sonraki bölüm", istisna=True)
        elif self.uygulama:
            self.uygulama.bildir("Son bölümdesiniz")

    # ================================================================ kayıt
    def _kaydet(self, zorla: bool = False):
        simdi = time.time()
        if not zorla and simdi - self._son_kaydetme < 2.0:
            return
        self._son_kaydetme = simdi
        if self.slug:
            try:
                veri.konum_kaydet(self.slug, self.bolum, self.sayfa_no,
                                  len(self._kabuklar), self.mod, self.kaynak_anahtari)
            except Exception:  # noqa: BLE001
                pass
        oturum.okuyucu_durumu({
            "slug": self.slug, "bolum": self.bolum, "sayfa": self.sayfa_no,
            "mod": self.mod, "yol": getattr(self, "_yol_verisi", None) or "",
            "seri": self.seri_adi, "kaynak": self.kaynak_anahtari,
            "cevrimdisi": self.cevrimdisi,
        })

    # ================================================================ kapatma
    def _temizle(self):
        for kab in self._kabuklar:
            try:
                kab.gorsel.topla()
            except Exception:  # noqa: BLE001
                pass
        self._kabuklar = []
        self.icerik.clear_widgets()
        if self.kaynak is not None:
            try:
                self.kaynak.topla()
            except Exception:  # noqa: BLE001
                pass
        self.kaynak = None
        self._yol_verisi = None
        if getattr(self, "_is", None):
            self._is.iptal()
            self._is = None

    def kapat(self):
        self._kaydet(zorla=True)
        self.ekran_ayarlari(acik=False)
        self._temizle()
        HAVUZ.bosalt()
        if getattr(self, "_geri_cb", None):
            try:
                self._geri_cb()
            except Exception:  # noqa: BLE001
                pass

    def geri(self) -> bool:
        """Android geri tuşu: önce menü/çubuk, sonra okuyucudan çık."""
        if not self._bar_acik:
            self.barlari_degistir()
            return True
        self.kapat()
        return True

    def on_leave(self, *_):
        self._kaydet(zorla=True)

    def yeniden_ac(self, baslangic: int | None = None):
        """Arka plandan dönüşte konumu koru (yeniden yükleme yok)."""
        self.ekran_ayarlari(acik=True)
        if self.kaynak is None:
            d = oturum.okuyucu_durumu()
            if d:
                self.ac(slug=d.get("slug") or "", bolum=d.get("bolum") or 0,
                        seri_adi=d.get("seri") or "", kaynak_anahtari=d.get("kaynak"),
                        yol=d.get("yol") or None, cevrimdisi=bool(d.get("cevrimdisi")),
                        baslangic=baslangic or d.get("sayfa"))
        else:
            self._gorunur_guncelle()


class _DokunmaAlani(BasDugme):
    """Sayfa üzerindeki görünmez dokunma katmanı; üç bölgeye ayırır."""

    def __init__(self, okuyucu=None, **kw):
        super().__init__(**kw)
        self.okuyucu = okuyucu
        self._bas = None

    def on_touch_down(self, touch):
        if getattr(touch, "multitouch_sim", False):
            return False          # çok parmaklı simülasyon yok sayılır
        if self.collide_point(*touch.pos):
            self._bas = (touch.x, touch.y, time.time())
        return True

    def on_touch_up(self, touch):
        if self._bas is None:
            return True
        x0, y0, t0 = self._bas
        self._bas = None
        if not self.collide_point(*touch.pos):
            return True
        dx, dy = abs(touch.x - x0), abs(touch.y - y0)
        if dx > dp(12) or dy > dp(12) or time.time() - t0 > 0.5:
            return True         # kaydırma sayılır
        o = self.okuyucu
        if o is None:
            return True
        if o._bar_acik:
            o.barlari_degistir()
            return True
        w = self.width
        oran = touch.x / w if w else 0.5
        bolge = "sol" if oran < 0.32 else ("sag" if oran > 0.68 else "orta")
        o.bolge_dokun(bolge)
        return True


class _Cubuk(TemaWidget):
    """Üst/alt yarı saydam çubuk."""

    def __init__(self, yukseklik=56, **kw):
        super().__init__(**kw)
        self.size_hint = (None, None)
        self.height = dp(yukseklik)
        self._kutu = BoxLayout(spacing=BOSLUK["xs"], padding=[BOSLUK["xs"], 0])
        self.add_widget(self._kutu)
        self.bind(pos=self._ciz, size=self._ciz)
        T.dinle(self.tema_uygula)

    def ekle(self, w):
        self._kutu.add_widget(w)

    def tema_uygula(self):
        self._ciz()

    def _ciz(self, *_):
        self.canvas.before.clear()
        with self.canvas.before:
            Color(*T.arka[:3], 0.94)
            Rectangle(pos=self.pos, size=self.size)
            Color(*T.cizgi)
            Line(points=[self.x, self.y, self.right, self.y], width=dp(1))
