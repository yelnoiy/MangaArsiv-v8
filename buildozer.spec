[app]

# ---------------------------------------------------------------- kimlik
title = Manga Arşiv
package.name = mangaarsiv
package.domain = com.mangaarsiv

source.dir = .
source.include_exts = py,png,jpg,jpeg,webp,json,ttf,otf,atlas,kv
source.exclude_dirs = testler,_src,.git,.github,__pycache__,bin,dist,build
source.exclude_patterns = *.pyc,*.apk,*.aab,*.zip,README*.md,DURUM.md

# ---------------------------------------------------------------- sürüm
version = 8.0.0

# ---------------------------------------------------------------- python
requirements = python3,kivy==2.3.1,pillow,requests,urllib3,certifi,chardet,idna,pyjnius,plyer,android,pygments,docutils

# Gereksinimler:
#   kivy 2.3.1     — Buildozer/NDK ile en uyumlu sürüm
#   kivymd YOK    — Android'de kurulmaz: kivymd 1.2.0 Python 3.14 için
#                   wheel yayınlamıyor, p4a'nın pip --dry-run adımı patlıyor.
#                   bilesenler/taban.py KivyMD yoksa saf Kivy'ye düşer.
#   pillow         — WebP/JPEG kod çözme, döşeme (tile) bölme
#   requests       — HTTP (urllib3 ile); cihaz içi bağlantı havuzu
#   pyjnius        — Android API'leri (ekran açık tutma, parlaklık, bildirim, SAF)
#   plyer          — pil/depolama bilgisi gibi yardımcılar
#   android        — app_storage_path()
#   pygments/docutils — KivyMD'nin istediği bağımlılıklar

# ---------------------------------------------------------------- android
android.api = 34
android.minapi = 26
android.ndk = 25b
android.ndk_api = 26
android.archs = arm64-v8a, armeabi-v7a
android.allow_backup = False
android.accept_sdk_license = True
android.wakelock = True
android.presplash_color = #0F1115
android.icon.filename = ikon.png
android.icon.filename_svg = ikon.png

# İzinler — en az ayrıcalık:
#   INTERNET            → içerik çekme
#   ACCESS_NETWORK_STATE→ çevrimdışı algılama
#   WAKE_LOCK           → indirme sırasında uyanık kalma
#   FOREGROUND_SERVICE  → indirme servisi
#   FOREGROUND_SERVICE_DATA_SYNC → Android 14 zorunlu
#   POST_NOTIFICATIONS  → Android 13+ bildirim izni (çalışma anında istenir)
android.permissions = INTERNET,ACCESS_NETWORK_STATE,WAKE_LOCK,FOREGROUND_SERVICE,FOREGROUND_SERVICE_DATA_SYNC,POST_NOTIFICATIONS

# Android 13+ bildirim izni çalışma anında istenir (servisler/bildirim.py)
android.enable_androidx = True

# ---------------------------------------------------------------- kaynaklar
# Uygulama yalnızca şu alan adlarına bağlanır (cekirdek/ag.py):
#   mangtto.com, cdn.zukrein.com, zukrein.com, anilist.co,
#   api.github.com, github.com, objects.githubusercontent.com
android.add_queries = android.intent.action.VIEW,android.intent.action.SEND

# Oryantasyon: manga okuyucu dikey VE yatay kullanılır (çift sayfa modu).
# Boş bırakılırsa Buildozer varsayılanı "landscape" uygular ve uygulama
# dikey tutulamaz.
android.orientation = portrait,landscape

# Tam ekran (immersive) main.py -> cekirdek/android.py tarafından yönetilir
android.fullscreen = 1

# Release çıktısı: APK (yükleme için) + AAB (Play Store için)
android.release_artifact = apk
android.debug_artifact = apk

# ---------------------------------------------------------------- p4a
# p4a sürümü SABİT: geliştirme dalı (master) Python 3.14 hedefliyor ve
# venv'i bozuk kuruyor (pip "capture_logging" ImportError). v2024.01.21
# etiketi Python 3.11.5 kullanır, NDK 25b ister — kivy 2.3.1 ile uyumlu.
p4a.branch = v2024.01.21

# ---------------------------------------------------------------- buildozer
[buildozer]
log_level = 2
warn_on_root = 1
