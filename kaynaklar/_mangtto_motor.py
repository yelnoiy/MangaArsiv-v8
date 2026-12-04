#!/usr/bin/env python3
"""Manga Arşiv — çekirdek motor (Android / Kivy sürümü).

Bilgisayardaki motor.py ile aynı mantık; Android'e uyarlanmış yollar, mobil kimlik,
güncelleme denetimi ve genişletilmiş yer imi kaydı eklendi. Sadece standart kütüphane
(PDF yazmak için Pillow varsa kullanılır; PDF okumak telefonda desteklenmez).

Yaptıkları
  • mangtto.com üzerinden arama (JSON API + HTML yedeği)
  • seri bilgisi, bölüm listesi (sayfalanmış, tekrar yok)
  • sayfa adresleri (HTML'den), paralel indirme, duraklat/devam/iptal
  • arşiv yazımı: klasör · CBZ · PDF
  • kütüphane tarama, sayfa servisi, kapak üretimi
  • okuma konumu, yer imi, geçmiş, ayarlar (JSON dosyası)
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import tarfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

# ---------------------------------------------------------------- sabitler
SURUM = "7.8.1"
APP_ADI = "Manga Arşiv"
BASE = "https://mangtto.com"
CDN = "https://cdn.zukrein.com"
UA = ("Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36")
GORSEL_UZANTI = (".webp", ".jpg", ".jpeg", ".png", ".gif", ".avif")
ARSIV_UZANTI = (".cbz", ".zip", ".pdf")

RE_IMG = re.compile(r'https://cdn\.zukrein\.com/[^\s"\'\\<>]+\.(?:webp|jpg|jpeg|png|avif)')
RE_IMG2 = re.compile(r'https?://[^\s"\'\\<>]+/(?:manga|uploads)/[^\s"\'\\<>]+\.(?:webp|jpg|jpeg|png)')
RE_KART = re.compile(r'<a[^>]+href="/manga/([^/"]+)/(\d+)"[^>]*>(.*?)</a>', re.S)
RE_ROW = re.compile(r'chapter-row', re.S)
# 7.5: bolum satiri. Site sinif adlarini degistirdigi icin "chapter-row"a bagli
# kalmiyoruz: /manga/<slug>/<no> baglantisi olan her <a> satir sayilir.
# 7.5: 1-4 hane sınırı — eski kalıp yıl/tarih gibi uzun sayıları da bölüm
# sanıyordu (ör. "…/2024" → bölüm 2024). Satır çözümlemesi sınıf adına bağlı
# değil, bu yüzden site tasarımı değişince bölümler kaybolmuyor.
RE_BOLUM = re.compile(r'<a[^>]+href="/manga/([^/"]+)/(\d{1,4})"[^>]*>(.*?)</a>', re.S)
RE_SAYFA_NO = re.compile(r"/(\d+)[-_][^/]*$")

VARSAYILAN_AYAR = {
    "hedef": "",
    "ek_kokler": [],
    "ek_alt_klasor": True,
    "ek_derinlik": 3,
    "paralel": 8,
    "bicim": "klasor",
    "adlandirma": "ikisi",
    "pdf_kalite": 84,
    "tema": "gece",
    "vurgu": "indigo",
    "okuma_modu": "duz",
    "okuma_genislik": 100,
    "otomatik_sonraki": True,
    "kapak_cek": True,
    "github": {"owner": "yelnoiy", "repo": "manga-arsiv"},
}


# ---------------------------------------------------------------- yardımcı
def android_mi() -> bool:
    return "ANDROID_ARGUMENT" in os.environ or "ANDROID_PRIVATE" in os.environ \
        or os.path.exists("/storage/emulated/0")


def kok_dizin() -> str:
    return os.path.dirname(os.path.abspath(__file__))


def veri_dizini() -> str:
    """Ayar / okuma kaydı / kapak önbelleği: uygulamaya ait özel klasör."""
    ozel = os.environ.get("ANDROID_PRIVATE") or os.environ.get("ANDROID_ARGUMENT")
    taban = ozel or os.path.expanduser("~")
    try:
        os.makedirs(taban, exist_ok=True)
    except (OSError, ValueError):
        taban = kok_dizin()
    return taban


def _yazilabilir(klasor: str) -> bool:
    """Klasör oluşturulabiliyor ve içine dosya yazılabiliyor mu? (Android kapsamlı depolama)"""
    try:
        os.makedirs(klasor, exist_ok=True)
        # Gerçek akışı taklit et: .part dosyası yaz, .cbz'ye yeniden adlandır, sil.
        # Android 11+ paylaşımlı klasörlerde resim dışı dosyaları (.cbz/.part) reddedebilir.
        deneme = os.path.join(klasor, ".yaz_dene.cbz")
        with open(deneme + ".part", "wb") as f:
            f.write(b"PK")
        os.replace(deneme + ".part", deneme)
        os.remove(deneme)
        return True
    except (OSError, ValueError):
        return False


PAKET = "org.mangaarsiv.mangaarsiv"   # buildozer.spec: package.domain + package.name

# --- 7.6 güncelleyici sabitleri
# Sabit indirme adresi: GitHub API kotası yok, kimlik doğrulaması gerekmiyor.
GUNCELLEME_ADRESI = ("https://github.com/yelnoiy/manga-arsiv/releases/latest/"
                     "download/MangaArsiv.apk")
GUNCELLEME_SURUM_ADRESI = ("https://github.com/yelnoiy/manga-arsiv/releases/latest/"
                           "download/surum.json")
INDIRILENLER = "/storage/emulated/0/Download"


def hedef_adaylari() -> list:
    """Android'de sırayla denenecek (izin gerektirmeyen) indirme klasörleri."""
    ad = "Manga Arsiv"
    if android_mi():
        # İndirilenler / SD kart kökü gibi paylaşımlı yerler "Tüm dosyalara erişim"
        # izni ister; onlar kullanıcı Ayarlar'dan seçince denenir (depolama_secenekleri).
        return [f"/storage/emulated/0/Android/data/{PAKET}/files/{ad}",
                os.path.join(veri_dizini(), ad)]
    return []


# ---------------------------------------------------------------- depolama / izin
def sdk_surumu() -> int:
    """Android API düzeyi (11 = 30). Android dışında 0."""
    if not android_mi():
        return 0
    try:
        from jnius import autoclass
        return int(autoclass("android.os.Build$VERSION").SDK_INT)
    except Exception:  # noqa: BLE001
        return 0


def tum_dosya_izni_var() -> bool:
    """Android 11+: "Tüm dosyalara erişim" (MANAGE_EXTERNAL_STORAGE) verilmiş mi?
    Android 10 ve altında depolama yazma izni sorulur."""
    if not android_mi():
        return True
    try:
        if sdk_surumu() >= 30:
            from jnius import autoclass
            return bool(autoclass("android.os.Environment").isExternalStorageManager())
        from android.permissions import check_permission
        return bool(check_permission("android.permission.WRITE_EXTERNAL_STORAGE"))
    except Exception:  # noqa: BLE001
        return os.access("/storage/emulated/0/Download", os.W_OK)


def tum_dosya_izni_iste() -> dict:
    """"Tüm dosyalara erişim" ayar sayfasını açar (Android 11+). Bu izin normal
    izin penceresiyle verilemez; kullanıcı sistem ayarında anahtarı açmalıdır.
    Eski Android'de olağan depolama izin penceresi gösterilir."""
    if not android_mi():
        return {"hata": "Bu izin yalnızca telefonda istenir."}
    try:
        if sdk_surumu() >= 30:
            from jnius import autoclass
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            Settings = autoclass("android.provider.Settings")
            etkinlik = autoclass("org.kivy.android.PythonActivity").mActivity
            try:
                # doğrudan bu uygulamanın sayfası
                niyet = Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                               Uri.parse("package:" + str(etkinlik.getPackageName())))
                etkinlik.startActivity(niyet)
            except Exception:  # noqa: BLE001
                # bazı üreticilerde yok: tüm uygulamaların listesi
                etkinlik.startActivity(Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION))
            return {"ok": True}
        from android.permissions import request_permissions
        request_permissions(["android.permission.READ_EXTERNAL_STORAGE",
                             "android.permission.WRITE_EXTERNAL_STORAGE"])
        return {"ok": True, "pencere": True}
    except Exception as e:  # noqa: BLE001
        return {"hata": f"Ayar sayfası açılamadı: {e}"}


def sd_kartlar() -> list:
    """Takılı çıkarılabilir depolamalar: [(kök, uygulamanın kendi klasörü), ...].
    Uygulamanın kendi klasörüne SD kartta da izinsiz yazılabilir."""
    out = []
    if not android_mi():
        return out
    try:
        from jnius import autoclass
        etkinlik = autoclass("org.kivy.android.PythonActivity").mActivity
        for d in list(etkinlik.getExternalFilesDirs(None) or [])[1:]:   # 0 = dahili
            if d is None:
                continue
            yol = str(d.getAbsolutePath())
            out.append((yol.split("/Android/")[0], yol))
    except Exception:  # noqa: BLE001
        pass
    if not out:
        try:
            for ad in sorted(os.listdir("/storage")):
                kok = "/storage/" + ad
                if ad not in ("emulated", "self") and os.path.isdir(kok):
                    out.append((kok, f"{kok}/Android/data/{PAKET}/files"))
        except OSError:
            pass
    return out


def depolama_secenekleri() -> list:
    """Ayarlar'da gösterilecek indirme konumları: [(etiket, yol, izin_gerekir)].
    İzin gerekenler "Tüm dosyalara erişim" verilmeden yazılamaz."""
    if not android_mi():
        return []
    ad = ad_klasoru()
    dahili = "/storage/emulated/0"
    sec = [("İndirilenler", f"{dahili}/Download/{ad}", True),
           ("Dahili depolama", f"{dahili}/{ad}", True)]
    kartlar = sd_kartlar()
    for k, (kok, uyg) in enumerate(kartlar):
        et = "SD kart" if len(kartlar) == 1 else f"SD kart {k + 1}"
        sec.append((et, f"{kok}/{ad}", True))
        sec.append((et + " · uygulama klasörü", f"{uyg}/{ad}", False))
    sec.append(("Uygulama klasörü (dahili)", f"{dahili}/Android/data/{PAKET}/files/{ad}", False))
    return sec


def varsayilan_hedef() -> str:
    """Android: İndirilenler/Manga Arsiv; yazılamazsa uygulamanın harici klasörü, sonra özel klasör."""
    if os.environ.get("MANGA_KOK"):
        return os.environ["MANGA_KOK"]
    ad = "Manga Arsiv"
    if android_mi():
        for aday in hedef_adaylari():
            if _yazilabilir(aday):
                return aday
        return os.path.join(veri_dizini(), ad)
    for d in ("Desktop", "Masaüstü", "OneDrive/Desktop", "OneDrive/Masaüstü"):
        yol = os.path.join(os.path.expanduser("~"), *d.split("/"))
        if os.path.isdir(yol):
            return os.path.join(yol, ad)
    return os.path.join(os.path.expanduser("~"), ad)


def kapak_dizini() -> str:
    return os.path.join(veri_dizini(), ".manga_arsiv_gorsel")


def pdf_destegi() -> bool:
    """PDF yazmak için Pillow gerekir. Android'de kapalı: Pillow'un WebP desteği yok,
    sayfalar WebP olduğu için "cannot identify image file" hatası veriyor."""
    if android_mi():
        return False
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


AYAR_DOSYA = os.path.join(veri_dizini(), ".manga_arsiv_v3.json")
AYAR_KILIT = threading.RLock()   # log() da kilit alır: dış çağrılar kilitliyken log yazabilmeli


def ayar_oku() -> dict:
    with AYAR_KILIT:
        try:
            with open(AYAR_DOSYA, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
    ayar = {**VARSAYILAN_AYAR, **d}
    if ayar.get("bicim") == "pdf" and not pdf_destegi():
        ayar["bicim"] = "klasor"         # PDF bu cihazda yok: klasör (fotoğraflar) kullan
    return ayar


def ayar_yaz(d: dict) -> dict:
    yeni = {**ayar_oku(), **d}
    with AYAR_KILIT:
        try:
            with open(AYAR_DOSYA, "w", encoding="utf-8") as f:
                json.dump(yeni, f, ensure_ascii=False, indent=1)
        except OSError:
            pass
    return yeni


def ad_klasoru() -> str:
    return "Manga Arsiv"


def hedef_dizin() -> str:
    """Kayıtlı hedef yazılabiliyorsa o; değilse (izin yok / klasör gitti) yeniden seç.

    Android'de "İndirilenler" klasörü izinsiz açılamaz; eskiden seçilmiş bir yol
    artık yazılamıyorsa indirme sessizce düşmesin diye burada tazelenir.
    """
    secili = ayar_oku().get("hedef")
    if secili and _yazilabilir(secili):
        return secili
    if android_mi():
        for aday in hedef_adaylari():
            if _yazilabilir(aday):
                return aday
        return os.path.join(veri_dizini(), ad_klasoru())
    return varsayilan_hedef()


def guvenli_ad(ad: str, bosluk: bool = True) -> str:
    ad = str(ad or "").replace("\u2019", "'").replace("\u2018", "'")
    ad = ad.replace("\u201c", '"').replace("\u201d", '"')
    ad = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", ad).strip().strip(".")
    ad = re.sub(r"\s+", " " if bosluk else "_", ad)
    return ad[:110] or "isimsiz"


def boyut_metni(n: int) -> str:
    n = float(n or 0)
    for birim in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or birim == "TB":
            return f"{n:.0f} {birim}" if birim == "B" else f"{n:.1f} {birim}"
        n /= 1024
    return f"{n:.1f} TB"


def sayfa_sirasi(ad: str):
    """0001.webp / 12-x.webp / kapak.jpg -> doğal sıralama anahtarı."""
    taban = os.path.basename(ad)
    m = re.match(r"(\d+)", taban)
    if m:
        return (0, int(m.group(1)), taban.lower())
    return (1, 10 ** 9, taban.lower())


# ---------------------------------------------------------------- ağ
def _ssl_baglam():
    """Android'de sistem sertifika yolu yoktur: certifi paketindeki CA dosyasını kullan."""
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        try:
            return ssl.create_default_context()
        except Exception:
            return None


_SSL = _ssl_baglam()
_OPENER = urllib.request.build_opener(
    *([urllib.request.HTTPSHandler(context=_SSL)] if _SSL else []))
SON_HATA = {"mesaj": ""}   # arayüz "0 sonuç" yerine gerçek nedeni gösterebilsin


def http(url: str, *, ikili: bool = False, deneme: int = 3, timeout: int = 30,
         ek_baslik: dict | None = None):
    """GET; hata olursa artan beklemeyle tekrar dener. Başarısızsa None."""
    basliklar = {
        "User-Agent": UA,
        "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
        "Referer": BASE + "/",
        "Accept": "*/*",
    }
    if ek_baslik:
        basliklar.update(ek_baslik)
    son_hata = None
    for i in range(max(1, deneme)):
        try:
            req = urllib.request.Request(url, headers=basliklar)
            with _OPENER.open(req, timeout=timeout) as r:
                ham = r.read()
                if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                    try:
                        ham = gzip.decompress(ham)
                    except OSError:
                        pass
            return ham if ikili else ham.decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            son_hata = e
            SON_HATA["mesaj"] = f"HTTP {e.code} · {url[:80]}"
            if e.code in (403, 404, 410):
                return None
            time.sleep(0.8 * (i + 1))
        except Exception as e:  # ağ hatası, zaman aşımı, sertifika
            son_hata = e
            SON_HATA["mesaj"] = f"{type(e).__name__}: {str(e)[:120]}"
            time.sleep(0.8 * (i + 1))
    return None


def json_al(url: str):
    ham = http(url)
    if not ham:
        return None
    try:
        return json.loads(ham)
    except ValueError:
        return None


# ---------------------------------------------------------------- katalog
def _doc_to_seri(doc: dict) -> dict:
    return {
        "slug": doc.get("slug") or "",
        "ad": doc.get("title") or doc.get("slug") or "",
        "ing": doc.get("english") or "",
        "japonca": doc.get("native") or "",
        "kapak": doc.get("coverImage") or "",
        "banner": doc.get("bannerImage") or "",
        "ozet": _temiz_metin(doc.get("description") or ""),
        "turler": [t if isinstance(t, str) else (t or {}).get("name", "")
                   for t in (doc.get("genres") or []) if t],
        "puan": doc.get("averageScore") or 0,
        "populerlik": doc.get("popularity") or 0,
        "durum": _durum_tr(doc.get("status") or ""),
        "yil": str(doc.get("releaseDate") or "")[:4],
        "kaynak": "arama",
    }


def _temiz_metin(t: str) -> str:
    t = re.sub(r"<[^>]+>", " ", t or "")
    t = t.replace("&quot;", '"').replace("&#39;", "'").replace("&amp;", "&")
    return re.sub(r"\s+", " ", t).strip()


def _durum_tr(s: str) -> str:
    return {"RELEASING": "Devam ediyor", "FINISHED": "Tamamlandı",
            "HIATUS": "Arada", "CANCELLED": "İptal", "NOT_YET_RELEASED": "Yakında"}.get(
        (s or "").upper(), s or "")


def ara(q: str, limit: int = 60) -> list:
    q = (q or "").strip()
    if not q:
        return []
    SON_HATA["mesaj"] = ""
    d = json_al(f"{BASE}/api/manga/search?q={urllib.parse.quote(q)}&limit={limit}")
    out, gorulen = [], set()
    for h in (d or {}).get("hits", []):
        doc = h.get("document") or {}
        if not doc.get("slug") or doc["slug"] in gorulen:
            continue
        gorulen.add(doc["slug"])
        out.append(_doc_to_seri(doc))
    if out:
        return out
    # yedek: HTML arama sayfası yoksa ana sayfadaki kartlardan süz
    h = http(f"{BASE}/?q={urllib.parse.quote(q)}") or ""
    for slug, ad, kapak in _kartlari_ayikla(h):
        if q.lower() in ad.lower() and slug not in gorulen:
            gorulen.add(slug)
            out.append({"slug": slug, "ad": ad, "kapak": kapak, "ing": "", "turler": [],
                        "puan": 0, "durum": "", "yil": "", "ozet": "", "kaynak": "arama"})
    return out


def _kartlari_ayikla(html: str):
    """Ana sayfa / listeler: /manga/<slug> bağlantıları + yakınındaki kapak.

    7.5: yalnızca seri sayfasına giden bağlantılar (/manga/<slug>, bölüm numarası
    YOK) kart sayılır. Önceki sürüm bölüm satırlarını da kart sanıp ana sayfada
    "Bölüm 53" gibi sahte seriler üretiyordu.
    """
    out = []
    for m in re.finditer(r'<a[^>]+href="/manga/([^/"]+)"(?!/)[^>]*>(.*?)</a>', html, re.S):
        slug, ic = m.group(1), m.group(2)
        if re.search(r"chapter-row", ic) or re.search(r">\s*Bölüm\s*\d", ic):
            continue
        kapak = ""
        km = re.search(r'(https?://[^\s"\'<>]+\.(?:jpg|jpeg|png|webp))', ic)
        if km:
            kapak = km.group(1)
        ad = ""
        tm = re.search(r'(?:title|alt)="([^"]{2,120})"', ic)
        if tm:
            ad = tm.group(1)
        if not ad:
            ad = _temiz_metin(ic)[:120]
        if not ad:
            continue
        out.append((slug, ad, kapak))
    return out


def ana_sayfa() -> dict:
    """Ana sayfa: "Son Eklenenler" + kategori rafları.

    7.5: Nuxt veri bloğu (__NUXT_DATA__) okunur — site kartları sunucuda
    çizdiği için HTML kazımak kırılgandı ve raflar boş/yanlış adlarla
    geliyordu. Blok okunamazsa HTML'e düşülür.
    """
    h = http(BASE + "/") or ""
    bolumler = []
    one = []
    d = _nuxt_veri(h)
    if d:
        try:
            one = [m.get("bannerImage") or m.get("coverImage") or ""
                   for m in (d.get("carousel") or [])][:6]
        except Exception:  # noqa: BLE001
            one = []
        # 1) Son Eklenenler: yeni bölümü çıkan seriler
        son = []
        gorulen = set()
        for c in (d.get("latest") or []):
            m = c.get("manga") or {}
            slug = m.get("slug")
            if not slug or slug in gorulen:
                continue
            gorulen.add(slug)
            ad = m.get("title") or slug
            son.append({"slug": slug, "ad": ad, "kapak": m.get("coverImage") or "",
                        "alt": "Bölüm " + ", ".join(str(x) for x in (c.get("recentChapters") or [])[:3])})
        if son:
            bolumler.append({"baslik": "Son Eklenenler", "seriler": son[:20]})
        # 2) Kategori rafları
        for raf in (d.get("raflar") or []):
            seriler = []
            for m in (raf.get("mangalar") or [])[:20]:
                if not m.get("slug"):
                    continue
                seriler.append({"slug": m.get("slug"), "ad": m.get("title") or "",
                                "kapak": m.get("coverImage") or "",
                                "alt": _durum_tr(m.get("status") or "")})
            if seriler:
                bolumler.append({"baslik": raf.get("ad") or "Raf", "seriler": seriler,
                                 "liste": raf.get("id") or ""})
        # 3) Popüler mangalar
        pop = []
        for m in (d.get("populer") or [])[:20]:
            if not m.get("slug"):
                continue
            pop.append({"slug": m.get("slug"), "ad": m.get("title") or "",
                        "kapak": m.get("coverImage") or "",
                        "alt": _durum_tr(m.get("status") or "")})
        if pop:
            bolumler.append({"baslik": "Popüler Mangalar", "seriler": pop})
    if not bolumler:
        bolumler = _ana_html_raflar(h)
    if not one:
        for m in re.finditer(r'"(?:bannerImage|coverImage)":"(https:[^"]+)"', h):
            one.append(m.group(1).replace("\\u002F", "/"))
            if len(one) >= 6:
                break
    return {"bolumler": bolumler, "gorseller": one}


def _ana_html_raflar(h: str) -> list:
    """Yedek: ana sayfa HTML'indeki <h2> bölümlerinden raflar."""
    bolumler = []
    parcalar = re.split(r'(<h2[^>]*>.*?</h2>)', h, flags=re.S)
    baslik = ""
    for p in parcalar:
        if p.startswith("<h2"):
            baslik = _temiz_metin(p)
            continue
        if not baslik:
            continue
        kartlar = _kartlari_ayikla(p)
        if not kartlar:
            continue
        gorulen, seriler = set(), []
        for slug, ad, kapak in kartlar:
            if slug in gorulen:
                continue
            gorulen.add(slug)
            seriler.append({"slug": slug, "ad": ad, "kapak": kapak})
        if seriler:
            bolumler.append({"baslik": baslik, "seriler": seriler[:20]})
    return bolumler


def _nuxt_veri(h: str) -> dict:
    """Nuxt 3 sunucu verisini (devalue biçimi) çözüp ana sayfa alanlarını döndürür."""
    m = re.search(r'id="__NUXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return {}
    if not isinstance(d, list):
        return {}

    def coz(v, derin=0):
        if derin > 10:
            return None
        if isinstance(v, int):
            return coz(d[v], derin + 1) if 0 <= v < len(d) else v
        if isinstance(v, list):
            # devalue sarmalları: ["ShallowReactive", i] / ["Reactive", i] / ["NuxtError", i]
            if len(v) == 2 and isinstance(v[0], str) and v[0] in (
                    "ShallowReactive", "Reactive", "Ref", "ShallowRef"):
                return coz(v[1], derin + 1)
            return [coz(x, derin + 1) for x in v]
        if isinstance(v, dict):
            # Kayıt referansları: {"id": 15, "slug": 18, ...} — sarmal çözülünce
            # iç içe sözlük olmaz, alanlar kök dizideki değerlerden gelir.
            return {k: (coz(d[x], derin + 1) if isinstance(x, int) and 0 <= x < len(d) else x)
                    for k, x in v.items()}
        return v

    data = None
    for kayit in d:
        if isinstance(kayit, dict) and "data" in kayit and "pinia" in kayit:
            aday = coz(kayit["data"])
            if isinstance(aday, dict) and aday:
                data = aday
            break
    if not isinstance(data, dict):
        # sarmal çözülmediyse: "latest-mangas" anahtarı taşıyan sözlüğü ara
        for kayit in d:
            if isinstance(kayit, dict) and "latest-mangas" in kayit:
                data = coz(kayit)
                break
    if not isinstance(data, dict):
        return {}
    sonuc = {"carousel": [], "latest": [], "raflar": [], "populer": []}
    for anahtar, deger in data.items():
        if not isinstance(deger, (dict, list)):
            continue
        if anahtar == "carousel-manga" and isinstance(deger, list):
            sonuc["carousel"] = [x for x in deger if isinstance(x, dict)]
        elif anahtar == "latest-mangas" and isinstance(deger, dict):
            sonuc["latest"] = [x for x in (deger.get("chapters") or []) if isinstance(x, dict)]
        elif anahtar.startswith("carousel"):
            continue
        elif isinstance(deger, list) and deger and isinstance(deger[0], dict) \
                and "mangas" in deger[0]:
            for raf in deger:
                sonuc["raflar"].append({"id": raf.get("id") or "", "ad": raf.get("name") or "",
                                        "mangalar": [m for m in (raf.get("mangas") or [])
                                                     if isinstance(m, dict)]})
        elif isinstance(deger, dict) and isinstance(deger.get("mangas"), list):
            # "mangas/total/take/skip": sunucudaki sayfalı sorgular. En büyük
            # liste "popüler mangalar" sorgusudur.
            if len(deger["mangas"]) > len(sonuc["populer"]):
                sonuc["populer"] = [m for m in deger["mangas"] if isinstance(m, dict)]
    return sonuc


def listeler() -> list:
    """Kategori listeleri. 7.5: Nuxt verisinden (HTML bağımlılığı yok)."""
    h = http(BASE + "/") or ""
    d = _nuxt_veri(h)
    out = [{"id": r["id"], "ad": r["ad"], "adet": len(r["mangalar"])}
           for r in (d.get("raflar") or []) if r.get("id")]
    if out:
        return out
    gorulen = set()
    for m in re.finditer(r'href="/list/([a-z0-9]+)"[^>]*>\s*<h2[^>]*>(.*?)</h2>', h, re.S):
        lid, ad = m.group(1), _temiz_metin(m.group(2))
        if lid in gorulen:
            continue
        gorulen.add(lid)
        out.append({"id": lid, "ad": ad})
    if not out:
        for lid in dict.fromkeys(re.findall(r'href="/list/([a-z0-9]+)"', h)):
            out.append({"id": lid, "ad": "Liste"})
    return out


def liste_ac(lid: str) -> dict:
    """Liste içeriği. 7.5: önce ana sayfadaki Nuxt verisinden, yoksa HTML'den."""
    d = _nuxt_veri(http(BASE + "/") or "")
    for raf in (d.get("raflar") or []):
        if raf.get("id") == lid:
            seriler = [{"slug": m.get("slug"), "ad": m.get("title") or "",
                        "kapak": m.get("coverImage") or "",
                        "alt": _durum_tr(m.get("status") or "")}
                       for m in raf.get("mangalar") or [] if m.get("slug")]
            return {"id": lid, "ad": raf.get("ad") or "Liste", "seriler": seriler}
    h = http(f"{BASE}/list/{urllib.parse.quote(lid)}") or ""
    ad = ""
    m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
    if m:
        ad = _temiz_metin(m.group(1))
    seriler, gorulen = [], set()
    for slug, s_ad, kapak in _kartlari_ayikla(h):
        if slug in gorulen:
            continue
        gorulen.add(slug)
        seriler.append({"slug": slug, "ad": s_ad, "kapak": kapak})
    return {"id": lid, "ad": ad or "Liste", "seriler": seriler}


_SAYISAL = re.compile(r">\s*(\d{1,3})\s*<")


def _seri_html_bilgi(h: str) -> dict:
    """Seri sayfası HTML'inden sayısal puan ve tür adları."""
    out = {}
    m = re.search(r'(?:Puan|Ortalama|Score)\D{0,40}?(\d{1,3}(?:\.\d)?)', h, re.I)
    if m:
        try:
            out["puan"] = int(float(m.group(1)))
        except ValueError:
            pass
    turler = []
    for t in re.findall(r'href="/genre/([a-z0-9-]+)"[^>]*>\s*([^<]{2,30})\s*<', h):
        ad = _temiz_metin(t[1])
        if ad and ad not in turler:
            turler.append(ad)
    if turler:
        out["turler"] = turler[:8]
    return out


def seri_bilgi(slug: str) -> dict:
    d = json_al(f"{BASE}/api/manga/{urllib.parse.quote(slug)}") or {}
    if d.get("slug"):
        s = _doc_to_seri(d)
        if not s.get("puan") or not s.get("turler"):
            ek = _seri_html_bilgi(http(f"{BASE}/manga/{urllib.parse.quote(slug)}") or "")
            for k, v in ek.items():
                if not s.get(k):
                    s[k] = v
    else:
        s = {"slug": slug, "ad": slug, "ing": "", "kapak": "", "ozet": "", "turler": [],
             "puan": 0, "durum": "", "yil": "", "banner": ""}
        h = http(f"{BASE}/manga/{urllib.parse.quote(slug)}") or ""
        m = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        if m:
            s["ad"] = _temiz_metin(m.group(1)) or slug
        m = re.search(r'<img[^>]+src="(https?://[^"]+)"[^>]*', h)
        if m:
            s["kapak"] = m.group(1)
        m = re.search(r"(\d+)\s*Bölüm\s*•\s*(\d{4})", h)
        if m:
            s["bolum_sayisi"] = int(m.group(1))
            s["yil"] = m.group(2)
    # bölüm sayısı (HTML başlığından)
    h = http(f"{BASE}/manga/{urllib.parse.quote(slug)}") or ""
    m = re.search(r"(\d+)\s*Bölüm\s*•\s*(\d{4})", h)
    if m:
        s["bolum_sayisi"] = int(m.group(1))
        s["yil"] = s.get("yil") or m.group(2)
    if not s.get("kapak"):
        m = re.search(r'"(https://cdn\.zukrein\.com/[^"]+)"', h)
        if m:
            s["kapak"] = m.group(1)
    return s


_BOLUM_ONBELLEK: dict[str, tuple[float, dict]] = {}
BOLUM_TTL = 600


def _bolum_satirlari(html: str, slug: str) -> dict:
    """Bölüm listesi sayfasındaki satırlar: {no: "kaynak adı"}.

    Satır biçimi: <a href="/manga/<slug>/<no>" ...> ... Bölüm <no> ... </span>
    <span ...>6 months ago · Otaku Angel</span> ...
    """
    out = {}
    for m in RE_BOLUM.finditer(html):
        if m.group(1) != slug:
            continue
        try:
            no = int(m.group(2))
        except ValueError:
            continue
        ic = m.group(3)
        kaynak = ""
        k = ic.find("Bölüm")
        if k >= 0:
            parca = re.match(r"Bölüm\s*\d+\s*(?:<!---->)?\s*</span>\s*<span[^>]*>([^<]*)", ic[k:])
            if parca:
                metin = _temiz_metin(parca.group(1))
                kaynak = metin.split("·")[-1].strip() if "·" in metin else metin
        out[no] = kaynak
    return out


def bolumler(slug: str, sinir: int = 60, taze: bool = False) -> dict:
    """Bölüm listesi: {no: "kaynak adı"} + sayfa sayısı.

    Sayfalama: /chapters?page=N&order=desc. Yeni bölüm gelmeyince durur.
    7.5: sayfa sınırı 400'den 60'a indi (gerçekte en uzun seri ~10 sayfa) ve
    satır çözümlemesi sınıf adına bağımlı olmaktan çıktı — eksik bölümlerin
    ana nedeni buydu.
    """
    onb = _BOLUM_ONBELLEK.get(slug)
    if onb and not taze and time.time() - onb[0] < BOLUM_TTL:
        return onb[1]
    out: dict[int, str] = {}
    sayfa = 1
    while sayfa <= sinir:
        h = http(f"{BASE}/manga/{urllib.parse.quote(slug)}/chapters?page={sayfa}&order=desc")
        if not h:
            break
        gelen = _bolum_satirlari(h, slug)
        yeni = 0
        for no, kaynak in gelen.items():
            if no in out:
                continue
            out[no] = kaynak
            yeni += 1
        if yeni == 0:
            break
        sayfa += 1
        time.sleep(0.1)
    # API'deki toplam: HTML'de bir sayfa boş dönse bile eksikleri fark edelim
    d = json_al(f"{BASE}/api/manga/{urllib.parse.quote(slug)}") or {}
    toplam = int(d.get("totalChapters") or 0)
    ilk = int(d.get("firstChapter") or 1)
    if toplam and len(out) < toplam and toplam <= 2000:
        # eksik numaraları doğrudan dene (bölüm sayfası açılıyorsa listeye ekle)
        eksik = [n for n in range(max(1, ilk), toplam + 1) if n not in out]
        for n in eksik[:200]:
            if _bolum_var(slug, n):
                out[n] = ""
    sonuc = {"bolumler": dict(sorted(out.items())), "sayfa": sayfa - 1, "toplam": toplam}
    _BOLUM_ONBELLEK[slug] = (time.time(), sonuc)
    if len(_BOLUM_ONBELLEK) > 60:
        for eski in sorted(_BOLUM_ONBELLEK, key=lambda k: _BOLUM_ONBELLEK[k][0])[:30]:
            _BOLUM_ONBELLEK.pop(eski, None)
    return sonuc


def _bolum_var(slug: str, no: int) -> bool:
    """Bölüm gerçekten var mı? (sayfası açılıyor ve en az bir görsel içeriyor)"""
    h = http(f"{BASE}/manga/{urllib.parse.quote(slug)}/{int(no)}", deneme=1, timeout=25)
    if not h:
        return False
    return bool(RE_IMG.search(h))


def sayfalar(slug: str, no: int) -> list:
    h = http(f"{BASE}/manga/{urllib.parse.quote(slug)}/{int(no)}")
    if not h:
        return []
    urls = [u for u in dict.fromkeys(RE_IMG.findall(h))
            if "/cover" not in u and "/banner" not in u]
    if not urls:
        urls = list(dict.fromkeys(RE_IMG2.findall(h)))
    if not urls:
        # JSON içinde kaçışlı adresler
        urls = list(dict.fromkeys(
            x.replace("\\u002F", "/").replace("\\/", "/")
            for x in re.findall(r'(https?:[^"\']+?\.(?:webp|jpg|jpeg|png))', h)))
        urls = [u for u in urls if CDN in u or "/manga/" in u]
    def anahtar(u):
        m = RE_SAYFA_NO.search(u.split("?")[0])
        if m:
            return (0, int(m.group(1)), u)
        # 1-x.webp yerine sadece "1.webp" gibi adlar da olabilir
        m2 = re.search(r"/(\d+)\.(?:webp|jpg|jpeg|png|avif)$", u.split("?")[0])
        return (0, int(m2.group(1)), u) if m2 else (1, 0, u)

    return [urllib.parse.quote(u, safe=":/?&=%#+,") for u in sorted(urls, key=anahtar)]


# ---------------------------------------------------------------- indirme durumu
KILIT = threading.RLock()   # log() da kilit alır: dış çağrılar kilitliyken log yazabilmeli
IS: dict = {
    "aktif": False, "duraklat": False, "iptal": False,
    "slug": "", "seri": "", "ing": "", "hedef": "", "bicim": "cbz",
    "kuyruk": [], "bolum_no": None, "tamamlanan": 0, "toplam_bolum": 0,
    "sayfa_indirilen": 0, "sayfa_toplam": 0, "toplam_sayfa": 0,
    "toplam_bayt": 0, "baslangic": None, "bitis": None,
    "log": [], "log_no": 0, "hata": "", "cikti": [], "hatali": [],
    "atlanan": 0, "hiz_ornek": [], "bolum_gecmis": [], "gecen": 0.0,
    "disk_hatasi": "",
}
LOG_SINIR = 400
PARALEL_UST = 16


def log(s: str, tip: str = "bilgi"):
    with KILIT:
        IS["log_no"] += 1
        IS["log"].append({"no": IS["log_no"], "t": time.strftime("%H:%M:%S") + "  " + s,
                          "tip": tip})
        if len(IS["log"]) > LOG_SINIR:
            del IS["log"][:len(IS["log"]) - LOG_SINIR]


def _bekle_kapilar():
    """Duraklat/iptal kapıları."""
    while True:
        with KILIT:
            if IS["iptal"]:
                return False
            if not IS["duraklat"]:
                return True
        time.sleep(0.2)


def _sayfa_cek(args):
    url, yol, no = args
    if not _bekle_kapilar():
        return (no, 0, "iptal")
    if os.path.exists(yol) and os.path.getsize(yol) > 512:
        return (no, 0, "atlandi")
    veri = http(url, ikili=True, deneme=3, timeout=40)
    if not veri or len(veri) < 400:
        return (no, 0, "hata")
    gecici = yol + ".part"
    try:
        with open(gecici, "wb") as f:
            f.write(veri)
        os.replace(gecici, yol)
    except OSError as e:
        return (no, 0, f"yazma:{e}")
    return (no, len(veri), "tamam")


def _gorsel_listesi(klasor: str) -> list:
    try:
        adlar = [f for f in os.listdir(klasor) if f.lower().endswith(GORSEL_UZANTI)]
    except OSError:
        return []
    return sorted(adlar, key=sayfa_sirasi)


def _cbz_yaz(klasor: str, hedef_dosya: str) -> int:
    adlar = _gorsel_listesi(klasor)
    if not adlar:
        return 0
    gecici = hedef_dosya + ".part"
    with zipfile.ZipFile(gecici, "w", zipfile.ZIP_STORED) as z:
        for a in adlar:
            z.write(os.path.join(klasor, a), arcname=a)
    os.replace(gecici, hedef_dosya)
    return len(adlar)


def _pdf_yaz(klasor: str, hedef_dosya: str, kalite: int = 84) -> int:
    try:
        from PIL import Image
    except ImportError:
        return 0
    adlar = _gorsel_listesi(klasor)
    if not adlar:
        return 0
    sayfalar = []
    try:
        for a in adlar:
            with Image.open(os.path.join(klasor, a)) as im:
                im = im.convert("RGB")
                if im.width > 1600:
                    im = im.resize((1600, int(im.height * 1600 / im.width)), Image.LANCZOS)
                sayfalar.append(im.copy())
        if not sayfalar:
            return 0
        gecici = hedef_dosya + ".part"
        sayfalar[0].save(gecici, "PDF", save_all=True, append_images=sayfalar[1:],
                         resolution=150.0)
        os.replace(gecici, hedef_dosya)
        return len(sayfalar)
    finally:
        for s in sayfalar:
            try:
                s.close()
            except Exception:
                pass


def _sil(yol: str):
    try:
        if os.path.isdir(yol):
            shutil.rmtree(yol, ignore_errors=True)
        elif os.path.exists(yol):
            os.remove(yol)
    except OSError:
        pass


def _seri_klasor(hedef: str, seri: str, ing: str) -> str:
    ad = seri
    if ing:
        ad = f"{seri} ({ing})"
    yol = os.path.join(hedef, guvenli_ad(ad))
    os.makedirs(yol, exist_ok=True)
    return yol


def _bolum_dosya_adi(no: int, bicim: str) -> str:
    temel = guvenli_ad(f"Bolum {int(no):03d}", bosluk=False)
    return temel + {"cbz": ".cbz", "pdf": ".pdf"}.get(bicim, "")


def _isci(slug: str, seri: str, ing: str, liste: list, hedef: str, bicim: str,
          kalite: int, paralel: int):
    klasor = ""
    try:
        klasor = _seri_klasor(hedef, seri, ing)
    except (OSError, ValueError) as e:
        with KILIT:
            IS["hata"] = f"Klasör oluşturulamadı: {e}"
            IS["disk_hatasi"] = str(e)[:160]
            IS["aktif"] = False
            IS["bitis"] = time.time()
        log(f"Klasör oluşturulamadı: {e}", "hata")
        log(f"İndirme klasörü: {hedef} — Ayarlar → İndirme Tanılama'dan yazılabilir "
            f"bir klasör seç.", "hata")
        return
    paralel = max(1, min(PARALEL_UST, int(paralel or 8)))
    for idx, no in enumerate(liste, 1):
        if not _bekle_kapilar():
            log("İptal edildi.", "uyari")
            break
        with KILIT:
            IS["bolum_no"] = no
            IS["tamamlanan"] = idx - 1
            IS["sayfa_indirilen"] = 0
            IS["sayfa_toplam"] = 0
        bas = time.time()
        try:
            urls = sayfalar(slug, no)
            if not urls:
                log(f"Bölüm {no}: sayfa bulunamadı (kilitli olabilir), atlandı.", "uyari")
                continue
            with KILIT:
                IS["sayfa_toplam"] = len(urls)
            gecici = os.path.join(klasor, f".tmp_{no}")
            try:
                os.makedirs(gecici, exist_ok=True)
            except (OSError, ValueError) as e:
                with KILIT:
                    IS["disk_hatasi"] = str(e)[:160]
                    IS["hata"] = f"Bölüm {no}: geçici klasör açılamadı: {e}"
                log(f"Bölüm {no}: geçici klasör açılamadı ({e}).", "hata")
                continue
            isler = []
            for i, u in enumerate(urls, 1):
                ext = os.path.splitext(u.split("?")[0])[1].lower()
                if ext not in GORSEL_UZANTI:
                    ext = ".webp"
                isler.append((u, os.path.join(gecici, f"{i:04d}{ext}"), i))
            hatali = []
            with ThreadPoolExecutor(max_workers=paralel) as havuz:
                gelecek = [havuz.submit(_sayfa_cek, x) for x in isler]
                for f in as_completed(gelecek):
                    i, bayt, durum = f.result()
                    with KILIT:
                        IS["sayfa_indirilen"] += 1
                        if durum == "tamam":
                            IS["toplam_sayfa"] += 1
                            IS["toplam_bayt"] += bayt
                            IS["hiz_ornek"].append((time.time(), bayt))
                            if len(IS["hiz_ornek"]) > 60:
                                del IS["hiz_ornek"][:-60]
                        elif durum == "atlandi":
                            IS["atlanan"] += 1
                        elif durum == "hata":
                            hatali.append(i)
                        elif durum.startswith("yazma:"):
                            hatali.append(i)
                            IS["disk_hatasi"] = durum[6:][:160]
            with KILIT:
                if IS["iptal"]:
                    _sil(gecici)
                    log("İptal edildi.", "uyari")
                    break
            if hatali:
                with KILIT:
                    IS["hatali"].extend(f"B{no}/s{i}" for i in hatali)
                log(f"Bölüm {no}: {len(hatali)} sayfa indirilemedi.", "uyari")
            if bicim == "cbz":
                son = os.path.join(klasor, _bolum_dosya_adi(no, "cbz"))
                try:
                    n = _cbz_yaz(gecici, son)
                except OSError as e:
                    with KILIT:
                        IS["disk_hatasi"] = str(e)[:160]
                    n = 0
                _sil(gecici)
                if not n:
                    log(f"Bölüm {no}: CBZ yazılamadı ({IS['disk_hatasi'] or 'sayfa yok'}).",
                        "hata")
                    continue
                log(f"Bölüm {no} → CBZ · {n} sayfa", "ok")
            elif bicim == "pdf":
                son = os.path.join(klasor, _bolum_dosya_adi(no, "pdf"))
                n = _pdf_yaz(gecici, son, kalite)
                _sil(gecici)
                if not n:
                    log(f"Bölüm {no}: PDF yazılamadı (Pillow yok?).", "hata")
                    continue
                log(f"Bölüm {no} → PDF · {n} sayfa", "ok")
            else:
                # klasör: bölüm klasörünün içinde sayfalar fotoğraf olarak
                son = os.path.join(klasor, _bolum_dosya_adi(no, ""))
                _sil(son)
                try:
                    os.replace(gecici, son)
                except OSError as e:
                    with KILIT:
                        IS["disk_hatasi"] = str(e)[:160]
                    _sil(gecici)
                    log(f"Bölüm {no}: klasör yazılamadı ({IS['disk_hatasi']}).", "hata")
                    continue
                # galerinin/telefonun görmesi için ortam tara (tek çağrıda hepsi)
                if os.path.isdir(son):
                    _galeri_bildir([os.path.join(son, ad) for ad in sorted(os.listdir(son))
                                    if ad.lower().endswith(GORSEL_UZANTI)])
                log(f"Bölüm {no} → klasör · {len(urls)} sayfa", "ok")
            with KILIT:
                IS["tamamlanan"] = idx
                IS["cikti"].append(son)
                IS["bolum_gecmis"].append({"no": no, "sure": round(time.time() - bas, 1),
                                           "sayfa": len(urls)})
        except Exception as e:
            with KILIT:
                IS["hata"] = f"Bölüm {no}: {e}"
            log(f"Bölüm {no} hatası: {e}", "hata")
    with KILIT:
        IS["aktif"] = False
        IS["bitis"] = time.time()
        IS["bolum_no"] = None
        if not IS["iptal"]:
            log(f"BITTI · {IS['tamamlanan']} bölüm · {IS['toplam_sayfa']} sayfa · "
                f"{boyut_metni(IS['toplam_bayt'])}", "ok")
            log(f"Klasör: {klasor}")
            if IS["disk_hatasi"]:
                log(f"Disk yazma hatası: {IS['disk_hatasi']}", "hata")
                log(f"İndirme klasörü: {hedef} — Ayarlar'dan başka bir klasör seç "
                    f"ya da dosya yöneticisinden bu klasöre yazma izni ver.", "hata")
            if IS["hatali"]:
                log(f"{len(IS['hatali'])} sayfa eksik; aynı bölümü tekrar indirirsen "
                    f"kalanlar tamamlanır.", "uyari")


def indirme_baslat(slug: str, seri: str, ing: str, liste: list, hedef: str,
                   bicim: str = "cbz", kalite: int = 84, paralel: int = 8) -> dict:
    if bicim == "pdf" and not pdf_destegi():
        bicim = "cbz"
    with KILIT:
        if IS["aktif"]:
            return {"hata": "Zaten çalışan bir indirme var."}
        if not hedef or not _yazilabilir(hedef):
            yeni = hedef_dizin()          # kayıtlı yol ölmüşse yazılabilir olana geçer
            if not yeni or not _yazilabilir(yeni):
                return {"hata": f"İndirme klasörüne yazılamıyor: {hedef or yeni}. "
                                f"Ayarlar → İndirme Tanılama'dan yazılabilir bir klasör seç."}
            hedef = yeni
        IS.update({
            "aktif": True, "duraklat": False, "iptal": False, "slug": slug,
            "seri": seri, "ing": ing, "hedef": hedef,
            "kuyruk": list(liste), "bolum_no": None, "tamamlanan": 0,
            "toplam_bolum": len(liste), "sayfa_indirilen": 0, "sayfa_toplam": 0,
            "toplam_sayfa": 0, "toplam_bayt": 0, "baslangic": time.time(),
            "bitis": None, "log": [], "log_no": 0, "hata": "", "cikti": [],
            "hatali": [], "atlanan": 0, "hiz_ornek": [], "bolum_gecmis": [],
            "disk_hatasi": "",
        })
        # biçim anahtarını ayırıp yazıyoruz: tek satırda koşullu ifade
        # bu Python sürümünde sözlük güncellemesine yansımıyordu
        IS["bicim"] = bicim if bicim in ("cbz", "pdf") else "klasor"
    log(f"Başladı: {seri} · {len(liste)} bölüm · {bicim.upper()}")
    threading.Thread(target=_isci, args=(slug, seri, ing, list(liste), hedef, bicim,
                                         kalite, paralel), daemon=True).start()
    return {"ok": True}


def indirme_kontrol(komut: str) -> dict:
    with KILIT:
        if komut == "duraklat" and IS["aktif"]:
            IS["duraklat"] = True
            log("Duraklatıldı.", "uyari")
        elif komut == "devam" and IS["aktif"]:
            IS["duraklat"] = False
            log("Devam ediyor.")
        elif komut == "iptal" and IS["aktif"]:
            IS["iptal"] = True
            IS["duraklat"] = False
            log("İptal isteniyor…", "uyari")
    return {"ok": True}


def durum(son_no: int = 0) -> dict:
    d = _durum_ham(son_no)
    d["hedef_klasor"] = hedef_dizin()   # kütüphane taraması kilidin dışında
    d["surum"] = SURUM
    return d


def _durum_ham(son_no: int = 0) -> dict:
    with KILIT:
        d = {k: v for k, v in IS.items() if k not in ("log", "hiz_ornek")}
        tam = list(IS["log"])
        hiz_ornek = list(IS["hiz_ornek"])
        d["log_no"] = IS["log_no"]
    if son_no and 0 < son_no <= d["log_no"]:
        d["log"] = [x for x in tam if x["no"] > son_no][-150:]
        d["log_tam"] = False
    else:
        d["log"] = tam[-150:]
        d["log_tam"] = True
    tb = d.get("toplam_bolum") or 0
    si = d.get("sayfa_indirilen") or 0
    st = d.get("sayfa_toplam") or 0
    if tb:
        parca = (si / st) if st else 0
        d["yuzde"] = round(min(100.0, (d["tamamlanan"] + parca) / tb * 100), 1)
        d["bolum_yuzde"] = round(d["tamamlanan"] / tb * 100, 1)
    else:
        d["yuzde"] = d["bolum_yuzde"] = 0.0
    # hız (sayfa/sn ve bayt/sn) — son 20 saniye
    simdi = time.time()
    ornek = [(t, b) for t, b in hiz_ornek if simdi - t <= 20]
    if len(ornek) >= 2:
        gecen = max(0.4, ornek[-1][0] - ornek[0][0])
        d["hiz_sayfa"] = round(len(ornek) / gecen, 2)
        d["hiz_bayt"] = round(sum(b for _, b in ornek) / gecen)
    else:
        d["hiz_sayfa"] = 0.0
        d["hiz_bayt"] = 0
    if d.get("baslangic"):
        d["gecen"] = round((d.get("bitis") or simdi) - d["baslangic"], 1)
    kalan_sayfa = max(0, (d.get("sayfa_toplam") or 0) - si)
    kalan_bolum = max(0, tb - (d.get("tamamlanan") or 0) - (1 if d.get("bolum_no") else 0))
    if d["hiz_sayfa"] > 0.02 and st:
        tahmin_sayfa = kalan_sayfa / d["hiz_sayfa"]
        d["kalan_sure"] = int(tahmin_sayfa + kalan_bolum * (st / d["hiz_sayfa"]))
    else:
        d["kalan_sure"] = None
    d["boyut"] = boyut_metni(d.get("toplam_bayt") or 0)
    d["bitti_mi"] = bool(tb) and not d.get("aktif") and not d.get("iptal") \
        and d.get("bitis") is not None
    return d


# ---------------------------------------------------------------- kütüphane
def _pdf_sayfa_sayisi(yol: str) -> int:
    """PDF okuma telefonda yok (PyMuPDF APK'ya girmez); kütüphanede yalnızca listelenir."""
    return 0


def _cbz_sayfa_sayisi(yol: str) -> int:
    try:
        with zipfile.ZipFile(yol) as z:
            return len([n for n in z.namelist() if n.lower().endswith(GORSEL_UZANTI)])
    except Exception:
        return 0


# ---------------------------------------------------------------- çoklu kök
def _yazilabilir_mu(yol: str) -> bool:
    """Klasör var ve içine yazılabiliyor mu (yoksa oluşturmayı dener)."""
    try:
        os.makedirs(yol, exist_ok=True)
        deneme = os.path.join(yol, ".ma_deneme")
        with open(deneme, "w", encoding="utf-8") as f:
            f.write("x")
        os.remove(deneme)
        return True
    except OSError:
        return False


def hedef_kokleri() -> list:
    """Taranacak TÜM indirme kökleri: ana hedef + kullanıcının ekledikleri."""
    ana = hedef_dizin()
    out = [ana]
    gorulen = {os.path.normcase(os.path.realpath(ana))}
    for y in (ayar_oku().get("ek_kokler") or []):
        y = str(y or "").strip()
        if not y or not os.path.isdir(y):
            continue
        ger = os.path.normcase(os.path.realpath(y))
        if ger in gorulen:
            continue
        gorulen.add(ger)
        out.append(y)
        # "alt klasörlere de bak" açıksa, bölüm içeren alt klasörler de kök sayılır
        if kok_alt_klasor(y):
            for alt in alt_klasorler(y, int(ayar_oku().get("ek_derinlik") or 3)):
                g = os.path.normcase(os.path.realpath(alt))
                if g in gorulen:
                    continue
                gorulen.add(g)
                out.append(alt)
    return out


def alt_klasorler(kok: str, derinlik: int = 3) -> list:
    """Kökün ALTINDAKİ, doğrudan bölüm/seri içeren klasörleri bulur.

    Kullanıcı ör. `Download` ekler; seriler `Download/manga/Seri Adı` gibi
    bir alt klasörde duruyorsa onları da görebilelim diye, alt klasörler
    "seri kökü" sayılır. Gereksiz derin inmeyi önlemek için:
      - gizli klasörler (. ile başlayan) atlanır
      - 60'tan fazla öğe içeren klasör (ör. oyun ROM arşivi) taranmaz
      - alt klasörü olup hiç bölüm içermeyen dallar budanır
    """
    if not kok or not os.path.isdir(kok):
        return []
    if os.environ.get("MANGA_EK_DERINLIK"):
        try:
            derinlik = int(os.environ["MANGA_EK_DERINLIK"])
        except ValueError:
            pass
    out = []

    def bolum_var(yol: str) -> bool:
        """Bu klasör doğrudan bölüm içeriyor mu (klasör / cbz / pdf)?"""
        try:
            adlar = os.listdir(yol)
        except OSError:
            return False
        for ad in adlar:
            if ad.startswith("."):
                continue
            p = os.path.join(yol, ad)
            if os.path.isdir(p):
                try:
                    if _gorsel_listesi(p):
                        return True
                except OSError:
                    continue
            elif ad.lower().endswith((".cbz", ".zip", ".pdf")):
                return True
        return False

    def _bolum_klasorleri_var(yol: str) -> bool:
        """yol'un çocukları bölüm klasörü mü (içlerinde görsel var)?"""
        try:
            adlar = os.listdir(yol)
        except OSError:
            return False
        for ad in adlar:
            if ad.startswith("."):
                continue
            p = os.path.join(yol, ad)
            if os.path.isdir(p):
                try:
                    if _gorsel_listesi(p):
                        return True
                except OSError:
                    continue
        return False

    def gez(yol: str, kalan: int):
        # kalan = bu seviyeden itibaren kaç seviye daha inilebileceği.
        # kalan=1 -> yol'un çocukları değerlendirilir, torunlarına inilmez.
        if kalan <= 0:
            return
        try:
            adlar = sorted(os.listdir(yol))
        except OSError:
            return
        if len(adlar) > 60:          # rom arşivi / indirme çöplüğü — tarama
            return
        for ad in adlar:
            if ad.startswith("."):
                continue
            p = os.path.join(yol, ad)
            if not os.path.isdir(p):
                continue
            try:
                if len(os.listdir(p)) > 60:
                    continue
            except OSError:
                continue
            if bolum_var(p):
                out.append(p)
            elif kalan > 1 and _bolum_klasorleri_var(p):
                # p, bölüm klasörlerini (ör. "Bolum 1") içeren SERİ klasörü.
                # derinlik=1 ise daha aşağı inilmez: bu bir ara klasördür.
                out.append(p)
            else:
                gez(p, kalan - 1)

    gez(kok, derinlik)
    return out


def kok_alt_klasor(ek_kok: str) -> bool:
    """Bu ek kök için 'alt klasörlere de bak' açık mı?"""
    a = ayar_oku()
    if not a.get("ek_alt_klasor", True):
        return False
    ozel = a.get("ek_alt_ozel") or {}
    if isinstance(ozel, dict) and ek_kok in ozel:
        return bool(ozel[ek_kok])
    return True


def ek_kok_alt_ayar(yol: str, acik: bool) -> dict:
    """Tek bir ek kök için alt klasör taramasını açar/kapatır."""
    yol = str(yol or "").strip()
    a = ayar_oku()
    ozel = dict(a.get("ek_alt_ozel") or {})
    ozel[yol] = bool(acik)
    ayar_yaz({"ek_alt_ozel": ozel})
    return {"ok": True, "alt": bool(acik)}


def ek_kok_ekle(yol: str) -> dict:
    """Kütüphaneye taranacak ek bir klasör ekler."""
    yol = str(yol or "").strip()
    if not yol:
        return {"hata": "Klasör yolu boş"}
    if not os.path.isdir(yol):
        return {"hata": f"Klasör yok: {yol}"}
    if not os.access(yol, os.R_OK):
        return {"hata": f"Bu klasöre erişilemiyor (izin yok): {yol}"}
    ekler = list(ayar_oku().get("ek_kokler") or [])
    ger = {os.path.normcase(os.path.realpath(x)) for x in ekler + [hedef_dizin()]}
    if os.path.normcase(os.path.realpath(yol)) in ger:
        return {"hata": "Bu klasör zaten listede"}
    ekler.append(yol)
    ayar_yaz({"ek_kokler": ekler})
    return {"ok": True, "ek_kokler": ekler}


def ek_kok_cikar(yol: str) -> dict:
    """Ek klasörü listeden çıkarır (dosyalara dokunmaz)."""
    ger = os.path.normcase(os.path.realpath(str(yol or "")))
    ekler = [x for x in (ayar_oku().get("ek_kokler") or [])
             if os.path.normcase(os.path.realpath(x)) != ger]
    ayar_yaz({"ek_kokler": ekler})
    return {"ok": True, "ek_kokler": ekler}


def kutuphane(kok: str | None = None) -> list:
    """Kütüphane: verilen kök (yoksa ana hedef + ek köklerin hepsi)."""
    if kok is None:
        out = []
        gorulen = set()
        # alt klasör köklerinde seri, kökün KENDİSİ olabilir (ör. .../manga/Seri Adı).
        # Bu yüzden önce kökün kendisini seri saymayı dene, sonra çocuklarını tara.
        for k in hedef_kokleri():
            for s in _kok_serisi(k) + kutuphane(k):
                anahtar = os.path.normcase(s["seri"])
                if anahtar in gorulen:      # aynı seri iki kökte varsa ilkini göster
                    continue
                gorulen.add(anahtar)
                out.append(s)
        out.sort(key=lambda s: s["seri"].lower())
        return out
    if not os.path.isdir(kok):
        return []
    out = []
    for seri in sorted(os.listdir(kok)):
        if seri.startswith("."):
            continue
        yol = os.path.join(kok, seri)
        if not os.path.isdir(yol):
            continue
        bolumler_l, toplam_sayfa = [], 0
        for ad in sorted(os.listdir(yol), key=sayfa_sirasi):
            if ad.startswith("."):
                continue
            p = os.path.join(yol, ad)
            try:
                if os.path.isdir(p):
                    n = len(_gorsel_listesi(p))
                    if not n:
                        continue
                    b = sum(os.path.getsize(os.path.join(p, f)) for f in os.listdir(p)
                            if not f.endswith(".part"))
                    bolumler_l.append({"ad": ad, "tur": "klasor", "sayfa": n, "boyut": b})
                elif ad.lower().endswith((".cbz", ".zip")):
                    n = _cbz_sayfa_sayisi(p)
                    bolumler_l.append({"ad": ad, "tur": "cbz", "sayfa": n,
                                       "boyut": os.path.getsize(p)})
                elif ad.lower().endswith(".pdf"):
                    bolumler_l.append({"ad": ad, "tur": "pdf", "sayfa": _pdf_sayfa_sayisi(p),
                                       "boyut": os.path.getsize(p)})
            except OSError:
                continue
        if bolumler_l:
            toplam_sayfa = sum(b.get("sayfa") or 0 for b in bolumler_l)
            out.append({
                "seri": seri, "yol": yol, "kok": kok, "bolumler": bolumler_l,
                "boyut": sum(b["boyut"] for b in bolumler_l),
                "sayfa": toplam_sayfa,
                "tarih": max(os.path.getmtime(os.path.join(yol, b["ad"])) for b in bolumler_l),
            })
    return out


def _kok_serisi(kok: str) -> list:
    """Kökün KENDİSİ bir seri klasörüyse onu tek seri olarak döndürür.

    Ek klasörün alt klasörü seri klasörü olabilir (ör. Download/manga/Seri Adı).
    Kütüphane onu ancak bu şekilde görebilir; aksi hâlde bölüm klasörleri
    seri gibi görünürdü.
    """
    if not kok or not os.path.isdir(kok):
        return []
    try:
        adlar = [x for x in os.listdir(kok) if not x.startswith(".")]
    except OSError:
        return []
    if not adlar:
        return []
    if os.path.basename(os.path.realpath(kok)) in ("", os.sep):
        return []
    bolumler_l, toplam = [], 0
    for ad in sorted(adlar, key=sayfa_sirasi):
        p = os.path.join(kok, ad)
        try:
            if os.path.isdir(p):
                n = len(_gorsel_listesi(p))
                if not n:
                    continue
                b = sum(os.path.getsize(os.path.join(p, f)) for f in os.listdir(p)
                        if not f.endswith(".part"))
                bolumler_l.append({"ad": ad, "tur": "klasor", "sayfa": n, "boyut": b})
            elif ad.lower().endswith((".cbz", ".zip")):
                bolumler_l.append({"ad": ad, "tur": "cbz",
                                   "sayfa": _cbz_sayfa_sayisi(p),
                                   "boyut": os.path.getsize(p)})
            elif ad.lower().endswith(".pdf"):
                bolumler_l.append({"ad": ad, "tur": "pdf",
                                   "sayfa": _pdf_sayfa_sayisi(p),
                                   "boyut": os.path.getsize(p)})
        except OSError:
            continue
    if not bolumler_l:
        return []
    # kökün kendisi seri sayılsın: içinde başka klasörler de olabilir ama
    # bölüm gibi görünen öğeler varsa yeter.
    return [{
        "seri": os.path.basename(os.path.realpath(kok)), "yol": kok, "kok": kok,
        "bolumler": bolumler_l, "boyut": sum(b["boyut"] for b in bolumler_l),
        "sayfa": sum(b.get("sayfa") or 0 for b in bolumler_l),
        "tarih": max((os.path.getmtime(os.path.join(kok, b["ad"])) for b in bolumler_l),
                     default=0),
    }]


def _bolum_yolu(seri: str, bolum: str) -> str:
    for s in kutuphane():
        if s["seri"] == seri:
            return os.path.join(s["yol"], bolum)
    return os.path.join(hedef_dizin(), guvenli_ad(seri), bolum)


def bolum_ac(seri: str, bolum: str) -> dict:
    """Bölümün sayfa sayısı ve okuma için adres listesi."""
    yol = _bolum_yolu(seri, bolum)
    q = lambda k, v: urllib.parse.quote(str(v), safe="")
    if os.path.isdir(yol):
        n = len(_gorsel_listesi(yol))
        return {"tur": "klasor", "sayfa": n,
                "liste": [f"kitap/sayfa?seri={q('s', seri)}&bolum={q('b', bolum)}&i={i}"
                          for i in range(n)]}
    if yol.lower().endswith((".cbz", ".zip")):
        n = _cbz_sayfa_sayisi(yol)
        return {"tur": "cbz", "sayfa": n,
                "liste": [f"kitap/sayfa?seri={q('s', seri)}&bolum={q('b', bolum)}&i={i}"
                          for i in range(n)]}
    if yol.lower().endswith(".pdf"):
        return {"tur": "pdf", "sayfa": 0, "liste": [],
                "hata": "PDF dosyaları telefonda açılamaz (CBZ ya da klasör olarak indir)."}
    return {"tur": "", "sayfa": 0, "liste": [], "hata": "Bölüm bulunamadı"}


def bolum_sayfa(seri: str, bolum: str, i: int):
    yol = _bolum_yolu(seri, bolum)
    i = int(i)
    if os.path.isdir(yol):
        adlar = _gorsel_listesi(yol)
        if 0 <= i < len(adlar):
            try:
                with open(os.path.join(yol, adlar[i]), "rb") as f:
                    return f.read()
            except OSError:
                return None
    elif yol.lower().endswith((".cbz", ".zip")):
        try:
            with zipfile.ZipFile(yol) as z:
                adlar = sorted([n for n in z.namelist() if n.lower().endswith(GORSEL_UZANTI)],
                               key=sayfa_sirasi)
                if 0 <= i < len(adlar):
                    return z.read(adlar[i])
        except Exception:
            return None
    return None


def _boyut(yol: str) -> int:
    try:
        if os.path.isfile(yol):
            return os.path.getsize(yol)
        return sum(os.path.getsize(os.path.join(k, a))
                   for k, _, adlar in os.walk(yol) for a in adlar)
    except OSError:
        return 0


def bolum_sil(seri: str, bolum: str) -> dict:
    yol = _bolum_yolu(seri, bolum)
    if not os.path.exists(yol):
        return {"hata": "Bulunamadı"}
    boyut = _boyut(yol)
    _sil(yol)
    # seri klasörü boş kaldıysa bırakma
    try:
        ust = os.path.dirname(yol)
        if os.path.isdir(ust) and not [x for x in os.listdir(ust) if not x.startswith(".")]:
            os.rmdir(ust)
    except OSError:
        pass
    return {"ok": True, "boyut": boyut}


def seri_sil(seri: str) -> dict:
    """İndirilmiş serinin TÜM bölümlerini siler (hangi kökte olursa olsun)."""
    hedef = next((s for s in kutuphane() if s["seri"] == seri), None)
    yol = (hedef or {}).get("yol") or os.path.join(hedef_dizin(), guvenli_ad(seri))
    if not os.path.exists(yol):
        return {"hata": "Bulunamadı"}
    boyut = _boyut(yol)
    bolum = len((hedef or {}).get("bolumler") or [])
    _sil(yol)
    return {"ok": True, "boyut": boyut, "bolum": bolum}


def klasor_bolumleri(kok: str | None = None) -> list:
    """İndirme köklerinde durup kütüphanede görünmeyen klasörler (kalıntılar)."""
    if kok is None:
        out = []
        for k in hedef_kokleri():
            out.extend(klasor_bolumleri(k))
        return out
    if not os.path.isdir(kok):
        return []
    bilinen = {os.path.normcase(s["yol"]) for s in kutuphane(kok)}
    out = []
    for ad in sorted(os.listdir(kok)):
        yol = os.path.join(kok, ad)
        if not os.path.isdir(yol) or ad.startswith("."):
            continue
        if os.path.normcase(yol) in bilinen:
            continue
        try:
            dosya = len([x for x in os.listdir(yol) if not x.startswith(".")])
        except OSError:
            dosya = 0
        out.append({"seri": ad, "yol": yol, "kok": kok,
                    "boyut": _boyut(yol), "dosya": dosya})
    return out


def klasor_sil(yol: str) -> dict:
    """Yalnızca bir indirme kökünün ALTINDAKİ bir klasörü siler."""
    hedef = os.path.realpath(yol)
    # kökler: ana hedef, ek kökler ve onların alt klasörleri
    izinli = [os.path.realpath(k) for k in hedef_kokleri()]
    for y in (ayar_oku().get("ek_kokler") or []):
        if os.path.isdir(str(y)):
            izinli.append(os.path.realpath(str(y)))
    if not any(hedef != k and hedef.startswith(k + os.sep) for k in izinli):
        return {"hata": "Klasör indirme dizininin içinde değil"}
    if not os.path.isdir(hedef):
        return {"hata": "Bulunamadı"}
    boyut = _boyut(hedef)
    _sil(hedef)
    return {"ok": True, "boyut": boyut}


# ---------------------------------------------------------------- önbellek (kapak/arama)
_ONBELLEK: dict[str, bytes] = {}
_ONBELLEK_SIRA: list[str] = []
ONBELLEK_ADET = 600


def onbellek_koy(anahtar: str, veri: bytes):
    if not veri:
        return
    _ONBELLEK[anahtar] = veri
    _ONBELLEK_SIRA.append(anahtar)
    while len(_ONBELLEK_SIRA) > ONBELLEK_ADET:
        eski = _ONBELLEK_SIRA.pop(0)
        _ONBELLEK.pop(eski, None)


def onbellek_al(anahtar: str):
    return _ONBELLEK.get(anahtar)


def gorsel_getir(url: str) -> tuple[bytes | None, str]:
    """Uzak görseli önbellekle getirir; içerik tipini uzantıdan tahmin eder."""
    if not url or not url.startswith("http"):
        return None, "image/jpeg"
    anahtar = hashlib.sha1(url.encode()).hexdigest()
    v = onbellek_al(anahtar)
    if v:
        return v, _tip(url)
    v = http(url, ikili=True, deneme=2, timeout=30)
    if v:
        onbellek_koy(anahtar, v)
    return v, _tip(url)


def _tip(url: str) -> str:
    u = url.split("?")[0].lower()
    for ext, tip in ((".webp", "image/webp"), (".png", "image/png"),
                     (".gif", "image/gif"), (".avif", "image/avif")):
        if u.endswith(ext):
            return tip
    return "image/jpeg"


def cevrimici_bolum(slug: str, no: int) -> dict:
    urls = sayfalar(slug, no)
    q = lambda k, v: urllib.parse.quote(str(v), safe="")
    return {"slug": slug, "bolum": int(no), "sayfa": len(urls),
            "liste": [f"cevrimici/sayfa?slug={q('s', slug)}&no={int(no)}&i={i}"
                      for i in range(len(urls))]}


_SAYFA_ONBELLEK: dict[tuple, tuple[float, list]] = {}


def _sayfa_url_listesi(slug: str, no: int) -> list:
    k = (slug, int(no))
    simdi = time.time()
    v = _SAYFA_ONBELLEK.get(k)
    if v and simdi - v[0] < 900:
        return v[1]
    urls = sayfalar(slug, no)
    _SAYFA_ONBELLEK[k] = (simdi, urls)
    if len(_SAYFA_ONBELLEK) > 80:
        for eski in sorted(_SAYFA_ONBELLEK, key=lambda x: _SAYFA_ONBELLEK[x][0])[:40]:
            _SAYFA_ONBELLEK.pop(eski, None)
    return urls


def cevrimici_sayfa(slug: str, no: int, i: int):
    urls = _sayfa_url_listesi(slug, no)
    i = int(i)
    if 0 <= i < len(urls):
        return http(urls[i], ikili=True, deneme=2, timeout=40)
    return None


# ---------------------------------------------------------------- okuma durumu
OKUMA_DOSYA = os.path.join(veri_dizini(), ".manga_arsiv_okuma.json")
OKUMA_KILIT = threading.RLock()   # log() da kilit alır: dış çağrılar kilitliyken log yazabilmeli


def _okuma_oku() -> dict:
    try:
        with open(OKUMA_DOSYA, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"konum": {}, "yerimleri": [], "gecmis": []}


def _okuma_yaz(d: dict):
    with OKUMA_KILIT:
        try:
            with open(OKUMA_DOSYA, "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False, indent=1)
        except OSError:
            pass


def konum_yaz(anahtar: str, i: int, sayfa: int = 0, toplam: int = 0):
    d = _okuma_oku()
    d.setdefault("konum", {})[anahtar] = {"i": int(i), "sayfa": int(sayfa),
                                          "toplam": int(toplam), "t": time.time()}
    # en fazla 300 kayıt
    k = d["konum"]
    if len(k) > 300:
        for eski in sorted(k, key=lambda x: k[x].get("t", 0))[:100]:
            k.pop(eski, None)
    _okuma_yaz(d)
    return {"ok": True}


def konum_oku(anahtar: str) -> dict:
    return (_okuma_oku().get("konum") or {}).get(anahtar) or {}


def yerimi_ekle(seri: str, bolum: str, i: int, not_: str = "", slug: str = "",
                no: int = 0, cevrimici: bool = False) -> dict:
    d = _okuma_oku()
    ym = [x for x in d.get("yerimleri", [])
          if not (x["seri"] == seri and x["bolum"] == bolum and x["i"] == int(i))]
    ym.insert(0, {"seri": seri, "bolum": bolum, "i": int(i), "not": not_, "slug": slug,
                  "no": int(no or 0), "cevrimici": bool(cevrimici), "t": time.time()})
    d["yerimleri"] = ym[:200]
    _okuma_yaz(d)
    return {"ok": True, "yerimleri": d["yerimleri"]}


def konum_bolum_yaz(anahtar: str, bolum: str) -> dict:
    """Okuma konumuna bölüm adını ekler (aynı anahtar karışmasın)."""
    d = _okuma_oku()
    k = (d.get("konum") or {}).get(anahtar)
    if isinstance(k, dict):
        k["bolum"] = bolum
        _okuma_yaz(d)
    return {"ok": True}


def yerimi_sil(seri: str, bolum: str, i: int) -> dict:
    d = _okuma_oku()
    d["yerimleri"] = [x for x in d.get("yerimleri", [])
                      if not (x["seri"] == seri and x["bolum"] == bolum and x["i"] == int(i))]
    _okuma_yaz(d)
    return {"ok": True, "yerimleri": d["yerimleri"]}


def gecmis_yaz(seri: str, bolum: str, tur: str = "", cevrimici: bool = False,
               slug: str = "", no: int = 0):
    d = _okuma_oku()
    g = [x for x in d.get("gecmis", []) if not (x["seri"] == seri and x["bolum"] == bolum)]
    g.insert(0, {"seri": seri, "bolum": bolum, "tur": tur, "cevrimici": cevrimici,
                 "slug": slug, "no": no, "t": time.time()})
    d["gecmis"] = g[:60]
    _okuma_yaz(d)
    return {"ok": True}


def gecmis() -> dict:
    d = _okuma_oku()
    return {"gecmis": d.get("gecmis", []), "yerimleri": d.get("yerimleri", []),
            "konum": d.get("konum", {})}


# ---------------------------------------------------------------- güncelleme
def _surum_parcala(v: str) -> tuple:
    v = str(v or "").strip().lstrip("vV")
    sayilar = []
    for parca in v.replace("-", ".").split("."):
        rakam = "".join(c for c in parca if c.isdigit())
        sayilar.append(int(rakam) if rakam else 0)
        if len(sayilar) >= 4:
            break
    while len(sayilar) < 3:
        sayilar.append(0)
    return tuple(sayilar)


# ---------------------------------------------------------------- APK güncelleme
def apk_guncelleme_dizini() -> str:
    """İndirilen yeni APK'nın yazılacağı klasör (her zaman yazılabilir)."""
    yol = os.path.join(veri_dizini(), "guncelleme")
    try:
        os.makedirs(yol, exist_ok=True)
    except (OSError, ValueError):
        yol = veri_dizini()
    return yol


def _pyc_surum(metin: str) -> str:
    """Derlenmiş .pyc metninden sürüm numarasını okur.

    Motorun kendi dosyasında sürüm biçimli dize sabiti tek tanedir: SURUM değeri.
    Kod nesnesi başlığındaki (16 bayt) marshal verisi okunup bu dize alınır.
    """
    if len(metin) < 20:
        return ""
    try:
        import marshal
        kod = marshal.loads(metin[16:].encode("latin-1"))
    except Exception:  # noqa: BLE001
        return ""
    surum_kalibi = re.compile(r"^[0-9]+\.[0-9]+(?:\.[0-9]+)?$")
    adaylar = [c for c in (getattr(kod, "co_consts", ()) or ())
               if isinstance(c, str) and surum_kalibi.match(c)]
    return adaylar[0] if len(adaylar) == 1 else ""


def _apk_surum_oku(yol: str) -> str:
    """İndirilen APK içindeki SURUM değerini okur (bulunamazsa '').

    python-for-android APK'larında kod derlenmiş halde `assets/private.tar` içinde
    durur; hem düz .py hem .pyc aranır.
    """
    def _bul(metin: str) -> str:
        return _pyc_surum(metin)

    try:
        with zipfile.ZipFile(yol) as z:
            adlar = z.namelist()
            for ad in ("main.py", "motor.py", "assets/main.py", "assets/motor.py"):
                if ad in adlar:
                    v = _bul(z.read(ad).decode("utf-8", "ignore"))
                    if v:
                        return v
            if "assets/private.tar" in adlar:
                import tarfile
                with tarfile.open(fileobj=io.BytesIO(z.read("assets/private.tar"))) as t:
                    for uye in t.getmembers():
                        if not uye.name.endswith(("motor.py", "main.py", "motor.pyc",
                                                  "main.pyc")):
                            continue
                        akis = t.extractfile(uye)
                        if not akis:
                            continue
                        ham = akis.read()
                        metin = ham.decode("latin-1", "ignore")
                        v = _bul(metin)
                        if v:
                            return v
    except Exception:  # noqa: BLE001
        pass
    return ""


def _sha256_dosya(yol: str) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def indirilenler_dizini() -> str:
    """APK'nın yazılacağı yer: İndirilenler (Android'in tanıdığı ortak klasör)."""
    for aday in (INDIRILENLER, "/sdcard/Download", "/storage/emulated/0/Downloads"):
        try:
            os.makedirs(aday, exist_ok=True)
            if os.access(aday, os.W_OK):
                return aday
        except (OSError, ValueError):
            continue
    return apk_guncelleme_dizini()      # son çare: uygulamanın kendi klasörü


def apk_indir(url: str, ilerleme=None, beklenen_sha256: str = "") -> dict:
    """APK'yı İndirilenler klasörüne indirir, sha256 ile doğrular.

    7.6: uygulamanın gizli klasörü yerine ortak İndirilenler klasörü kullanılıyor
    — Android oradaki dosyaları kendi tanır, kurulum için FileProvider gerekmez.
    """
    if not url:
        return {"hata": "APK adresi yok."}
    klasor = indirilenler_dizini()
    hedef = os.path.join(klasor, "MangaArsiv-guncelleme.apk")
    gecici = hedef + ".part"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with _OPENER.open(req, timeout=90) as r, open(gecici, "wb") as f:
            toplam = int(r.headers.get("Content-Length") or 0)
            inen = 0
            while True:
                parca = r.read(65536)
                if not parca:
                    break
                f.write(parca)
                inen += len(parca)
                if ilerleme:
                    ilerleme(inen, toplam)
        if os.path.getsize(gecici) < 1024 * 1024:
            raise OSError("dosya çok küçük (indirme yarıda kaldı)")
        if not zipfile.is_zipfile(gecici):
            raise OSError("indirilen dosya APK değil")
        if "AndroidManifest.xml" not in zipfile.ZipFile(gecici).namelist():
            raise OSError("indirilen dosya geçerli bir APK değil")
        if beklenen_sha256:
            ozet = _sha256_dosya(gecici)
            if ozet.lower() != str(beklenen_sha256).lower():
                raise OSError("parmak izi tutmadı (dosya bozuk ya da yanlış)")
        os.replace(gecici, hedef)
    except Exception as e:  # noqa: BLE001
        try:
            os.remove(gecici)
        except OSError:
            pass
        return {"hata": f"İndirilemedi: {e}"}
    return {"yol": hedef, "surum": _apk_surum_oku(hedef), "sha256": _sha256_dosya(hedef),
            "klasor": klasor}


def _media_uri(yol: str):
    """İndirilenler klasöründeki dosyanın MediaStore adresi (Android 10+).

    MediaStore dosyayı kendi tanıdığı için kurulum niyetine izin verilebilir;
    FileProvider kaydı gerekmez. Bulunamazsa None.
    """
    from jnius import autoclass
    MediaStore = autoclass("android.provider.MediaStore")
    MediaColumns = autoclass("android.provider.MediaStore$MediaColumns")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    etkinlik = PythonActivity.mActivity
    cozucu = etkinlik.getContentResolver()
    adres = MediaStore.Downloads.EXTERNAL_CONTENT_URI
    sutun = MediaColumns.DISPLAY_NAME
    imlec = cozucu.query(adres, [sutun, "_id"], None, None, None)
    if imlec is None:
        return None
    ad = os.path.basename(yol)
    try:
        while imlec.moveToNext():
            if imlec.getString(0) == ad:
                kimlik = imlec.getLong(1)
                return autoclass("android.content.ContentUris").withAppendedId(adres, kimlik)
    finally:
        imlec.close()
    return None


def _indirme_izni_var() -> bool:
    """Uygulama 'bilinmeyen kaynaklardan kurulum'a izinli mi? (Android 8+)"""
    try:
        from jnius import autoclass
        Build = autoclass("android.os.Build$VERSION")
        if Build.SDK_INT < 26:
            return True
        PaketYoneticisi = autoclass("android.content.pm.PackageManager")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        return bool(PythonActivity.mActivity.getPackageManager().canRequestPackageInstalls())
    except Exception:  # noqa: BLE001
        return True


def kurulum_izni_ac() -> bool:
    """'Bilinmeyen uygulamalara izin ver' ekranını açar (yalnızca bu uygulama için)."""
    try:
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        Settings = autoclass("android.provider.Settings")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        etkinlik = PythonActivity.mActivity
        niyet = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                       Uri.parse("package:" + PAKET))
        niyet.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        etkinlik.startActivity(niyet)
        return True
    except Exception:  # noqa: BLE001
        return False


def _imza_uyumlu(yol: str) -> bool:
    """İndirilen APK'nın imzası kurulu uygulamayla aynı mı? (Android 9+)

    Aynı değilse Android güncellemeyi reddeder; bunu önceden haber vermek için.
    Bilinemiyorsa True (eski Android'lerde karşılaştırma yok).
    """
    try:
        from jnius import autoclass
        Build = autoclass("android.os.Build$VERSION")
        if Build.SDK_INT < 28:
            return True
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        etkinlik = PythonActivity.mActivity
        pm = etkinlik.getPackageManager()
        # 1) kurulu uygulamanın imzası
        PaketYoneticisi = autoclass("android.content.pm.PackageManager")
        bilgi = pm.getPackageInfo(PAKET, PaketYoneticisi.GET_SIGNING_CERTIFICATES)
        imza = bilgi.signingInfo
        if imza is None:
            return True
        mevcut = imza.getApkContentsSigners()
        # 2) dosyadaki APK'nın imzası
        PaketYoneticisi2 = autoclass("android.content.pm.PackageManager")
        bayrak = PaketYoneticisi2.GET_SIGNING_CERTIFICATES
        yeni = pm.getPackageArchiveInfo(yol, bayrak)
        if yeni is None or yeni.signingInfo is None:
            return True
        gelen = yeni.signingInfo.getApkContentsSigners()
        if not mevcut or not gelen:
            return True
        import hashlib
        a = hashlib.sha256(bytes(mevcut[0].toByteArray())).hexdigest()
        b = hashlib.sha256(bytes(gelen[0].toByteArray())).hexdigest()
        return a == b
    except Exception:  # noqa: BLE001
        return True


def apk_kur(yol: str) -> dict:
    """Android'e 'bu APK'yı kur' niyetini gönderir. Sistem onay penceresi açılır.

    7.6: FileProvider'a hiç gerek yok. Dosya İndirilenler klasöründe olduğu için
    önce MediaStore adresi, olmazsa content:// / file:// sırayla denenir.
    """
    if not os.path.exists(yol):
        return {"hata": "APK bulunamadı."}
    if not android_mi():
        return {"hata": "Kurulum yalnızca telefonda yapılabilir.", "dosya": yol}
    if not _indirme_izni_var():
        # Android 8+: bu uygulamaya kurulum izni verilmemiş
        if kurulum_izni_ac():
            return {"izin": True,
                    "hata": "Önce açılan ekranda 'Bu kaynağa izin ver'i aç, sonra "
                            "Güncellemeyi tekrar dene."}
        return {"hata": "Kurulum izni yok. Ayarlar → Bilinmeyen uygulamalar → "
                        "Manga Arşiv'i izinli yap."}
    # 7.7: imza çakışması → Android "paket çakıştı" der, kurmaz. Önceden söyle.
    if not _imza_uyumlu(yol):
        return {"cakisma": True,
                "hata": "Bu APK farklı bir imzayla üretilmiş. Android eski sürümün "
                        "üzerine kuramaz: önce uygulamayı kaldır, sonra bu dosyayı kur "
                        "(indirilen bölümler ve okuma kaydı silinir)."}
    denemeler = []

    def _dene(uri, etiket):
        from jnius import autoclass
        Intent = autoclass("android.content.Intent")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        etkinlik = PythonActivity.mActivity
        niyet = Intent(Intent.ACTION_VIEW)
        niyet.setDataAndType(uri, "application/vnd.android.package-archive")
        niyet.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        niyet.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        etkinlik.startActivity(niyet)
        return {"ok": True, "yol": etiket}

    # 1) MediaStore (Android'in kendi kaydı)
    try:
        uri = _media_uri(yol)
        if uri is not None:
            return _dene(uri, "media")
        denemeler.append("media: kayıt bulunamadı")
    except Exception as e:  # noqa: BLE001
        denemeler.append(f"media: {e}")
    # 2) Dosyadan content://
    try:
        from jnius import autoclass
        File = autoclass("java.io.File")
        FileProvider = autoclass("androidx.core.content.FileProvider")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        uri = FileProvider.getUriForFile(PythonActivity.mActivity,
                                         PAKET + ".fileprovider", File(yol))
        return _dene(uri, "fileprovider")
    except Exception as e:  # noqa: BLE001
        denemeler.append(f"fileprovider: {e}")
    # 3) file:// (eski Android'lerde çalışır)
    try:
        from jnius import autoclass
        Uri = autoclass("android.net.Uri")
        File = autoclass("java.io.File")
        return _dene(Uri.fromFile(File(yol)), "file")
    except Exception as e:  # noqa: BLE001
        denemeler.append(f"file: {e}")
    return {"hata": "Kurucu açılamadı. Dosya: " + yol + " (" + "; ".join(denemeler)[:160] + ")",
            "dosya": yol}


def apk_kur_zorla(yol: str) -> dict:
    """İmza kontrolünü atlayıp kurulum ekranını açar (kullanıcı onaylarsa)."""
    global _imza_uyumlu
    eski = _imza_uyumlu
    _imza_uyumlu = lambda _y: True
    try:
        return apk_kur(yol)
    finally:
        _imza_uyumlu = eski


def _surum_json() -> dict:
    """Yayındaki surum.json: {surum, kod, sha256, notlar, apk}. Yoksa {}."""
    for adres in (GUNCELLEME_SURUM_ADRESI,):
        try:
            ham = http(adres, deneme=1, timeout=20)
            if ham and ham.strip().startswith("{"):
                d = json.loads(ham)
                if isinstance(d, dict) and d.get("surum"):
                    return d
        except Exception:  # noqa: BLE001
            continue
    return {}


def guncelleme_kontrol() -> dict:
    """Yayındaki sürümü okur; yeniyse APK adresini, sha256'yı ve notları döndürür.

    7.6: önce surum.json (API kotası yok), olmazsa GitHub API'si denenir.
    """
    d = _surum_json()
    if d:
        etiket = str(d.get("surum") or "")
        apk = d.get("apk") or GUNCELLEME_ADRESI
        if not str(apk).startswith("http"):
            apk = GUNCELLEME_ADRESI
        return {"guncelleme": _surum_parcala(etiket) > _surum_parcala(SURUM), "hata": "",
                "mevcut": SURUM, "etiket": etiket, "apk": apk,
                "sha256": d.get("sha256") or "", "sayfa": "",
                "surum_json": True,
                "notlar": (d.get("notlar") or "")[:2000]}
    # --- yedek yol: GitHub API
    gh = {**(VARSAYILAN_AYAR.get("github") or {}), **(ayar_oku().get("github") or {})}
    sahip = gh.get("owner") or ""
    depo = gh.get("repo") or ""
    if not sahip or not depo:
        return {"guncelleme": False, "hata": "Güncelleme deposu ayarlı değil."}
    ham = http(f"https://api.github.com/repos/{sahip}/{depo}/releases/latest",
               deneme=2, timeout=20, ek_baslik={"Accept": "application/vnd.github+json"})
    if not ham:
        return {"guncelleme": False,
                "hata": "Yayın bilgisi alınamadı (surum.json da yok)."}
    try:
        v = json.loads(ham)
    except ValueError:
        return {"guncelleme": False, "hata": "GitHub yanıtı okunamadı."}
    etiket = v.get("tag_name") or ""
    apk = next((a.get("browser_download_url") for a in v.get("assets", [])
                if (a.get("name") or "").lower().endswith(".apk")), "")
    return {"guncelleme": _surum_parcala(etiket) > _surum_parcala(SURUM), "hata": "",
            "mevcut": SURUM, "etiket": etiket, "apk": apk, "sha256": "",
            "sayfa": v.get("html_url") or "", "notlar": (v.get("body") or "")[:2000]}


# ---------------------------------------------------------------- kendini denetle
if __name__ == "__main__":
    import sys
    print(f"{APP_ADI} v{SURUM} · çekirdek hazır · hedef: {hedef_dizin()}")
    if len(sys.argv) > 1:
        q = " ".join(sys.argv[1:])
        for s in ara(q)[:10]:
            print(" -", s["slug"], "|", s["ad"])

# ---------------------------------------------------------------- 7.8: boyut tahmini
BOYUT_ORNEK = 3          # bölüm başına kaç sayfa ölçülür
BOYUT_SAYFA = 2          # ölçümde bölüm başına kaç sayfa indirilir
_ORNEK_ONBELLEK: dict = {}
_ORNEK_KILIT = threading.Lock()


def _boyut_ornegi(slug: str) -> float:
    """Son 3 bölümün ilk 2 sayfasını indirip ortalama sayfa boyutunu bulur (bayt).

    Sonuç bellekte tutulur; aynı seri için ikinci kez indirilmez.
    """
    anahtar = slug
    with _ORNEK_KILIT:
        v = _ORNEK_ONBELLEK.get(anahtar)
    if v:
        return v
    numaralar = sorted(_BOLUM_ONBELLEK.get(slug, {}).get("liste") or [])
    if not numaralar:
        try:
            numaralar = sorted(bolumler(slug, taze=False).get("bolumler") or [])
        except Exception:  # noqa: BLE001
            numaralar = []
    adaylar = numaralar[-BOYUT_ORNEK:] or [1]
    boyutlar = []

    def olc(no):
        try:
            urls = sayfalar(slug, int(no))[:BOYUT_SAYFA]
        except Exception:  # noqa: BLE001
            return []
        out = []
        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": UA,
                                                         "Referer": BASE + "/"})
                with _OPENER.open(req, timeout=15) as r:
                    n = int(r.headers.get("Content-Length") or 0)
                    if not n:
                        n = len(r.read())
                if n > 2048:
                    out.append(n)
            except Exception:  # noqa: BLE001
                continue
        return out

    with ThreadPoolExecutor(max_workers=3) as havuz:
        for sonuc in havuz.map(olc, adaylar):
            boyutlar.extend(sonuc)
    if not boyutlar:
        return 0.0
    ortalama = sum(boyutlar) / float(len(boyutlar))
    with _ORNEK_KILIT:
        _ORNEK_ONBELLEK[anahtar] = ortalama
    return ortalama


def tahmini_boyut(slug: str, bolumler_: list, ilerleme=None) -> dict:
    """Seçilen bölümlerin yaklaşık indirme boyutu (bayt).

    Ölçüm: son birkaç bölümün ilk sayfaları indirilip ortalama sayfa boyutu
    bulunur, sayfa sayısıyla çarpılır. Kesin değil, "yaklaşık" olarak sunulur.
    """
    sayfa_ortalama = 22          # site ortalaması: bölüm başına ~22 sayfa
    if ilerleme:
        ilerleme("Boyut hesaplanıyor…")
    try:
        ortalama_bayt = _boyut_ornegi(slug)
    except Exception:  # noqa: BLE001
        ortalama_bayt = 0.0
    if ilerleme:
        ilerleme("Boyut hesaplanıyor…")
    # bir bölümün sayfa sayısını öğren (bilinen ilk bölümden)
    try:
        aday = sorted(bolumler_)[0] if bolumler_ else 1
        sayfa_ortalama = len(sayfalar(slug, int(aday))) or sayfa_ortalama
    except Exception:  # noqa: BLE001
        pass
    if not ortalama_bayt:
        # ölçüm yapılamadı: tipik webtoon sayfası ~350 KB
        ortalama_bayt = 350 * 1024
    return {"bolum": len(bolumler_), "sayfa": sayfa_ortalama,
            "sayfa_bayt": ortalama_bayt,
            "bayt": int(ortalama_bayt * sayfa_ortalama * len(bolumler_)),
            "olculdu": bool(_ORNEK_ONBELLEK.get(slug))}


def boyut_metni(n: float) -> str:
    """1.2 GB / 345 MB gibi okunur boyut."""
    n = float(n or 0)
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.1f} GB".replace(".", ",")
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.0f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


def _galeri_bildir(yollar):
    """İndirilen sayfaları telefonun galerisine/medya tarayıcısına tanıtır."""
    try:
        from jnius import autoclass
        MediaScannerConnection = autoclass("android.media.MediaScannerConnection")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        if not yollar:
            return
        MediaScannerConnection.scanFile(PythonActivity.mActivity,
                                        list(yollar), ["image/webp", "image/jpeg"], None)
    except Exception:  # noqa: BLE001
        pass
