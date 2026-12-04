"""Android'e özgü köprüler (pyjnius / plyer) — hepsi korumalı, sessizce düşer.

Masaüstünde (Windows/Linux) her fonksiyon güvenli bir "yapılmadı" değeri
döndürür; böylece aynı kod hem APK'da hem masaüstü testlerinde çalışır.

Kullanılan Android API'leri:
* `FLAG_KEEP_SCREEN_ON` (ekranı açık tutma)
* `WindowManager.LayoutParams.screenBrightness` (pencere parlaklığı)
* `WindowInsetsController` / immersive sticky (tam ekran, çentik güvenli alan)
* `Activity.RECENT_TASKS` gizleme: `setRecentsScreenshotEnabled(False)` (API 33+)
  ve FLAG_SECURE (isteğe bağlı, son uygulamalar ekranında içerik gizleme)
* Toast / bildirim için plyer
"""
from __future__ import annotations

import os

from cekirdek import depo, gunluk

_ACT = None
_denendi = False


def android_mi() -> bool:
    return depo.android_mi()


def aktivite():
    global _ACT, _denendi
    if _ACT is not None:
        return _ACT
    if _denendi or not android_mi():
        return None
    _denendi = True
    try:
        from android import mActivity  # type: ignore
        _ACT = mActivity
    except Exception:  # noqa: BLE001
        try:
            from jnius import autoclass  # type: ignore
            from android.config import ACTIVITY_CLASS_NAME, ACTIVITY_CLASS_NAMES  # noqa: F401
            _ACT = None
        except Exception:  # noqa: BLE001
            _ACT = None
    return _ACT


def _pencere():
    try:
        act = aktivite()
        if act is None:
            return None
        return act.getWindow()
    except Exception:  # noqa: BLE001
        return None


def sdk_surumu() -> int:
    try:
        from jnius import autoclass  # type: ignore
        return int(autoclass("android.os.Build$VERSION").SDK_INT)
    except Exception:  # noqa: BLE001
        return 0


# ------------------------------------------------------------------ ekran
def ekran_acik(tut: bool = True) -> bool:
    w = _pencere()
    if w is None:
        return False
    try:
        from jnius import autoclass  # type: ignore
        LayoutParams = autoclass("android.view.WindowManager$LayoutParams")
        bayrak = LayoutParams.FLAG_KEEP_SCREEN_ON
        if tut:
            w.addFlags(bayrak)
        else:
            w.clearFlags(bayrak)
        return True
    except Exception:  # noqa: BLE001
        return False


def parlaklik(deger: float | None = None) -> float | None:
    """Pencere parlaklığı: 0.01–1.0. None verilirse sistem parlaklığına döner."""
    w = _pencere()
    if w is None:
        return None
    try:
        lp = w.getAttributes()
        lp.screenBrightness = -1.0 if deger is None else max(0.01, min(1.0, float(deger)))
        w.setAttributes(lp)
        return lp.screenBrightness
    except Exception:  # noqa: BLE001
        return None


def tam_ekran(acik: bool = True) -> bool:
    """Immersive sticky tam ekran (çentik/gezinme çubuğu gizlenir)."""
    w = _pencere()
    if w is None:
        return False
    try:
        from jnius import autoclass  # type: ignore
        if sdk_surumu() >= 30:
            w.setDecorFitsSystemWindows(False)
            gorunum = w.getDecorView()
            kontrol = gorunum.getWindowInsetsController()
            if kontrol is None:
                return False
            if acik:
                davranis = autoclass("android.view.WindowInsetsController").BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
                kontrol.setSystemBarsBehavior(davranis)
                kontrol.hide(autoclass("android.view.WindowInsets$Type").systemBars())
            else:
                kontrol.show(autoclass("android.view.WindowInsets$Type").systemBars())
            return True
        if acik:
            w.addFlags(autoclass("android.view.WindowManager$LayoutParams").FLAG_FULLSCREEN)
        else:
            w.clearFlags(autoclass("android.view.WindowManager$LayoutParams").FLAG_FULLSCREEN)
        return True
    except Exception:  # noqa: BLE001
        return False


def guvenli_alan() -> tuple[int, int, int, int]:
    """(sol, üst, sağ, alt) piksel — çentik ve gezinme çubuğu payı."""
    try:
        from jnius import autoclass  # type: ignore
        act = aktivite()
        if act is None:
            return (0, 0, 0, 0)
        pencere = act.getWindow()
        dekor = pencere.getDecorView()
        ek = autoclass("android.graphics.Insets")
        olcer = dekor.getRootWindowInsets()
        if olcer is None:
            return (0, 0, 0, 0)
        insets = olcer.getInsets(autoclass("android.view.WindowInsets$Type").systemBars()
                                 | autoclass("android.view.WindowInsets$Type").displayCutout())
        return (int(insets.left), int(insets.top), int(insets.right), int(insets.bottom))
    except Exception:  # noqa: BLE001
        return (0, 0, 0, 0)


def son_uygulama_gizle(gizle: bool = True) -> bool:
    """Son uygulamalar ekranında içeriği gizle (FLAG_SECURE)."""
    w = _pencere()
    if w is None:
        return False
    try:
        from jnius import autoclass  # type: ignore
        bayrak = autoclass("android.view.WindowManager$LayoutParams").FLAG_SECURE
        if gizle:
            w.addFlags(bayrak)
        else:
            w.clearFlags(bayrak)
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ bildirim
def bildirim(baslik: str, metin: str, *, id_: int = 1) -> bool:
    try:
        from plyer import notification  # type: ignore
        notification.notify(title=baslik, message=metin, app_name="Manga Arşiv",
                            timeout=6)
        return True
    except Exception:  # noqa: BLE001
        return False


def titret(sure_ms: int = 40) -> bool:
    try:
        from plyer import vibrator  # type: ignore
        vibrator.vibrate(sure_ms / 1000.0)
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ paylaş / dosya
def paylas(yol: str, mime: str = "*/*") -> bool:
    """Dosyayı Android paylaş menüsüyle dışarı ver (SAF gerekmez)."""
    try:
        from jnius import autoclass, cast  # type: ignore
        act = aktivite()
        if act is None:
            return False
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("androidx.core.content.FileProvider")
        File = autoclass("java.io.File")
        dosya = File(yol)
        paket = act.getPackageName()
        uri = Uri.getUriFor(act, dosya) if hasattr(Uri, "getUriFor") else None
        if uri is None:
            uri = autoclass("android.net.Uri").fromFile(dosya)
        niyet = Intent()
        niyet.setAction(Intent.ACTION_SEND)
        niyet.setType(mime)
        niyet.putExtra(Intent.EXTRA_STREAM, uri)
        niyet.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        act.startActivity(Intent.createChooser(niyet, cast("java.lang.CharSequence", "Paylaş")))
        return True
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("paylaş", e)
        return False


def dosya_sec(*, tipler=("application/zip", "application/octet-stream"), coklu: bool = False):
    """SAF dosya seçici. Sonuç asenkron gelir; `plyer.filechooser` kullanır."""
    try:
        from plyer import filechooser  # type: ignore
        if coklu:
            filechooser.open_file(multiple=True, filters=[("Arşiv", tipler)],
                                  on_selection=_secim)
        else:
            filechooser.open_file(multiple=False, filters=[("Arşiv", tipler)],
                                  on_selection=_secim)
        return True
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("dosya seçici", e)
        return False


_secim_cb = None


def _secim(sonuc):
    if _secim_cb:
        try:
            _secim_cb(sonuc or [])
        except Exception:  # noqa: BLE001
            gunluk.hata("dosya seçim geri çağrısı", istisna=True)


def secim_geri_cagrisi(cb):
    global _secim_cb
    _secim_cb = cb


def kaydet_penceresi(yol: str, mime: str = "application/zip") -> bool:
    """Dosyayı kullanıcının seçtiği yere kaydet (SAF ACTION_CREATE_DOCUMENT)."""
    try:
        from jnius import autoclass  # type: ignore
        act = aktivite()
        if act is None:
            return False
        Intent = autoclass("android.content.Intent")
        niyet = Intent(Intent.ACTION_CREATE_DOCUMENT)
        niyet.addCategory(Intent.CATEGORY_OPENABLE)
        niyet.setType(mime)
        niyet.putExtra(Intent.EXTRA_TITLE, os.path.basename(yol))
        act.startActivity(niyet)
        return True
    except Exception:  # noqa: BLE001
        return False


def toast(metin: str) -> bool:
    try:
        from android import mActivity  # type: ignore
        from jnius import autoclass, cast  # type: ignore
        Toast = autoclass("android.widget.Toast")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        t = Toast.makeText(cast("android.content.Context", PythonActivity.mActivity),
                           cast("java.lang.CharSequence", metin), Toast.LENGTH_SHORT)
        t.show()
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------------------------ servis
def on_plan_servis(baslat: bool = True, metin: str = "Bölümler indiriliyor") -> bool:
    """İndirme sürerken uygulama kapansa da çalışsın diye ön plan servisi.

    Gerçek servis `servisler/indirme_servisi.py` (p4a service) ile tanımlanır;
    burada yalnızca kullanıcıya bilgi verilir ve servis başlatılır.
    """
    try:
        from jnius import autoclass  # type: ignore
        act = aktivite()
        if act is None:
            return False
        if not baslat:
            return True
        Intent = autoclass("android.content.Intent")
        niyet = Intent(act.getApplicationContext(),
                       autoclass("org.mangaarsiv.mangaarsiv.ServiceIndirme"))
        if sdk_surumu() >= 26:
            act.startForegroundService(niyet)
        else:
            act.startService(niyet)
        return True
    except Exception:  # noqa: BLE001
        return False
