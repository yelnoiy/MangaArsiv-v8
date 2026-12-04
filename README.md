# Manga Arşiv 8.0

Kivy + KivyMD ile yazılmış, **tamamen cihazda çalışan** Android manga okuyucu.
Kaynak: `mangtto.com` (görseller `cdn.zukrein.com`). Sunucu yok, hesap yok.

> Sürüm 8.0, 7.8.1'in üzerine sıfırdan yazılmış yeni arayüzdür. Eski
> `motor.py`'nin çekme/ayrıştırma mantığı **değiştirilmeden** kullanılır
> (`kaynaklar/_mangtto_motor.py`), üzerine kaynak soyutlama katmanı eklenmiştir.

---

## Ne var?

| Alan | İçerik |
|---|---|
| Keşfet | Devam et kartı, öne çıkanlar, tür rafları, küratör listeleri |
| Arama | 450 ms gecikmeli canlı arama, geçmiş/öneriler, ızgara↔liste |
| Seri | Kapak, özet (aç/kapat), türler, bölüm listesi (okundu/indirildi), devam et |
| Kütüphane | Takip, favori, kategori, sıralama, yeni bölüm rozeti |
| İndirilenler | Kuyruk, duraklat/devam/iptal, ilerleme, depolama, CBZ dışa aktarma |
| Geçmiş | Son okunanlar, kaldığın yerden devam |
| Listeler | Sitenin küratör listeleri |
| Okuyucu | Webtoon / sayfa / çift sayfa, ± zoom tuşları, parlaklık, sarı filtre, dokunma bölgeleri, ses tuşları |
| Ayarlar | Tema/vurgu (anında), okuyucu, kaynak, indirme, gizlilik (PIN/parmak izi), yedek, güncelleme, tanılama |

## Mimari

```
manga-arsiv/
├── main.py               uygulama kabuğu: sekmeler, geri tuşu, oturum, kilit
├── kaynaklar/            her kaynak TEK dosya
│   ├── taban.py          Seri, Bolum, KaynakHatasi, Kaynak arayüzü
│   ├── mangtto.py        site API'si + motor.py yedeği
│   ├── _mangtto_motor.py eski motor.py (DEĞİŞTİRİLMEDİ)
│   └── kayit.py          kaynak kaydı (yeni kaynak = bir satır)
├── cekirdek/
│   ├── ag.py             HTTPS, alan adı beyaz listesi, yeniden deneme, önbellek
│   ├── depo.py           user_data_dir, atomik yazma, güvenli ad, boyut
│   ├── veritabani.py     SQLite (kütüphane, bölüm, konum, geçmiş, indirme)
│   ├── ayar.py           doğrulanmış ayarlar (JSON, atomik)
│   ├── oturum.py         ekran durumları, filtreler, gezinme (JSON)
│   ├── gezinme.py        sekme başına yığın + geri tuşu sırası
│   ├── veri.py           kaynak önbelleği + kütüphane/geçmiş işlemleri
│   ├── arka.py           arka plan iş parçacıkları
│   ├── android.py        pyjnius: ekran, parlaklık, tam ekran, SAF, paylaş
│   ├── gunluk.py         döner hata günlüğü (tanılama)
│   └── surum.py          sürüm bilgisi
├── tema/palet.py         renk, tipografi, boşluk, yarıçap, hareket
├── bilesenler/           kapak, seri kartı, ızgara, durumlar, denetimler,
│                         zoom düğmesi, sayfa görseli (tile), kilit ekranı
├── ekranlar/             kesfet, arama, seri, kutuphane, indirilenler,
│                         gecmis, listeler, ayarlar, okuyucu, taban
├── servisler/            indirme, okuma_kaynagi, yedek, bildirim,
│                         guncelleme, kilit
├── testler/              rapor.py, _dene.py, _dene2.py, _duman.py
├── buildozer.spec
├── requirements.txt
└── .github/workflows/apk.yml
```

### Neden hızlı?

Eski `motor.bolumler()` bölümleri HTML kazıyarak **sayfa sayfa** çekiyordu:
`one-punch-man` için **42 saniye**, üstelik 382 bölümden yalnızca **244**'ü.
`kaynaklar/mangtto.py` önce sitenin JSON API'sini (`/api/manga/<slug>/chapters`)
kullanıyor: **3.6 saniye, 382 bölüm**. API çökerse eski motora düşer.

## Kurulum (masaüstü)

```bash
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Doğrulama:

```bash
python testler/rapor.py       # derleme + içe aktarma
python testler/_dene.py       # canlı kaynak (ağ gerekir)
python testler/_dene2.py      # çekirdek: ayar/oturum/kütüphane
python testler/_duman.py      # arayüz duman testi
```

## APK derleme

### Yerel (Linux / WSL2)

```bash
sudo apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf \
  libtool pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 \
  cmake libffi-dev libssl-dev libltdl-dev ccache build-essential
pip install buildozer cython==0.29.36
buildozer -v android debug            # bin/mangaarsiv-8.0.0-arm64-v8a-debug.apk
```

Windows'ta doğrudan derleme desteklenmez; **WSL2** kullanın.

### Google Colab (en kolay)

```python
!apt install -y git zip unzip openjdk-17-jdk python3-pip autoconf libtool \
  pkg-config zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake \
  libffi-dev libssl-dev libltdl-dev
!pip install buildozer cython==0.29.36
!git clone <depo-url> manga-arsiv && cd manga-arsiv && yes | buildozer android debug
from google.colab import files
files.download("manga-arsiv/bin/mangaarsiv-8.0.0-arm64-v8a-debug.apk")
```

### GitHub Actions (otomatik)

`.github/workflows/apk.yml` her `push` ve `pull_request` için debug APK üretir.
`v*` etiketi atıldığında imzalı release APK/AAB oluşturur ve Release'e ekler.

Gerekli sırlar (Settings → Secrets and variables → Actions):

| Sır | Açıklama |
|---|---|
| `KEYSTORE_B64` | `base64 -w0 release.keystore` çıktısı |
| `KEYSTORE_ALIAS` | anahtar takma adı |
| `KEYSTORE_STORE_PASS` | keystore parolası |
| `KEYSTORE_KEY_PASS` | anahtar parolası |

Keystore üretimi:

```bash
keytool -genkey -v -keystore release.keystore -alias mangaarsiv \
  -keyalg RSA -keysize 2048 -validity 10000
base64 -w0 release.keystore
```

> Keystore'u kaybederseniz Play Store'a güncelleme yükleyemezsiniz; yedeğini saklayın.

### Telefona kurma

```bash
adb install -r bin/mangaarsiv-8.0.0-arm64-v8a-debug.apk
```

Ya da APK'yı telefona kopyalayıp dosya yöneticisinden açın; "bilinmeyen
kaynaklara izin ver" isteğini onaylayın. İlk açılışta bildirim izni istenir.

## Gizlilik ve güvenlik

* Yalnızca HTTPS ve beyaz listedeki alan adları (`cekirdek/ag.py`).
* İzinler en az ayrıcalık: INTERNET, ACCESS_NETWORK_STATE, WAKE_LOCK,
  FOREGROUND_SERVICE(+DATA_SYNC), POST_NOTIFICATIONS. Depolama izni istenmez
  (SAF kullanılır).
* Tüm veri `user_data_dir` içinde; uygulama kaldırılınca silinir.
* PIN, PBKDF2-SHA256 (120 000 tur, rastgele tuz) ile saklanır; düz metin yok.
* Hata mesajları iç ayrıntı (dosya yolu, yığın izi) göstermez; ayrıntı
  Ayarlar → Tanılama günlüğünde.

## Bilinen sorunlar

1. **Kaynak siteye bağımlılık.** Site HTML/API değiştirirse arama veya bölüm
   listesi bozulabilir; `kaynaklar/mangtto.py` içindeki seçiciler güncellenmeli.
2. **İlk APK derlemesi uzun.** Buildozer SDK/NDK indirdiği için ilk derleme
   30–60 dakika; sonrakiler önbellekle 5–10 dakika.
3. **Biyometri.** `BiometricPrompt` çağrısı yalnızca Android 9+ ve donanımı olan
   cihazlarda çalışır; aksi hâlde PIN'e düşer.
4. **Çift sayfa modu** yalnızca yatay/geniş ekranda ve sayfa modunda etkin.
5. **CBZ dışa aktarma** `user_data_dir` içine yazar; telefona kopyalamak için
   paylaş menüsü kullanılır (Android 11+ scoped storage).
6. **KivyMD yoksa** arayüz saf Kivy karşılıklarıyla çalışır (geliştirme kolaylığı).

## Lisans

Kişisel kullanım. İçerik hakları ilgili yayıncılara aittir; uygulama yalnızca
herkese açık sayfaları okur.
