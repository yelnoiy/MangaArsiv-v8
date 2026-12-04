"""Tasarım belirteçleri: renk, tipografi, boşluk, yarıçap, gölge, hareket.

Tek kaynak: tüm ekran ve bileşenler buradaki `T` nesnesinden okur. Tema
değişince `T.uygula()` çağrılır ve `yayinla()` dinleyicilere haber verir;
arayüz yeniden kurulmadan renkler güncellenir (Kivy `bind` ile).

Ölçüler dp/sp; Android yoğunluğu Kivy Metrics tarafından uygulanır.
"""
from __future__ import annotations

# ---------------------------------------------------------------- paletler
TEMALAR = {
    "gece": {
        "ad": "Obsidyen", "karanlik": True,
        "arka": "#0B0C10", "arka2": "#101218", "panel": "#16181F",
        "panel2": "#1D2029", "panel3": "#262A35", "cizgi": "#22252F",
        "cizgi2": "#343948", "metin": "#F2F3F8", "soluk": "#A4A9BA",
        "cok_soluk": "#6E7387", "giris": "#13151C", "secim": "#222536",
        "golge": "#000000", "ok": "#4ADE80", "uyari": "#FBBF24", "hata": "#FF6B6B",
    },
    "gece_mavi": {
        "ad": "Gece mavisi", "karanlik": True,
        "arka": "#060A14", "arka2": "#0A1020", "panel": "#0D1628",
        "panel2": "#112038", "panel3": "#16284A", "cizgi": "#1D3159",
        "cizgi2": "#274071", "metin": "#E6EFFF", "soluk": "#95A9CF",
        "cok_soluk": "#5F7BA3", "giris": "#0A1428", "secim": "#152A52",
        "golge": "#03080F", "ok": "#34D399", "uyari": "#FBBF24", "hata": "#F87171",
    },
    "amoled": {
        "ad": "AMOLED siyah", "karanlik": True,
        "arka": "#000000", "arka2": "#000000", "panel": "#0A0A0A",
        "panel2": "#121212", "panel3": "#1C1C1C", "cizgi": "#1A1A1A",
        "cizgi2": "#2A2A2A", "metin": "#FFFFFF", "soluk": "#B0B0B0",
        "cok_soluk": "#767676", "giris": "#050505", "secim": "#1A1A1A",
        "golge": "#000000", "ok": "#4ADE80", "uyari": "#FBBF24", "hata": "#FF6B6B",
    },
    "kagit": {
        "ad": "Kâğıt", "karanlik": False,
        "arka": "#F6F2E9", "arka2": "#EFE9DC", "panel": "#FFFDF7",
        "panel2": "#F5F0E3", "panel3": "#EBE3D2", "cizgi": "#DED5C2",
        "cizgi2": "#CBBFA6", "metin": "#211D15", "soluk": "#5F5747",
        "cok_soluk": "#8D8371", "giris": "#FBF8F0", "secim": "#ECE2CD",
        "golge": "#E2D9C7", "ok": "#15803D", "uyari": "#B45309", "hata": "#B91C1C",
    },
    "gunduz": {
        "ad": "Gündüz", "karanlik": False,
        "arka": "#F3F5FA", "arka2": "#EAEEF7", "panel": "#FFFFFF",
        "panel2": "#F4F6FC", "panel3": "#E9EDF7", "cizgi": "#DCE2EE",
        "cizgi2": "#C9D2E4", "metin": "#0F1422", "soluk": "#55617C",
        "cok_soluk": "#8B96AD", "giris": "#F7F9FE", "secim": "#E4EBFB",
        "golge": "#DFE4EF", "ok": "#16A34A", "uyari": "#D97706", "hata": "#DC2626",
    },
}

#: "sistem" seçildiğinde gece/gündüz arasında geçilen ikili
SISTEM_KOYU = "gece"
SISTEM_ACIK = "gunduz"

VURGULAR = {
    "indigo": ("#7C6CFF", "#B6A9FF"),
    "menekse": ("#8B7CFF", "#C3B6FF"),
    "kehribar": ("#F2B33D", "#FFD98A"),
    "sari": ("#FFD21E", "#FFE873"),
    "camgobegi": ("#36C7B4", "#83E3D2"),
    "turkuaz": ("#06B6D4", "#6366F1"),
    "yesil": ("#22C55E", "#14B8A6"),
    "turuncu": ("#F59E0B", "#EF4444"),
    "pembe": ("#EC4899", "#A855F7"),
    "mor": ("#A855F7", "#6366F1"),
    "altin": ("#EAB308", "#F97316"),
    "mercan": ("#F43F5E", "#F59E0B"),
}

# ---------------------------------------------------------------- ölçek
def _dp(x: float) -> float:
    try:
        from kivy.metrics import dp
        return dp(x)
    except Exception:  # noqa: BLE001  (masaüstü testlerinde)
        return x


def _sp(x: float) -> float:
    try:
        from kivy.metrics import sp
        return sp(x)
    except Exception:  # noqa: BLE001
        return x


def sp_(x: float) -> float:
    """Yazı boyutu ölçeği (kullanıcı `yazi_olcek` ayarıyla çarpılır)."""
    return _sp(x)


#: 4 dp tabanlı boşluk ölçeği
BOSLUK = {k: _dp(v) for k, v in {
    "xxs": 2, "xs": 4, "s": 8, "m": 12, "l": 16, "xl": 24, "xxl": 32, "xxxl": 48,
}.items()}

YARICAP = {k: _dp(v) for k, v in {
    "xs": 6, "s": 10, "m": 14, "l": 20, "xl": 28, "tam": 999,
}.items()}

TIPOGRAFI = {
    "display": _sp(28), "baslik": _sp(22), "alt_baslik": _sp(18),
    "govde": _sp(15), "kucuk": _sp(13), "etiket": _sp(11),
}

HAREKET = {
    "hizli": 0.12, "normal": 0.2, "yavas": 0.32,
    "egri": "out_cubic", "egri_giris": "out_quad",
}

DOKUNMA_MIN = _dp(48)

#: kısayol: bileşenler `from tema.palet import sp` ile kullanır
sp = sp_
dp_ = _dp


# ---------------------------------------------------------------- yardımcı
def hex_rgba(h: str, a: float = 1.0):
    h = (h or "#000000").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return (int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0,
                int(h[4:6], 16) / 255.0, a)
    except (ValueError, IndexError):
        return (0.0, 0.0, 0.0, a)


def karistir(c1, c2, o: float):
    """İki RGBA rengini karıştır (o=0 → c1, o=1 → c2)."""
    o = max(0.0, min(1.0, float(o)))
    return tuple(c1[i] * (1 - o) + c2[i] * o for i in range(3)) + (c1[3] if len(c1) > 3 else 1.0,)


def saydam(c, a: float):
    return (c[0], c[1], c[2], a)


def parlaklik(c) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


# ---------------------------------------------------------------- canlı tema
class Tema:
    """Geçerli tema: T.arka, T.panel, T.metin, T.vurgu ... (RGBA demetleri).

    `dinle(cb)` ile tema değişimini izleyen bileşenler kendini yeniler.
    """

    def __init__(self):
        self.ad = "gece"
        self.istenen = "gece"
        self.vurgu_ad = "indigo"
        self.sistem_koyu = True
        self._dinleyiciler = []
        self.uygula("gece", "indigo", bildir=False)

    # -- uygula -------------------------------------------------------
    def uygula(self, tema: str = "gece", vurgu: str = "indigo", *, bildir: bool = True):
        self.istenen = tema or "gece"
        ad = self.istenen
        if ad == "sistem":
            ad = SISTEM_KOYU if self.sistem_koyu else SISTEM_ACIK
        self.ad = ad if ad in TEMALAR else "gece"
        self.vurgu_ad = vurgu if vurgu in VURGULAR else "indigo"
        palet = TEMALAR[self.ad]
        for k, v in palet.items():
            if k in ("ad", "karanlik"):
                continue
            setattr(self, k, hex_rgba(v))
        self.tema_adi = palet["ad"]
        self.karanlik = bool(palet["karanlik"])
        v1, v2 = VURGULAR[self.vurgu_ad]
        self.vurgu = hex_rgba(v1)
        self.vurgu2 = hex_rgba(v2)
        self.vurgu_metin = hex_rgba("#0B0B0C") if parlaklik(self.vurgu) > 0.6 else (1, 1, 1, 1)
        self.vurgu_yumusak = saydam(self.vurgu, 0.16)
        self.vurgu_yumusak2 = saydam(self.vurgu, 0.28)
        self.orta_katman = saydam(self.metin, 0.08)
        self.orta_katman2 = saydam(self.metin, 0.14)
        self.iskelet = saydam(self.metin, 0.07)
        self.iskelet_parlak = saydam(self.metin, 0.14)
        self.beyaz = (1, 1, 1, 1)
        self.siyah = (0, 0, 0, 1)
        self.oku_zemin = (0.02, 0.02, 0.03, 1) if self.karanlik else hex_rgba("#E7E3DA")
        if bildir:
            self.yayinla()

    def sistem_tema(self, koyu: bool):
        self.sistem_koyu = bool(koyu)
        if self.istenen == "sistem":
            self.uygula("sistem", self.vurgu_ad)

    # -- dinleyiciler -------------------------------------------------
    def dinle(self, cb):
        if cb not in self._dinleyiciler:
            self._dinleyiciler.append(cb)

    def birak(self, cb):
        if cb in self._dinleyiciler:
            self._dinleyiciler.remove(cb)

    def yayinla(self):
        for cb in list(self._dinleyiciler):
            try:
                cb()
            except Exception:  # noqa: BLE001
                pass

    # -- yardımcı -----------------------------------------------------
    def parlak(self, renk, o: float = 0.12):
        return karistir(renk, (1, 1, 1, 1), o)

    def koyu(self, renk, o: float = 0.15):
        return karistir(renk, (0, 0, 0, 1), o)

    def gorsel_zemin(self):
        """Okuyucu arkası: karanlıkta neredeyse siyah, aydınlıkta kâğıt."""
        return self.oku_zemin


T = Tema()


def tema_listesi():
    return [(k, v["ad"]) for k, v in TEMALAR.items()] + [("sistem", "Sistem teması")]


def vurgu_listesi():
    return [(k, k.replace("gobegi", " göbeği").replace("cam", "cam ").title())
            for k in VURGULAR]
