"""Uygulama kilidi: PIN ve (varsa) parmak izi.

* PIN yalnızca cihazda, `kilit.json` içinde tuzlanmış (PBKDF2-SHA256) saklanır.
* Parmak izi pyjnius ile `BiometricPrompt` üzerinden denenir; kütüphane yoksa
  PIN'e düşer. Kilit ekranı ayrı bir katman olarak uygulamanın üstüne gelir.
* 5 hatalı denemeden sonra 30 sn bekleme.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import time

from cekirdek import android, ayar, depo, gunluk

DOSYA = "kilit.json"
TUR = 120_000
HATA_SINIRI = 5
BEKLEME = 30


def _oku() -> dict:
    return depo.json_oku(depo.alt(DOSYA), {}) or {}


def _yaz(d: dict):
    depo.json_yaz(depo.alt(DOSYA), d)


def _ozet(pin: str, tuz: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"),
                               bytes.fromhex(tuz), TUR).hex()


def var_mi() -> bool:
    d = _oku()
    return bool(d.get("tuz") and d.get("ozet"))


def pin_belirle(pin: str) -> bool:
    pin = (pin or "").strip()
    if len(pin) < 4 or not pin.isdigit():
        return False
    tuz = secrets.token_hex(16)
    _yaz({"tuz": tuz, "ozet": _ozet(pin, tuz), "zaman": time.time(),
          "hata": 0})
    ayar.yaz(kilit="pin")
    return True


def kaldir():
    try:
        os.remove(depo.alt(DOSYA))
    except OSError:
        pass
    ayar.yaz(kilit="kapali")


def kalan_bekleme() -> int:
    d = _oku()
    son = float(d.get("son_hata") or 0)
    if int(d.get("hata") or 0) < HATA_SINIRI:
        return 0
    return max(0, int(BEKLEME - (time.time() - son)))


def dogrula(pin: str) -> bool:
    d = _oku()
    if not d.get("tuz"):
        return False
    if kalan_bekleme() > 0:
        return False
    if _ozet((pin or "").strip(), d["tuz"]) == d.get("ozet"):
        d["hata"] = 0
        d.pop("son_hata", None)
        _yaz(d)
        return True
    d["hata"] = int(d.get("hata") or 0) + 1
    d["son_hata"] = time.time()
    _yaz(d)
    gunluk.uyari("kilit: hatalı pin", d["hata"])
    return False


def biyometri_var_mi() -> bool:
    if not android.android_mi():
        return False
    try:
        from jnius import autoclass  # type: ignore
        a = android.aktivite()
        if a is None:
            return False
        if android.sdk_surumu() >= 29:
            BiometricManager = autoclass(
                "android.hardware.biometrics.BiometricManager")
            yonetici = getattr(BiometricManager, "from")(a)
            return yonetici.canAuthenticate() == 0
        Context = autoclass("android.content.Context")
        fm = a.getSystemService(Context.FINGERPRINT_SERVICE)
        return fm is not None and bool(fm.isHardwareDetected())
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("biyometri denetimi", e)
        return False


def biyometri_iste(bitti=None) -> bool:
    """Parmak izi iste. `bitti(basarili: bool)` geri çağrısı.

    BiometricPrompt asenkron çalışır; burada yalnızca başlatılır. Başlatılamazsa
    `bitti(False)` çağrılır ve kilit ekranı PIN ister.
    """
    if not biyometri_var_mi():
        return False
    try:
        from jnius import PythonJavaClass, autoclass, java_method  # type: ignore

        class _Geri(PythonJavaClass):
            __javainterfaces__ = [
                "android/hardware/biometrics/BiometricPrompt$AuthenticationCallback"]
            __javacontext__ = "app"

            @java_method("(Landroid/hardware/biometrics/BiometricPrompt$AuthenticationResult;)V")
            def onAuthenticationSucceeded(self, sonuc):
                if bitti:
                    bitti(True)

            @java_method("()V")
            def onAuthenticationFailed(self):
                pass

            @java_method("(ILjava/lang/CharSequence;)V")
            def onAuthenticationError(self, kod, mesaj):
                if bitti:
                    bitti(False)

        etkinlik = android.aktivite()
        if etkinlik is None:
            return False
        Handler = autoclass("android.os.Handler")
        Looper = autoclass("android.os.Looper")
        Executor = autoclass("java.util.concurrent.Executor")
        Builder = autoclass("android.hardware.biometrics.BiometricPrompt$Builder")
        PromptInfo = autoclass(
            "android.hardware.biometrics.BiometricPrompt$PromptInfo$Builder")
        handler = Handler(Looper.getMainLooper())
        executor = Executor(handler)
        bilgi = (PromptInfo()
                 .setTitle("Manga Arşiv")
                 .setSubtitle("Kilidi açmak için parmak izi")
                 .setNegativeButtonText("PIN kullan")
                 .build())
        prompt = (Builder(etkinlik, executor, _Geri())
                  .setAllowedAuthenticators(0x00FF)
                  .build())
        prompt.authenticate(bilgi)
        return True
    except Exception as e:  # noqa: BLE001
        gunluk.uyari("biyometri başlatılamadı", e)
        if bitti:
            bitti(False)
        return False
