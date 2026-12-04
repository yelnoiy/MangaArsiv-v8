"""Veritabanı (SQLite): kütüphane, okuma konumları, geçmiş, indirmeler, yer imleri.

* Tek bağlantı + RLock; tüm işler arka planda çağrılır ama SQLite hızlıdır.
* WAL modu, `synchronous=NORMAL` (telefonda güç kesintisine yeterince dayanıklı).
* Şema sürümlenir (`PRAGMA user_version`), ileride göç kolay olsun.
* Yazma işlemleri kısa ve atomiktir; ağ işleri asla bu kilit altında yapılmaz.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time

from cekirdek import depo, gunluk

KILIT = threading.RLock()
_bag = None
SURUM = 3

SEMa = [
    """CREATE TABLE IF NOT EXISTS kutuphane (
        slug TEXT PRIMARY KEY,
        kaynak TEXT NOT NULL DEFAULT 'mangtto',
        ad TEXT NOT NULL,
        kapak TEXT,
        ozet TEXT,
        turler TEXT,
        durum TEXT,
        yil TEXT,
        kategori TEXT,
        favori INTEGER NOT NULL DEFAULT 0,
        etiketler TEXT,
        eklenme REAL NOT NULL,
        guncelleme REAL NOT NULL,
        son_bolum REAL,
        okunan_bolum REAL,
        yeni_bolum INTEGER NOT NULL DEFAULT 0,
        okunmamis INTEGER NOT NULL DEFAULT 0,
        bildirim INTEGER NOT NULL DEFAULT 1
    )""",
    """CREATE TABLE IF NOT EXISTS bolumler (
        kaynak TEXT NOT NULL,
        slug TEXT NOT NULL,
        no REAL NOT NULL,
        ad TEXT,
        fansub TEXT,
        tarih TEXT,
        sayfa INTEGER,
        gorulen REAL,
        PRIMARY KEY (kaynak, slug, no)
    )""",
    """CREATE TABLE IF NOT EXISTS konum (
        kaynak TEXT NOT NULL,
        slug TEXT NOT NULL,
        bolum REAL NOT NULL,
        sayfa INTEGER NOT NULL DEFAULT 0,
        toplam INTEGER NOT NULL DEFAULT 0,
        mod TEXT,
        guncelleme REAL NOT NULL,
        PRIMARY KEY (kaynak, slug, bolum)
    )""",
    """CREATE TABLE IF NOT EXISTS gecmis (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kaynak TEXT NOT NULL,
        slug TEXT NOT NULL,
        seri TEXT,
        bolum REAL,
        bolum_adi TEXT,
        sayfa INTEGER DEFAULT 0,
        toplam INTEGER DEFAULT 0,
        cevrimdisi INTEGER DEFAULT 0,
        zaman REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS indirme (
        id TEXT PRIMARY KEY,
        kaynak TEXT NOT NULL,
        slug TEXT NOT NULL,
        seri TEXT,
        bolum REAL NOT NULL,
        bolum_adi TEXT,
        durum TEXT NOT NULL,
        ilerleme REAL DEFAULT 0,
        sayfa INTEGER DEFAULT 0,
        sayfa_toplam INTEGER DEFAULT 0,
        boyut INTEGER DEFAULT 0,
        yol TEXT,
        hata TEXT,
        oncelik INTEGER DEFAULT 0,
        olusturma REAL NOT NULL,
        guncelleme REAL NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS yerimi (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kaynak TEXT NOT NULL,
        slug TEXT NOT NULL,
        bolum REAL NOT NULL,
        sayfa INTEGER NOT NULL,
        not_ TEXT,
        zaman REAL NOT NULL,
        UNIQUE(kaynak, slug, bolum, sayfa)
    )""",
    "CREATE INDEX IF NOT EXISTS ix_gecmis_zaman ON gecmis(zaman DESC)",
    "CREATE INDEX IF NOT EXISTS ix_indirme_durum ON indirme(durum)",
    "CREATE INDEX IF NOT EXISTS ix_bolum_slug ON bolumler(kaynak, slug, no)",
]


def yol() -> str:
    return os.path.join(depo.veri_dizin(), "mangaarsiv.db")


def bag() -> sqlite3.Connection:
    global _bag
    with KILIT:
        if _bag is None:
            depo.olustur(os.path.dirname(yol()))
            _bag = sqlite3.connect(yol(), check_same_thread=False, timeout=10)
            _bag.row_factory = sqlite3.Row
            try:
                _bag.execute("PRAGMA journal_mode=WAL")
                _bag.execute("PRAGMA synchronous=NORMAL")
                _bag.execute("PRAGMA foreign_keys=ON")
            except sqlite3.DatabaseError:
                pass
            _goc(_bag)
        return _bag


def _goc(b: sqlite3.Connection):
    surum = b.execute("PRAGMA user_version").fetchone()[0]
    for deyim in SEMa:
        b.execute(deyim)
    if surum < SURUM:
        b.execute(f"PRAGMA user_version={SURUM}")
    b.commit()


def calistir(sql: str, params=()) -> sqlite3.Cursor:
    with KILIT:
        try:
            b = bag()
            im = b.execute(sql, params)
            b.commit()
            return im
        except sqlite3.Error as e:
            gunluk.hata("db hatası", sql[:120], e, istisna=False)
            raise


def sorgu(sql: str, params=()) -> list[sqlite3.Row]:
    with KILIT:
        try:
            return bag().execute(sql, params).fetchall()
        except sqlite3.Error as e:
            gunluk.hata("db sorgu hatası", sql[:120], e, istisna=False)
            return []


def tek(sql: str, params=()):
    r = sorgu(sql, params)
    return r[0] if r else None


# ------------------------------------------------------------------ kütüphane
def kutuphane_ekle(seri: dict, kaynak: str = "mangtto") -> dict:
    simdi = time.time()
    slug = seri.get("slug") or ""
    if not slug:
        return {}
    mevcut = tek("SELECT * FROM kutuphane WHERE slug=? AND kaynak=?", (slug, kaynak))
    turler = seri.get("turler")
    turler = ",".join(turler) if isinstance(turler, (list, tuple)) else (turler or "")
    if mevcut:
        calistir("""UPDATE kutuphane SET ad=?, kapak=COALESCE(NULLIF(?,''),kapak),
                    ozet=COALESCE(NULLIF(?,''),ozet), turler=COALESCE(NULLIF(?,''),turler),
                    durum=COALESCE(NULLIF(?,''),durum), yil=COALESCE(NULLIF(?,''),yil),
                    guncelleme=? WHERE slug=? AND kaynak=?""",
                 (seri.get("ad") or mevcut["ad"], seri.get("kapak") or "",
                  seri.get("ozet") or "", turler, seri.get("durum") or "",
                  str(seri.get("yil") or ""), simdi, slug, kaynak))
    else:
        calistir("""INSERT INTO kutuphane(slug,kaynak,ad,kapak,ozet,turler,durum,yil,
                    kategori,favori,etiketler,eklenme,guncelleme)
                    VALUES(?,?,?,?,?,?,?,?,'',0,'',?,?)""",
                 (slug, kaynak, seri.get("ad") or slug, seri.get("kapak") or "",
                  seri.get("ozet") or "", turler, seri.get("durum") or "",
                  str(seri.get("yil") or ""), simdi, simdi))
    return kutuphane_al(slug, kaynak) or {}


def kutuphane_al(slug: str, kaynak: str = "mangtto") -> dict | None:
    r = tek("SELECT * FROM kutuphane WHERE slug=? AND kaynak=?", (slug, kaynak))
    return dict(r) if r else None


def kutuphane_sil(slug: str, kaynak: str = "mangtto"):
    calistir("DELETE FROM kutuphane WHERE slug=? AND kaynak=?", (slug, kaynak))


def kutuphane_liste(sirala: str = "guncelleme", kategori: str = "",
                    favori: bool | None = None, arama: str = "") -> list[dict]:
    siralar = {
        "guncelleme": "guncelleme DESC",
        "ad": "ad COLLATE NOCASE ASC",
        "eklenme": "eklenme DESC",
        "okunmamis": "okunmamis DESC, guncelleme DESC",
    }
    sql = "SELECT * FROM kutuphane WHERE 1=1"
    p = []
    if kategori:
        sql += " AND kategori=?"
        p.append(kategori)
    if favori is not None:
        sql += " AND favori=?"
        p.append(1 if favori else 0)
    if arama:
        sql += " AND (ad LIKE ? OR etiketler LIKE ?)"
        p += [f"%{arama}%", f"%{arama}%"]
    sql += " ORDER BY " + siralar.get(sirala, siralar["guncelleme"])
    return [dict(r) for r in sorgu(sql, p)]


def kutuphane_guncelle(slug: str, kaynak: str = "mangtto", **alanlar):
    izinli = {"kategori", "favori", "etiketler", "yeni_bolum", "okunmamis",
              "son_bolum", "okunan_bolum", "bildirim", "ad", "kapak"}
    parcalar, p = [], []
    for k, v in alanlar.items():
        if k in izinli:
            parcalar.append(f"{k}=?")
            p.append(v)
    if not parcalar:
        return
    parcalar.append("guncelleme=?")
    p.append(time.time())
    p += [slug, kaynak]
    calistir(f"UPDATE kutuphane SET {', '.join(parcalar)} WHERE slug=? AND kaynak=?", p)


def kutuphane_var_mi(slug: str, kaynak: str = "mangtto") -> bool:
    return tek("SELECT 1 FROM kutuphane WHERE slug=? AND kaynak=?", (slug, kaynak)) is not None


def kategoriler() -> list[str]:
    return [r[0] for r in sorgu(
        "SELECT DISTINCT kategori FROM kutuphane WHERE kategori<>'' ORDER BY kategori")]


def etiketler() -> list[str]:
    out = set()
    for r in sorgu("SELECT etiketler FROM kutuphane WHERE etiketler<>''"):
        for e in (r[0] or "").split(","):
            if e.strip():
                out.add(e.strip())
    return sorted(out)


# ------------------------------------------------------------------ bölümler
def bolumler_yaz(slug: str, bolumler: list[dict], kaynak: str = "mangtto"):
    with KILIT:
        b = bag()
        try:
            for c in bolumler:
                b.execute("""INSERT INTO bolumler(kaynak,slug,no,ad,fansub,tarih,sayfa)
                             VALUES(?,?,?,?,?,?,?)
                             ON CONFLICT(kaynak,slug,no) DO UPDATE SET
                             ad=excluded.ad, fansub=excluded.fansub,
                             tarih=excluded.tarih, sayfa=COALESCE(excluded.sayfa,sayfa)""",
                          (kaynak, slug, float(c.get("no") or 0), c.get("ad") or "",
                           c.get("fansub") or "", c.get("tarih") or "",
                           c.get("sayfa")))
            b.commit()
        except sqlite3.Error as e:
            gunluk.hata("bölüm yazma", slug, e, istisna=False)


def bolumler_al(slug: str, kaynak: str = "mangtto") -> list[dict]:
    return [dict(r) for r in sorgu(
        "SELECT * FROM bolumler WHERE slug=? AND kaynak=? ORDER BY no DESC", (slug, kaynak))]


def gorulen_yaz(slug: str, no: float, kaynak: str = "mangtto"):
    calistir("UPDATE bolumler SET gorulen=? WHERE kaynak=? AND slug=? AND no=?",
             (time.time(), kaynak, slug, float(no)))


# ------------------------------------------------------------------ konum
def konum_yaz(slug: str, bolum: float, sayfa: int, toplam: int = 0,
              mod: str = "", kaynak: str = "mangtto"):
    calistir("""INSERT INTO konum(kaynak,slug,bolum,sayfa,toplam,mod,guncelleme)
                VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(kaynak,slug,bolum) DO UPDATE SET
                sayfa=excluded.sayfa, toplam=excluded.toplam,
                mod=COALESCE(NULLIF(excluded.mod,''),mod), guncelleme=excluded.guncelleme""",
             (kaynak, slug, float(bolum), int(sayfa), int(toplam), mod or "",
              time.time()))


def konum_al(slug: str, bolum: float | None = None, kaynak: str = "mangtto") -> dict | None:
    if bolum is None:
        r = tek("SELECT * FROM konum WHERE kaynak=? AND slug=? ORDER BY guncelleme DESC LIMIT 1",
                (kaynak, slug))
    else:
        r = tek("SELECT * FROM konum WHERE kaynak=? AND slug=? AND bolum=?",
                (kaynak, slug, float(bolum)))
    return dict(r) if r else None


def konum_sil(slug: str, kaynak: str = "mangtto"):
    calistir("DELETE FROM konum WHERE kaynak=? AND slug=?", (kaynak, slug))


# ------------------------------------------------------------------ geçmiş
def gecmis_yaz(kaynak: str, slug: str, seri: str, bolum: float, bolum_adi: str = "",
               sayfa: int = 0, toplam: int = 0, cevrimdisi: bool = False):
    simdi = time.time()
    mevcut = tek("""SELECT id FROM gecmis WHERE kaynak=? AND slug=? AND bolum=?
                    ORDER BY zaman DESC LIMIT 1""", (kaynak, slug, float(bolum)))
    if mevcut:
        calistir("""UPDATE gecmis SET sayfa=?, toplam=?, zaman=?, bolum_adi=?, seri=?,
                    cevrimdisi=? WHERE id=?""",
                 (int(sayfa), int(toplam), simdi, bolum_adi, seri,
                  1 if cevrimdisi else 0, mevcut["id"]))
    else:
        calistir("""INSERT INTO gecmis(kaynak,slug,seri,bolum,bolum_adi,sayfa,toplam,
                    cevrimdisi,zaman) VALUES(?,?,?,?,?,?,?,?,?)""",
                 (kaynak, slug, seri, float(bolum), bolum_adi, int(sayfa), int(toplam),
                  1 if cevrimdisi else 0, simdi))
    # aynı seriden çok satır birikmesin: seri başına son 40
    calistir("""DELETE FROM gecmis WHERE id IN (
                  SELECT id FROM gecmis WHERE kaynak=? AND slug=?
                  ORDER BY zaman DESC LIMIT -1 OFFSET 40)""", (kaynak, slug))


def gecmis_liste(sinir: int = 200) -> list[dict]:
    return [dict(r) for r in sorgu(
        "SELECT * FROM gecmis ORDER BY zaman DESC LIMIT ?", (sinir,))]


def gecmis_sil(slug: str | None = None, kaynak: str = "mangtto"):
    if slug:
        calistir("DELETE FROM gecmis WHERE kaynak=? AND slug=?", (kaynak, slug))
    else:
        calistir("DELETE FROM gecmis")


# ------------------------------------------------------------------ yer imi
def yerimi_ekle(kaynak: str, slug: str, bolum: float, sayfa: int, not_: str = "") -> bool:
    try:
        calistir("""INSERT OR REPLACE INTO yerimi(kaynak,slug,bolum,sayfa,not_,zaman)
                    VALUES(?,?,?,?,?,?)""",
                 (kaynak, slug, float(bolum), int(sayfa), not_, time.time()))
        return True
    except sqlite3.Error:
        return False


def yerimi_sil(kaynak: str, slug: str, bolum: float, sayfa: int):
    calistir("DELETE FROM yerimi WHERE kaynak=? AND slug=? AND bolum=? AND sayfa=?",
             (kaynak, slug, float(bolum), int(sayfa)))


def yerimleri(slug: str | None = None, kaynak: str = "mangtto") -> list[dict]:
    if slug:
        return [dict(r) for r in sorgu(
            "SELECT * FROM yerimi WHERE kaynak=? AND slug=? ORDER BY bolum DESC, sayfa",
            (kaynak, slug))]
    return [dict(r) for r in sorgu("SELECT * FROM yerimi ORDER BY zaman DESC")]


# ------------------------------------------------------------------ indirme
def indirme_ekle(kayit: dict):
    simdi = time.time()
    calistir("""INSERT OR REPLACE INTO indirme(id,kaynak,slug,seri,bolum,bolum_adi,durum,
                ilerleme,sayfa,sayfa_toplam,boyut,yol,hata,oncelik,olusturma,guncelleme)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (kayit["id"], kayit.get("kaynak", "mangtto"), kayit["slug"],
              kayit.get("seri") or "", float(kayit["bolum"]),
              kayit.get("bolum_adi") or "", kayit.get("durum", "kuyruk"),
              kayit.get("ilerleme") or 0, kayit.get("sayfa") or 0,
              kayit.get("sayfa_toplam") or 0, kayit.get("boyut") or 0,
              kayit.get("yol") or "", kayit.get("hata") or "",
              kayit.get("oncelik") or 0, kayit.get("olusturma") or simdi, simdi))


def indirme_guncelle(id_: str, **alanlar):
    izinli = {"durum", "ilerleme", "sayfa", "sayfa_toplam", "boyut", "yol", "hata"}
    parcalar, p = [], []
    for k, v in alanlar.items():
        if k in izinli:
            parcalar.append(f"{k}=?")
            p.append(v)
    if not parcalar:
        return
    parcalar.append("guncelleme=?")
    p.append(time.time())
    p.append(id_)
    calistir(f"UPDATE indirme SET {', '.join(parcalar)} WHERE id=?", p)


def indirmeler(durum: str | None = None) -> list[dict]:
    if durum:
        return [dict(r) for r in sorgu(
            "SELECT * FROM indirme WHERE durum=? ORDER BY oncelik DESC, olusturma",
            (durum,))]
    return [dict(r) for r in sorgu(
        "SELECT * FROM indirme ORDER BY slug, bolum DESC")]


def indirme_sil(id_: str):
    calistir("DELETE FROM indirme WHERE id=?", (id_,))


def indirme_al(id_: str) -> dict | None:
    r = tek("SELECT * FROM indirme WHERE id=?", (id_,))
    return dict(r) if r else None


def indirme_var(slug: str, bolum: float, kaynak: str = "mangtto") -> dict | None:
    r = tek("""SELECT * FROM indirme WHERE kaynak=? AND slug=? AND bolum=?
               AND durum NOT IN ('iptal','hata')""", (kaynak, slug, float(bolum)))
    return dict(r) if r else None


# ------------------------------------------------------------------ yedek
def tum_veri() -> dict:
    """Yedekleme için JSON'a çevrilebilir tam döküm."""
    return {
        "surum": SURUM,
        "kutuphane": [dict(r) for r in sorgu("SELECT * FROM kutuphane")],
        "konum": [dict(r) for r in sorgu("SELECT * FROM konum")],
        "gecmis": [dict(r) for r in sorgu("SELECT * FROM gecmis")],
        "yerimleri": [dict(r) for r in sorgu("SELECT * FROM yerimi")],
        "bolumler": [dict(r) for r in sorgu("SELECT * FROM bolumler")],
    }


def veri_yukle(d: dict, birlestir: bool = True):
    if not isinstance(d, dict):
        raise ValueError("geçersiz yedek")
    if not birlestir:
        for t in ("kutuphane", "konum", "gecmis", "yerimi"):
            calistir(f"DELETE FROM {t}")
    for s in d.get("kutuphane") or []:
        if not isinstance(s, dict) or not s.get("slug"):
            continue
        try:
            calistir("""INSERT OR REPLACE INTO kutuphane(slug,kaynak,ad,kapak,ozet,turler,
                        durum,yil,kategori,favori,etiketler,eklenme,guncelleme,
                        son_bolum,okunan_bolum,yeni_bolum,okunmamis,bildirim)
                        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (s.get("slug"), s.get("kaynak", "mangtto"), s.get("ad") or s.get("slug"),
                      s.get("kapak") or "", s.get("ozet") or "", s.get("turler") or "",
                      s.get("durum") or "", s.get("yil") or "", s.get("kategori") or "",
                      int(s.get("favori") or 0), s.get("etiketler") or "",
                      s.get("eklenme") or time.time(), s.get("guncelleme") or time.time(),
                      s.get("son_bolum"), s.get("okunan_bolum"),
                      int(s.get("yeni_bolum") or 0), int(s.get("okunmamis") or 0),
                      int(s.get("bildirim") if s.get("bildirim") is not None else 1)))
        except sqlite3.Error:
            pass
    for k in d.get("konum") or []:
        try:
            konum_yaz(k["slug"], k["bolum"], k.get("sayfa") or 0, k.get("toplam") or 0,
                      k.get("mod") or "", k.get("kaynak", "mangtto"))
        except (KeyError, TypeError, sqlite3.Error):
            pass
    for g in d.get("gecmis") or []:
        try:
            gecmis_yaz(g.get("kaynak", "mangtto"), g["slug"], g.get("seri") or "",
                       g.get("bolum") or 0, g.get("bolum_adi") or "",
                       g.get("sayfa") or 0, g.get("toplam") or 0,
                       bool(g.get("cevrimdisi")))
        except (KeyError, TypeError, sqlite3.Error):
            pass
    for y in d.get("yerimleri") or []:
        try:
            yerimi_ekle(y.get("kaynak", "mangtto"), y["slug"], y["bolum"], y["sayfa"],
                        y.get("not_") or "")
        except (KeyError, TypeError):
            pass


def temizle():
    for t in ("gecmis",):
        calistir(f"DELETE FROM {t}")
