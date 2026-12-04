"""Ayarlar + Tanılama.

Bölümler: Görünüm (tema, vurgu, yazı boyutu, animasyon, gezinme), Okuyucu
(mod, yön, parlaklık, sarı filtre, ön yükleme, dokunma bölgeleri, ses tuşları),
Kaynak, Kütüphane/bildirim, İndirme, Gizlilik/kilit, Yedekleme, Güncelleme,
Tanılama (hata günlüğü, kopyala/paylaş, temizle).

Tema/vurgu değişimi ANINDA uygulanır: `T.uygula()` çağrılır, tüm bileşenler
`T.dinle` ile kendini yeniler; arayüz yeniden kurulmaz, gezinme yığını ve
ekran durumları korunur (istek 2.4).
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

from bilesenler.denetimler import (Anahtar, AyarSatiri, Cip, Dugme, IkonDugme,
                                   MetinAlani)
from bilesenler.taban import TemaWidget
from ekranlar.taban import TabanEkran
from cekirdek import (android, ayar, depo, gunluk, oturum, veri,
                      veritabani as db)
from kaynaklar import kayit
from servisler import indirme, yedek
from tema.palet import BOSLUK, T, TEMALAR, VURGULAR, YARICAP, sp


class _Bolum(TemaWidget):
    """Ayarlar bölüm başlığı."""

    def __init__(self, baslik="", **kw):
        super().__init__(**kw)
        self.size_hint_y = None
        self.height = dp(40)
        lbl = Label(text=baslik, font_size=sp(12), bold=True, color=T.vurgu,
                    halign="left", valign="bottom", padding=[BOSLUK["l"], 0])
        lbl.bind(size=lambda *_: setattr(lbl, "text_size", lbl.size))
        self.add_widget(lbl)


class AyarlarEkrani(TabanEkran):
    anahtar = "ayarlar"
    baslik = "Ayarlar"

    def arayuz_kur(self):
        self.ust = self.ust_baslik("Ayarlar", geri=False)
        self.govde = FloatLayout()
        self.kok.add_widget(self.govde)
        self.kaydir = ScrollView(do_scroll_x=False)
        self.icerik = BoxLayout(orientation="vertical", size_hint_y=None,
                                spacing=dp(1), padding=[0, 0, 0, BOSLUK["xl"]])
        self.icerik.bind(minimum_height=self.icerik.setter("height"))
        self.kaydir.add_widget(self.icerik)
        self.govde.add_widget(self.kaydir)
        self._kuruldu = False

    # -- yaşam ---------------------------------------------------------
    def ekrana_gir(self):
        if self._kuruldu:
            self._tanilama_tazele()
            return
        self._kuruldu = True
        self._ciz()
        Clock.schedule_once(lambda dt: self._kaydirma_uygula(), 0.1)

    def durum_kaydet(self):
        try:
            self.kaydirma_kaydet("ayarlar", 1.0 - self.kaydir.scroll_y)
        except Exception:  # noqa: BLE001
            pass

    def _kaydirma_uygula(self):
        oran = self.kaydirma_al("ayarlar")
        if oran:
            self.kaydir.scroll_y = 1.0 - float(oran)

    def _yeniden(self):
        self._kuruldu = True
        y = self.kaydir.scroll_y
        self._ciz()
        Clock.schedule_once(lambda dt: setattr(self.kaydir, "scroll_y", y), 0)

    # -- çizim ---------------------------------------------------------
    def _ciz(self):
        self.icerik.clear_widgets()
        self._gorunum()
        self._okuyucu()
        self._kaynak()
        self._kutuphane()
        self._indirme()
        self._gizlilik()
        self._yedek()
        self._guncelleme()
        self._tanilama()
        self._hakkinda()

    def _satir(self, baslik, aciklama="", sag=None, on_bas=None):
        s = AyarSatiri(baslik, aciklama, sag=sag, on_bas=on_bas)
        self.icerik.add_widget(s)
        return s

    def _secenek_satiri(self, baslik, secenekler, mevcut, on_sec, aciklama=""):
        """Yatay çip seçici satırı."""
        kap = TemaWidget(size_hint_y=None, height=dp(44))
        y = BoxLayout(padding=[BOSLUK["l"], 0], spacing=BOSLUK["xs"])
        for deger, ad in secenekler:
            c = Cip(ad, secili=(deger == mevcut))
            c.bind(on_release=lambda w, d=deger: on_sec(d))
            y.add_widget(c)
        y.add_widget(Widget())
        kap.add_widget(y)
        self.icerik.add_widget(_Bolum(baslik))
        self.icerik.add_widget(kap)
        return kap

    # -- bölümler ------------------------------------------------------
    def _gorunum(self):
        self.icerik.add_widget(_Bolum("Görünüm"))
        temalar = [(k, v["ad"]) for k, v in TEMALAR.items()] + [("sistem", "Sistem")]
        self._secenek_satiri("Tema", temalar, ayar.al("tema"), self._tema_sec)
        vurgular = [(k, k.title()) for k in VURGULAR]
        self._secenek_satiri("Vurgu rengi", vurgular, ayar.al("vurgu"), self._vurgu_sec)
        self._secenek_satiri("Yazı boyutu",
                             [(0.9, "Küçük"), (1.0, "Normal"), (1.15, "Büyük"),
                              (1.3, "Çok büyük")],
                             self._en_yakin(ayar.al("yazi_olcek"), [0.9, 1.0, 1.15, 1.3]),
                             self._yazi_sec)
        self._secenek_satiri("Animasyonlar",
                             [("sistem", "Sistem"), ("acik", "Açık"), ("kapali", "Azalt")],
                             ayar.al("animasyon"),
                             lambda d: (ayar.yaz(animasyon=d), self._yeniden()))
        self._secenek_satiri("Gezinme çubuğu",
                             [("otomatik", "Otomatik"), ("alt", "Alt"), ("ray", "Yan ray")],
                             ayar.al("gezinme"),
                             lambda d: (ayar.yaz(gezinme=d), self.app.gezinme_cubugu_kur()))

    @staticmethod
    def _en_yakin(deger, secenekler):
        return min(secenekler, key=lambda x: abs(x - float(deger or 1.0)))

    def _tema_sec(self, deger):
        ayar.yaz(tema=deger)
        T.uygula(deger, ayar.al("vurgu"))
        self.app.tema_degisti()

    def _vurgu_sec(self, deger):
        ayar.yaz(vurgu=deger)
        T.uygula(ayar.al("tema"), deger)
        self.app.tema_degisti()

    def _yazi_sec(self, deger):
        ayar.yaz(yazi_olcek=deger)
        self.app.bildir("Yazı boyutu tam yeniden başlatmada uygulanır")

    def _okuyucu(self):
        self.icerik.add_widget(_Bolum("Okuyucu"))
        self._secenek_satiri("Okuma modu",
                             [("webtoon", "Webtoon"), ("sayfa", "Sayfa"),
                              ("cift", "Çift sayfa")],
                             ayar.al("okuma_modu"),
                             lambda d: ayar.yaz(okuma_modu=d))
        self._secenek_satiri("Okuma yönü",
                             [("soldan", "Sağdan sola (manga)"),
                              ("sagdan", "Soldan sağa")],
                             ayar.al("okuma_yonu"),
                             lambda d: ayar.yaz(okuma_yonu=d))
        self._secenek_satiri("Sol bölge", [("geri", "Geri"), ("ileri", "İleri"),
                                          ("menu", "Menü"), ("yok", "Yok")],
                             ayar.al("dokunma_sol"),
                             lambda d: ayar.yaz(dokunma_sol=d))
        self._secenek_satiri("Orta bölge", [("menu", "Menü"), ("ileri", "İleri"),
                                           ("geri", "Geri"), ("yok", "Yok")],
                             ayar.al("dokunma_orta"),
                             lambda d: ayar.yaz(dokunma_orta=d))
        self._secenek_satiri("Sağ bölge", [("ileri", "İleri"), ("geri", "Geri"),
                                          ("menu", "Menü"), ("yok", "Yok")],
                             ayar.al("dokunma_sag"),
                             lambda d: ayar.yaz(dokunma_sag=d))
        self._secenek_satiri("Parlaklık",
                             [(1.0, "%100"), (0.8, "%80"), (0.6, "%60"), (0.4, "%40")],
                             self._en_yakin(ayar.al("parlaklik"), [1.0, 0.8, 0.6, 0.4]),
                             lambda d: (ayar.yaz(parlaklik=d), android.parlaklik(d)))
        self._secenek_satiri("Sarı filtre",
                             [(0.0, "Kapalı"), (0.35, "Az"), (0.7, "Orta"), (1.0, "Tam")],
                             self._en_yakin(ayar.al("sari_filtre"), [0.0, 0.35, 0.7, 1.0]),
                             lambda d: ayar.yaz(sari_filtre=d))
        self._secenek_satiri("Ön yükleme",
                             [(0, "Kapalı"), (2, "2 sayfa"), (3, "3 sayfa"), (5, "5 sayfa")],
                             int(ayar.al("on_yukleme") or 0),
                             lambda d: ayar.yaz(on_yukleme=int(d)))
        self._satir("Ekranı açık tut", "Okurken ekran kararmasın",
                    Anahtar(ayar.al("ekran_acik"), self._ekran_acik))
        self._satir("Tam ekran (immersive)", "Çubuklar gizlenir",
                    Anahtar(ayar.al("tam_ekran"), self._tam_ekran))
        self._satir("Ses tuşlarıyla sayfa çevir", "Ses + / −",
                    Anahtar(ayar.al("ses_tuslari"),
                            lambda v: ayar.yaz(ses_tuslari=v)))

    def _ekran_acik(self, deger):
        ayar.yaz(ekran_acik=deger)
        android.ekran_acik(deger)

    def _tam_ekran(self, deger):
        ayar.yaz(tam_ekran=deger)
        android.tam_ekran(deger)

    def _kaynak(self):
        self.icerik.add_widget(_Bolum("Kaynak"))
        kaynaklar = [(k.anahtar, k.ad) for k in kayit.hepsi()]
        if not kaynaklar:
            kaynaklar = [("mangtto", "Mangitto")]
        self._secenek_satiri("Kaynak", kaynaklar, ayar.al("kaynak"), self._kaynak_sec)
        self._satir("Arama geçmişini temizle", f"{len(ayar.al('arama_gecmisi') or [])} kayıt",
                    on_bas=self._arama_gecmisi_temizle)

    def _kaynak_sec(self, deger):
        ayar.yaz(kaynak=deger)
        veri.onbellek_bosalt()
        self.app.kaynak_degisti()

    def _arama_gecmisi_temizle(self):
        ayar.arama_gecmisi_temizle()
        self.app.bildir("Arama geçmişi temizlendi")
        self._yeniden()

    def _kutuphane(self):
        self.icerik.add_widget(_Bolum("Kütüphane ve bildirim"))
        self._satir("Yeni bölüm kontrolü", "Uygulama açılışında kütüphaneyi denetle",
                    Anahtar(ayar.al("yeni_bolum_kontrol"),
                            lambda v: ayar.yaz(yeni_bolum_kontrol=v)))
        self._satir("Bildirim göster", "Yeni bölüm bulununca",
                    Anahtar(ayar.al("bildirim"),
                            lambda v: ayar.yaz(bildirim=v)))
        self._satir("Yeni bölümleri şimdi denetle", "Kütüphanedeki tüm seriler",
                    on_bas=lambda: self.app.yeni_bolum_denetle(True))

    def _indirme(self):
        self.icerik.add_widget(_Bolum("İndirme ve depolama"))
        d = indirme.MOTOR.depolama()
        self._satir("Depolama kullanımı",
                    f"{d['metin']} · boş {d['bos_mb']} MB")
        self._secenek_satiri("Eşzamanlı indirme",
                             [(2, "2"), (4, "4"), (6, "6"), (8, "8")],
                             int(ayar.al("paralel") or 6),
                             lambda d: ayar.yaz(paralel=int(d)))
        self._satir("Okunan bölümleri otomatik sil",
                    "Yer açmak için okunduktan sonra silinir",
                    Anahtar(ayar.al("okunan_sil"),
                            lambda v: ayar.yaz(okunan_sil=v)))
        self._secenek_satiri("Boş alan uyarısı",
                             [(500, "500 MB"), (1000, "1 GB"), (2000, "2 GB")],
                             int(ayar.al("depolama_uyari_mb") or 500),
                             lambda d: ayar.yaz(depolama_uyari_mb=int(d)))

    def _gizlilik(self):
        self.icerik.add_widget(_Bolum("Gizlilik"))
        self._secenek_satiri("Uygulama kilidi",
                             [("kapali", "Kapalı"), ("pin", "PIN"), ("biyometri", "Parmak izi")],
                             ayar.al("kilit"), self._kilit_sec)
        self._satir("Son uygulamalar ekranında gizle",
                    "İçerik önizlemesi kapatılır",
                    Anahtar(ayar.al("gizle_son_uygulama"), self._gizle))

    def _kilit_sec(self, deger):
        if deger == "kapali":
            ayar.yaz(kilit="kapali")
            self.app.kilit_ayarla(None)
        else:
            self.app.pin_belirle(deger)

    def _gizle(self, deger):
        ayar.yaz(gizle_son_uygulama=deger)
        android.son_uygulama_gizle(deger)

    def _yedek(self):
        self.icerik.add_widget(_Bolum("Yedekleme ve eşitleme"))
        self._satir("Yedeği dışa aktar", "Kütüphane, geçmiş ve ayarlar (JSON)",
                    on_bas=self._yedek_al)
        self._satir("Yedekten geri yükle", "Dosya seçici açılır",
                    on_bas=self._yedek_yukle)
        self._satir("Cihazlar arası eşitleme (dosya ile)",
                    "Varsayılan kapalı; bulut sunucusu yok",
                    Anahtar(ayar.al("esitleme"),
                            lambda v: ayar.yaz(esitleme=v)))

    def _yedek_al(self):
        try:
            yol = yedek.disa_aktar()
        except OSError as e:
            self.app.bildir("Yedek yazılamadı", "hata")
            gunluk.uyari("yedek", e)
            return
        self.app.bildir("Yedek alındı", "ok")
        yedek.paylas(yol)

    def _yedek_yukle(self):
        android.secim_geri_cagrisi(self._yedek_secildi)
        if not android.dosya_sec(tipler=("application/json",)):
            self.app.bildir("Dosya seçici açılamadı", "hata")

    def _yedek_secildi(self, yollar):
        if not yollar:
            return
        yol = yollar[0] if isinstance(yollar, (list, tuple)) else yollar
        self.app.yedek_geri_yukle(yol)

    def _guncelleme(self):
        self.icerik.add_widget(_Bolum("Güncelleme"))
        self._satir("Güncellemeyi denetle", "GitHub Releases üzerinden",
                    on_bas=lambda: self.app.guncelleme_denetle(True))
        self._satir("Açılışta otomatik denetle", "",
                    Anahtar(ayar.al("guncelleme_kontrol"),
                            lambda v: ayar.yaz(guncelleme_kontrol=v)))

    def _tanilama(self):
        self.icerik.add_widget(_Bolum("Tanılama"))
        self._tanilama_lbl = Label(
            text=gunluk.metin(60), font_size=sp(10), color=T.soluk,
            halign="left", valign="top", size_hint_y=None, height=dp(220))
        self._tanilama_lbl.bind(
            width=lambda *_: setattr(self._tanilama_lbl, "text_size",
                                     (self._tanilama_lbl.width, None)))
        kutu = TemaWidget(size_hint_y=None, height=dp(232))
        kutu.add_widget(self._tanilama_lbl)
        self.icerik.add_widget(kutu)
        eylem = BoxLayout(size_hint_y=None, height=dp(48), spacing=BOSLUK["s"],
                          padding=[BOSLUK["l"], 0])
        d1 = Dugme("Kopyala", "cizgi", yukseklik=40)
        d1.bind(on_release=lambda *_: self._kopyala())
        d2 = Dugme("Paylaş", "cizgi", yukseklik=40)
        d2.bind(on_release=lambda *_: self._paylas())
        d3 = Dugme("Temizle", "sade", yukseklik=40)
        d3.bind(on_release=lambda *_: self._temizle())
        eylem.add_widget(d1)
        eylem.add_widget(d2)
        eylem.add_widget(d3)
        self.icerik.add_widget(eylem)

    def _tanilama_tazele(self):
        if getattr(self, "_tanilama_lbl", None):
            self._tanilama_lbl.text = gunluk.metin(60)

    def _kopyala(self):
        metin = gunluk.metin(200)
        try:
            from kivy.core.clipboard import Clipboard
            Clipboard.copy(metin)
            self.app.bildir("Günlük kopyalandı", "ok")
        except Exception:  # noqa: BLE001
            self.app.bildir("Kopyalanamadı", "hata")

    def _paylas(self):
        yol = os.path.join(depo.veri_dizin(), "tanilama.txt")
        depo.atomik_yaz(yol, gunluk.metin(400))
        android.paylas(yol, "text/plain")

    def _temizle(self):
        gunluk.temizle()
        self._tanilama_tazele()
        self.app.bildir("Günlük temizlendi")

    def _hakkinda(self):
        self.icerik.add_widget(_Bolum("Hakkında"))
        self._satir("Manga Arşiv 8.0", "Kivy + KivyMD · yalnızca cihazda çalışır")
        self._satir("Veri klasörü", depo.veri_dizin())

    def geri(self) -> bool:
        return False
