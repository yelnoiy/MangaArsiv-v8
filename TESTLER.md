# Manga Arşiv 8.0 — Test listesi

Her madde cihazda elle doğrulanır. `[x]` = masaüstünde otomatik testle
doğrulandı (`testler/`), `[ ]` = telefonda denenmeli.

Otomatik testler:

```bash
python testler/rapor.py    # derleme + içe aktarma
python testler/_dene.py    # canlı kaynak (ağ gerekir)
python testler/_dene2.py   # çekirdek: ayar/oturum/kütüphane/konum
python testler/_duman.py   # tüm ekranlar açılıyor mu
python testler/_zoom.py    # zoom düğmesi davranışı
python testler/_durum.py   # sekme değişiminde durum koruma
```

---

## 1. Okuyucu

### 1.1 Yakınlaştırma yalnızca düğmelerle
- [x] Çok parmaklı hareket kapalı (`Config input mouse = mouse,disable_multitouch`)
- [ ] Çift dokunma zoom YAPMIYOR (sayfaya iki kez hızlı dokun)
- [ ] İki parmakla sıkıştırma YOK (pinch)
- [ ] İki parmakla dokunma sayfa çevirmiyor

### 1.2 Zoom düğmeleri (±)
- [x] Tek basış = tam %1 (`%100 → %101`)
- [x] 10 basış = +%10
- [x] Üst sınır %300, alt sınır %50 (aşılamıyor)
- [x] Basılı tutma: ilk 400 ms bekler, sonra ~5 adım/sn
- [x] Tutmaya devam edince hızlanır (2.5 s'de ~20 adım/sn)
- [x] Bırakınca durur
- [x] Ekran dışına kaydırınca (dokunma iptali) durur
- [x] Geçerli değer alt çubukta görünür (`%150`)
- [ ] Seri başına hatırlanır (A serisinde %150 → B'ye geç → A'ya dön: %150)
- [ ] Zoom'da sayfa genişliği değişir, **odak noktası kaymaz** (ekran ortasındaki
      içerik aynı yerde kalır)
- [ ] %300'de webtoon'da hızlı kaydırma donmuyor

### 1.3 Modlar ve yön
- [ ] Dikey kaydırma (webtoon) modu
- [ ] Sayfa sayfa mod (yatay kaydırma)
- [ ] Sağdan sola (manga) yön: sayfa 1 sağda başlar
- [ ] Yatay ekran / tablet: çift sayfa modu
- [ ] Mod değişince konum korunur

### 1.4 Ekran ve görüntü
- [ ] Parlaklık: %100/%80/%60/%40 değişimi anında
- [ ] Sarı filtre katmanı açılıp kapanıyor
- [ ] Okurken ekran kararmıyor (10 dk bekle)
- [ ] Tam ekran (immersive): çubuklar gizlenir, kaydırma çubuğu çıkmıyor

### 1.5 Dokunma ve tuşlar
- [ ] Sol/orta/sağ bölge atamaları (Ayarlar → Okuyucu) çalışıyor
- [ ] Ses tuşları sayfa çeviriyor; webtoon'da kaydırıyor
- [ ] Orta bölge menüyü açıp kapatıyor

### 1.6 Bellek ve görseller
- [ ] Çok uzun webtoon bölümü (300+ sayfa) OOM çökmesi YAPMIYOR
- [ ] 4096 px'den uzun görsel döşemelere (tile) bölünüyor, eksik parça yok
- [ ] Sonraki 2–3 sayfa önceden yükleniyor (hızlı kaydırmada beyaz kutu yok)
- [ ] Ekran dışına çıkan dokular serbest bırakılıyor (Ayarlar → bellek tavanı 96 MB ile dene)

## 2. Navigasyon ve durum koruma (en kritik)

- [x] Arama yap → Kütüphane'ye geç → Keşfet'e dön: **sonuçlar duruyor**
- [x] Arama sorgusu ve kaydırma konumu korunuyor
- [x] Ekranlar yok edilmiyor (aynı nesne kimliği)
- [x] Sekme başına bağımsız yığın: Keşfet→Seri aç, Kütüphane→Ayarlar, geri dönünce
      her sekme kendi yerinde
- [x] Geri tuşu sırası: açık menü → sekme yığını → ilk sekme → "çıkmak için tekrar bas"
- [x] Oturumda aktif sekme + yığınlar saklanıyor
- [ ] Uygulamayı kapat → aç: son sekme, son ekran, arama sonuçları geri geliyor
- [ ] **Ekran döndürme**: içerik yeniden yüklenmiyor, kaydırma konumu korunuyor
- [ ] **Arka plana at → geri gel**: okuyucu aynı sayfada, arama aynı sonuçlarla
- [ ] **Sistem uygulamayı öldürsün** (Geliştirici seçenekleri → "Etkinlikleri tutma"
      kapalı, ya da `adb shell am kill`): açılışta kaldığın yerden devam
- [ ] Tema değiştir (Ayarlar → Görünüm): arayüz **anında** değişir, gezinme yığını
      ve arama sonuçları kaybolmaz
- [ ] Uygulama kilidi açıkken arka plandan dönüşte PIN istenir

## 3. Kütüphane / indirme / çevrimdışı

- [ ] Kütüphaneye ekle → rozet, okunmamış sayısı
- [ ] Yeni bölüm kontrolü: bildirim geliyor, rozet çıkıyor
- [ ] Favori / kategori / sıralama çalışıyor
- [ ] Bölüm aralığı indirme ("1-20, 25, 30-35")
- [ ] İndirme sırasında uygulamadan çık → bildirimde ilerleme görünüyor
- [ ] İndirmeyi duraklat / devam / iptal
- [ ] **Çevrimdışı mod** (uçak modu): indirilen bölümler açılıyor, diğer ekranlar
      "Bağlantı sorunu" hatası veriyor, çökme yok
- [ ] CBZ dışa aktarma → paylaş menüsüyle telefona kopyalanıyor
- [ ] Yerel CBZ/ZIP/klasör açma (SAF) → sayfalar doğal sırada (1,2,…,10)
- [ ] Bozuk/şifreli ZIP: çökme yok, anlaşılır hata

## 4. Düşük RAM / zayıf cihaz

- [ ] 2 GB RAM'li cihazda 300 sayfalık bölüm açılıyor
- [ ] Uygulama 200 MB altında kalıyor (Ayarlar → bellek tavanı 96 MB ile)
- [ ] Arka planda müzik çalarken indirme + okuma birlikte çalışıyor
- [ ] Pil %15'te çökme yok

## 5. Genel

- [ ] Soğuk açılış < 3 sn (ilk kurulum sonrası)
- [ ] Kaydırma 60 fps (geliştirici seçenekleri → profil GPU oluşturma)
- [ ] Tüm dokunma alanları ≥ 48 dp
- [ ] Yazı tipi ölçeği büyütüldüğünde metin taşmıyor
- [ ] "Animasyonları azalt" açıkken animasyon yok
- [ ] Ayarlar → Tanılama: günlük görünüyor, Kopyala/Paylaş çalışıyor
- [ ] Yedek al → uygulamayı sil → kur → yedekten geri yükle: kütüphane ve geçmiş döndü
- [ ] Güncelleme denetimi: GitHub'da sürüm yoksa "güncel" diyor
- [ ] Uçak modunda açılış: çökme yok, önbellekteki içerik görünüyor

## 6. APK

- [ ] `buildozer android debug` hatasız tamamlanıyor
- [ ] `adb install -r` ile kuruluyor (Android 8 ve Android 14)
- [ ] İmzalı release APK kuruluyor (`apksigner verify --print-certs`)
- [ ] arm64-v8a ve armeabi-v7a ikisi de çalışıyor
