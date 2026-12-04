"""Masaüstü duman testi: uygulamayı başlatır, her ekranı açar, kapatır.

Kullanım:  python testler/_duman.py
Başarı: son satır "DUMAN OK".
"""
from __future__ import annotations

import os
import sys
import traceback

os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("KIVY_LOG_MODE", "PYTHON")
os.environ["MANGA_TEST"] = "1"
os.environ["MANGA_VERI"] = os.path.join(os.path.dirname(__file__), "_testveri")

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from kivy.config import Config  # noqa: E402

Config.set("graphics", "width", "412")
Config.set("graphics", "height", "880")
Config.set("input", "mouse", "mouse,disable_multitouch")
Config.set("kivy", "exit_on_escape", "0")

from kivy.clock import Clock  # noqa: E402

import main as uygulama_modulu  # noqa: E402

HATALAR: list[str] = []


def adim(app, ad: str, islev):
    try:
        islev(app)
        print(f"  ok  {ad}")
    except Exception as e:  # noqa: BLE001
        HATALAR.append(f"{ad}: {type(e).__name__}: {e}")
        print(f"  HATA {ad}: {type(e).__name__}: {e}")
        traceback.print_exc(limit=3)


def kosum(app):
    print("— ekranlar —")
    for sekme in ("kesfet", "kutuphane", "indirilenler", "gecmis", "ayarlar"):
        adim(app, f"sekme:{sekme}", lambda a, s=sekme: a.sekme_sec(s))
    adim(app, "arama aç", lambda a: a.arama_ac())
    adim(app, "arama yaz", lambda a: a._ekranlar["arama"]._metin_degisti("one punch"))
    adim(app, "listeler", lambda a: a.gezinme.ac("listeler", {}, sekme="kesfet"))
    adim(app, "seri aç", lambda a: a.seri_ac("one-punch-man"))
    adim(app, "geri: seri→kesfet", lambda a: a.geri())
    adim(app, "kilit kur", lambda a: a.kilit_ayarla(None))
    print("— durum —")
    adim(app, "durum kaydet", lambda a: a._hepsini_kaydet())
    adim(app, "bildirim", lambda a: a.bildir("test"))
    adim(app, "menü", lambda a: a.seri_hizli_menu({"slug": "one-punch-man",
                                                   "ad": "One Punch Man"}))
    adim(app, "menü kapat", lambda a: a.geri())
    print("DUMAN", "HATALI" if HATALAR else "OK")
    for h in HATALAR:
        print("   !", h)
    Clock.schedule_once(lambda dt: app.stop(), 0.3)


def baslat():
    app = uygulama_modulu.MangaApp()
    Clock.schedule_once(lambda dt: kosum(app), 3.0)
    app.run()


if __name__ == "__main__":
    baslat()
