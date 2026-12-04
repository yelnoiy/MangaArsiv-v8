"""Manga Arşiv 8.0 — çalışma durumu

Bu dosya `python testler/rapor.py` ile yeniden üretilir.

## Nerede ne var

```
manga-arsiv/
├── kaynaklar/        her kaynak tek dosya (taban.py + mangtto.py + kayit.py)
│   └── _mangtto_motor.py   eski motor.py, DEĞİŞTİRİLMEDEN taşındı
├── cekirdek/         ag, depo, veritabani, ayar, oturum, gezinme, gunluk, arka, veri
├── tema/             palet.py — renk/tipografi/boşluk/yarıçap/hareket belirteçleri
├── bilesenler/       kapak, seri_karti, izgara, durumlar, denetimler,
│                     zoom_dugmesi, sayfa_gorseli
├── ekranlar/         kesfet, arama, seri, kutuphane, indirilenler, gecmis,
│                     listeler, okuyucu, taban
├── servisler/        indirme, okuma_kaynagi, yedek
└── testler/          rapor.py, _dene.py (canlı kaynak), _dene2.py (çekirdek)
```

## Doğrulama sonuçları (masaüstü, canlı ağ)

| Çağrı | Sonuç |
|---|---|
| `ara("one punch")` | 42 sonuç, 0.5 s |
| `seri("one-punch-man")` | ad + kapak (anilist CDN), 0.7 s |
| `bolumler("one-punch-man")` | **382 bölüm, 3.6 s** (eski motor: 244 bölüm, 42 s) |
| `sayfalar(...,244)` | 18 sayfa, cdn.zukrein.com |
| `gorsel_getir(sayfa)` | WebP indi (Referer başlığı ile) |
| `ana_sayfa()` | 5 raf + 6 öne çıkan |
| `listeler()` | 5 küratör listesi |

**Bulunan hata (düzeltildi):** eski `motor.bolumler()` bölüm listesini HTML
kazıyarak ve sayfa sayfa çekiyordu: 42 saniye sürüyor, üstelik 382 bölümden
yalnızca 244'ünü buluyordu. Yeni `kaynaklar/mangtto.py` önce sitenin JSON
API'sini (`/api/manga/<slug>/chapters?skip=`) kullanıyor; başarısız olursa
eski motora düşüyor (davranış birebir korunuyor).

## Modül durumu

- Derleme: ✅ tüm `.py` dosyaları derleniyor
- İçe aktarma: ✅ tüm modüller yükleniyor (Kivy 2.3.2, Windows)
- KivyMD: opsiyonel — kurulu değilse saf Kivy karşılıkları devreye girer

## Otomatik testler (masaüstü)

| Test | Sonuç |
|---|---|
| `testler/rapor.py` — derleme + içe aktarma | ✅ 36 modül |
| `testler/_dene.py` — canlı kaynak | ✅ |
| `testler/_dene2.py` — çekirdek | ✅ |
| `testler/_duman.py` — 15 arayüz adımı | ✅ DUMAN OK |
| `testler/_zoom.py` — zoom düğmesi (10 kontrol) | ✅ ZOOM OK |
| `testler/_durum.py` — durum koruma (13 kontrol) | ✅ DURUM OK |

## Bu turda bulunan ve düzeltilen hatalar

1. **Bölüm listesi**: eski motor 42 s / 244 bölüm → API ile 3.6 s / 382 bölüm.
2. **`ayar.ilk_kurulum`** diskten okunmuyordu (her açılışta `True` dönüyordu) →
   `oku()` artık bu anahtarı ham dosyadan koruyor.
3. **`oturum.VARSAYILAN`** içinde `aktif_sekme` / `yiginlar` yoktu → gezinme
   durumu sessizce atılıyordu (uygulama öldürülünce sekme kaybolurdu). Eklendi,
   `_durum.py` testi artık geçiyor.
4. **Zoom düğmesi** sınır uygulamıyordu ve basılı tutma hızlanmıyordu (gecikme
   eğriye yanlış yansıyordu) → `_bas/_birak/deger` API'si, sınır düğme içinde,
   eğri 400 ms sonrasından sayılıyor.
5. **Okuyucu zoom düğmesi** hedefe delta ekliyordu (hızlı basışta sıçrama) →
   düğme değeri doğrudan hedef olarak veriliyor.
6. **`servisler/guncelleme.py`** var olmayan `ag.getir` çağırıyordu → `ag.istek`.
7. **`main.py`** `self.katman` çift eklenti, tanımsız `_diyalog` ve `_tembel`
   gölgelemesi düzeltildi.

## Henüz yapılmayanlar

- Cihazda doğrulama: `TESTLER.md` içindeki `[ ]` maddeleri (telefon gerekir).
- APK derlemesi: bu makinede Buildozer/NDK yok; GitHub Actions iş akışı hazır,
  depoya ilk push'ta çalışacak.
- Yeni GitHub deposu: token'da `delete_repo` yetkisi olmadığı için eski depo
  silinemedi; yeni depo açma adımı bekliyor.
