import base64
import datetime
import hashlib
import html
import io
import json
import os
import re
import shutil
import ssl
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from kivy.app import App
from kivy.clock import Clock
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.graphics import Color, Ellipse, Line, Rectangle, RoundedRectangle
from kivy.graphics.texture import Texture
from kivy.metrics import dp, sp
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.screenmanager import NoTransition, Screen, ScreenManager
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.utils import escape_markup, platform

if platform not in ("android", "ios"):
    Window.size = (1280, 720)
    Window.minimum_width = 960
    Window.minimum_height = 540

APP_VERSION = "0.1.35"

DEFAULT_E2I_PROXY_PORT = "8099"
E2I_HOST_LABELS = {
    "canalplus": "CANAL+",
    "canalplus2": "CANAL+",
    "tvpvod": "TVP VOD",
    "playerpl": "PLAYER",
    "polsatboxgo": "POLSAT BOX",
    "max": "MAX",
    "rakutentv": "RAKUTEN",
    "megogonet": "MEGOGO",
}

DEFAULT_PICON_DIR = "/usr/share/enigma2/picon"
PICON_PRESETS = [
    "/usr/share/enigma2/picon",
    "/media/hdd/picon",
    "/media/usb/picon",
    "/picon",
]

PIG_MODES = [
    ("follow", "Auto (podąża za kursorem)"),
    ("enigma2", "Enigma2 (ostatni oglądany)"),
    ("off", "OFF (podgląd wyłączony)"),
]

REMOTE_MODES = [
    ("android", "Android (domyślny)"),
    ("enigma2", "Enigma2 (jak w dekoderze)"),
    ("custom", "Własne (konfiguracja klawiszy)"),
]

# (action_id, group, full_label, short_bar_label)
CUSTOM_REMOTE_ACTIONS = [
    ("player_infobar", "player", "TV: Pasek info (Infobar)", "Infobar"),
    ("player_list", "player", "TV: Otwórz listę kanałów", "Lista kanałów"),
    ("player_zap_prev", "player", "TV: Poprzedni kanał", "Kanał -"),
    ("player_zap_next", "player", "TV: Następny kanał", "Kanał +"),
    ("player_audio", "player", "TV: Audio / Napisy", "Audio"),
    ("player_subs", "player", "TV: Napisy", "Napisy"),
    ("player_epg", "player", "TV: Przewodnik EPG", "EPG"),
    ("player_menu", "player", "TV: Konfiguracja dekodera (Menu)", "Menu"),
    ("player_bouquets", "player", "TV: Bukiety i Ustawienia", "Bukiety"),
    ("list_channels", "list", "Lista: Lista kanałów (aktywny)", "Lista kanałów"),
    ("list_bouquets", "list", "Lista: Bukiety i Ustawienia", "Bukiety/Ustawienia"),
    ("list_settings", "list", "Lista: Konfiguracja dekodera (Menu)", "Menu"),
    ("list_refresh", "list", "Lista: Odśwież listę kanałów i EPG", "Odśwież listę"),
    ("list_pip", "list", "Lista: PIP", "PIP"),
    ("list_epg", "list", "Lista: Pełny EPG", "EPG"),
    ("list_audio", "list", "Lista: Wybór audio (E2iPlayer)", "Audio E2i"),
    ("list_page_up", "list", "Lista: Strona w górę", "Strona -"),
    ("list_page_down", "list", "Lista: Strona w dół", "Strona +"),
    ("list_bouquet_next", "list", "Lista: Następny bukiet", "Bukiet +"),
    ("list_bouquet_prev", "list", "Lista: Poprzedni bukiet", "Bukiet -"),
]

CUSTOM_ACTION_META = {
    aid: {"group": grp, "title": title, "short": short}
    for aid, grp, title, short in CUSTOM_REMOTE_ACTIONS
}

DEFAULT_CUSTOM_KEYMAP_ANDROID = {
    "player_infobar": "OK",
    "player_list": "BACK",
    "player_zap_prev": "UP",
    "player_zap_next": "DOWN",
    "player_audio": "LEFT",
    "player_subs": "SUBTITLES",
    "player_epg": "RIGHT",
    "player_menu": "MENU",
    "player_bouquets": "",
    "list_channels": "",
    "list_bouquets": "RED",
    "list_settings": "BLUE",
    "list_refresh": "GREEN",
    "list_pip": "YELLOW",
    "list_epg": "GUIDE",
    "list_audio": "AUDIO",
    "list_page_up": "CH_UP",
    "list_page_down": "CH_DOWN",
    "list_bouquet_next": "",
    "list_bouquet_prev": "",
}

DEFAULT_CUSTOM_KEYMAP_ENIGMA2 = {
    "player_infobar": "OK",
    "player_list": "UP",
    "player_zap_prev": "LEFT",
    "player_zap_next": "RIGHT",
    "player_audio": "AUDIO",
    "player_subs": "SUBTITLES",
    "player_epg": "GUIDE",
    "player_menu": "MENU",
    "player_bouquets": "GREEN",
    "list_channels": "RED",
    "list_bouquets": "GREEN",
    "list_settings": "YELLOW",
    "list_refresh": "BLUE",
    "list_pip": "",
    "list_epg": "GUIDE",
    "list_audio": "AUDIO",
    "list_page_up": "LEFT",
    "list_page_down": "RIGHT",
    "list_bouquet_next": "CH_UP",
    "list_bouquet_prev": "CH_DOWN",
}

ANDROID_KC_TO_KEY_ID = {
    19: "UP",
    20: "DOWN",
    21: "LEFT",
    22: "RIGHT",
    23: "OK",
    66: "OK",
    160: "OK",
    4: "BACK",
    82: "MENU",
    166: "CH_UP",
    167: "CH_DOWN",
    172: "GUIDE",
    165: "INFO",
    183: "RED",
    184: "GREEN",
    185: "YELLOW",
    186: "BLUE",
    222: "AUDIO",
    175: "SUBTITLES",
    85: "PLAY_PAUSE",
    126: "PLAY",
    127: "PAUSE",
    86: "STOP",
    89: "REWIND",
    90: "FAST_FWD",
    87: "MEDIA_NEXT",
    88: "MEDIA_PREV",
    92: "PAGE_UP",
    93: "PAGE_DOWN",
    164: "MUTE",
    170: "TV",
    229: "LAST_CH",
    174: "BOOKMARK",
    17: "STAR",
    18: "POUND",
    131: "F1",
    132: "F2",
    133: "F3",
    134: "F4",
    **{7 + d: f"KEY_{d}" for d in range(10)},
}

KIVY_KEY_TO_KEY_ID = {
    273: "UP",
    274: "DOWN",
    276: "LEFT",
    275: "RIGHT",
    13: "OK",
    271: "OK",
    27: "BACK",
    ord("m"): "MENU",
    280: "CH_UP",
    281: "CH_DOWN",
    ord("e"): "GUIDE",
    ord("i"): "INFO",
    ord("r"): "RED",
    ord("g"): "GREEN",
    ord("y"): "YELLOW",
    ord("b"): "BLUE",
    ord("a"): "AUDIO",
    ord("s"): "SUBTITLES",
    32: "PLAY_PAUSE",
    282: "F1",
    283: "F2",
    284: "F3",
    285: "F4",
    **{48 + d: f"KEY_{d}" for d in range(10)},
}

KEY_ID_LABELS = {
    "UP": "GÓRA",
    "DOWN": "DÓŁ",
    "LEFT": "LEWO",
    "RIGHT": "PRAWO",
    "OK": "OK",
    "BACK": "WSTECZ",
    "MENU": "MENU",
    "CH_UP": "CH+ / PG+",
    "CH_DOWN": "CH- / PG-",
    "GUIDE": "EPG / GUIDE",
    "INFO": "INFO",
    "RED": "CZERWONY",
    "GREEN": "ZIELONY",
    "YELLOW": "ŻÓŁTY",
    "BLUE": "NIEBIESKI",
    "AUDIO": "AUDIO",
    "SUBTITLES": "NAPISY",
    "PLAY_PAUSE": "PLAY/PAUSE",
    "PLAY": "PLAY",
    "PAUSE": "PAUSE",
    "STOP": "STOP",
    "REWIND": "REWIND",
    "FAST_FWD": "FFWD",
    "MEDIA_NEXT": "NASTĘPNY",
    "MEDIA_PREV": "POPRZEDNI",
    "PAGE_UP": "PAGE UP",
    "PAGE_DOWN": "PAGE DOWN",
    "MUTE": "MUTE",
    "TV": "TV",
    "LAST_CH": "OSTATNI",
    "BOOKMARK": "ULUBIONE",
    "STAR": "*",
    "POUND": "#",
    "F1": "F1",
    "F2": "F2",
    "F3": "F3",
    "F4": "F4",
    **{f"KEY_{d}": f"CYFRA {d}" for d in range(10)},
}

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x85\x88\x89\x8b-\x9f]")
_HTML_BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)


UPDATE_API_HOST = "api.github.com"
UPDATE_DOWNLOAD_HOSTS = ("github.com", "githubusercontent.com")


def _urlopen_https(req, timeout=10):
    """HTTPS z pełną weryfikacją certyfikatu (CA z certifi, bo p4a nie dostarcza systemowych)."""
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    return urllib.request.urlopen(req, timeout=timeout, context=ctx)


def _is_trusted_https_url(url, allowed_hosts):
    """True tylko dla https:// i hosta równego (lub będącego subdomeną) jednemu z allowed_hosts."""
    try:
        parsed = urllib.parse.urlsplit(url or "")
    except ValueError:
        return False
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not host:
        return False
    return any(host == h or host.endswith("." + h) for h in allowed_hosts)


def version_key(ver):
    """Klucz porównania wersji zgodny z numeracją projektu (1.7 < 1.71 < 1.8 < 2.0).

    Drugi człon jest traktowany jak część dziesiętna (8 == 80 > 71), kolejne jako liczby całkowite.
    """
    parts = re.findall(r"\d+", str(ver or ""))
    if not parts:
        return (0, "")
    minor = parts[1].rstrip("0") if len(parts) > 1 else ""
    return (int(parts[0]), minor) + tuple(int(x) for x in parts[2:])


def clean_epg_text(val, single_line=False):
    """Dekoduje encje HTML (&quot;, &amp;, &#39;, &nbsp; itd.) i znaki sterujące DVB z OpenWebif."""
    if val is None:
        return ""
    s = str(val)
    for _ in range(3):
        unesc = html.unescape(s)
        if unesc == s:
            break
        s = unesc
    s = _HTML_BR_RE.sub("\n", s)
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = s.replace("\u008a", "\n").replace("\u0086", "").replace("\u0087", "")
    s = s.replace("\u00a0", " ")
    s = _CTRL_CHARS_RE.sub("", s)
    if single_line:
        return re.sub(r"\s+", " ", s).strip()
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in s.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def clean_epg_event(ev):
    if not isinstance(ev, dict):
        return ev
    for key in ("title", "sname", "genre"):
        if key in ev and ev[key] is not None:
            ev[key] = clean_epg_text(ev[key], single_line=True)
    for key in ("shortdesc", "longdesc"):
        if key in ev and ev[key] is not None:
            ev[key] = clean_epg_text(ev[key], single_line=False)
    return ev


def clean_epg_events(events):
    return [clean_epg_event(ev) for ev in (events or [])]


def clean_services(services):
    for b in (services or []):
        if not isinstance(b, dict):
            continue
        if "servicename" in b and b["servicename"] is not None:
            b["servicename"] = clean_epg_text(b["servicename"], single_line=True)
        for sub in b.get("subservices", []) or []:
            if isinstance(sub, dict) and "servicename" in sub and sub["servicename"] is not None:
                sub["servicename"] = clean_epg_text(sub["servicename"], single_line=True)
    return services or []


def is_e2iplayer_sref(sref):
    """Wykrywa wtyczkowy format strumienia E2iPlayer w ServiceReference (bez dekodowania base64)."""
    if not sref:
        return False
    parts = sref.split(":", 10)
    if len(parts) < 11:
        return False
    tail = parts[10]
    if not tail:
        return False
    uri_part = tail.split(":", 1)[0]
    low = uri_part.lower()
    if "e2iplayer%3a//" in low or "e2iplayer://" in low:
        return True
    return "e2iplayer://" in urllib.parse.unquote(uri_part).lower()


def short_sref(sref):
    """Zwraca 10-polowy prefiks DVB ServiceReference (do mapowania EPG dla strumieni z URL)."""
    if not sref:
        return ""
    parts = sref.strip().split(":")
    if len(parts) >= 10:
        return ":".join(parts[:10]) + ":"
    return sref.strip()


def get_e2i_proxy_port(cfg):
    """Zwraca aktywny port E2iStreamProxy (domyślnie 8099) lub pusty string gdy wyłączony (0)."""
    raw = (cfg or {}).get("e2i_proxy_port", DEFAULT_E2I_PROXY_PORT)
    val = str("" if raw is None else raw).strip()
    if not val or val == "0":
        return ""
    if val.isascii() and val.isdigit() and 1 <= int(val) <= 65535:
        return val
    return ""


def _parse_link_res_score(name_str):
    """Zwraca krotkę (px_area, height, width) z opisu linku (np. '1920x1080', '3840x2160'), albo (-1, -1, -1)."""
    if not name_str:
        return (-1, -1, -1)
    best = None
    for m in re.finditer(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", str(name_str)):
        w = int(m.group(1))
        h = int(m.group(2))
        if h == 1088:
            h = 1080
        elif h == 544:
            h = 540
        cand = (w * h, h, w)
        if best is None or cand > best:
            best = cand
    return best if best is not None else (-1, -1, -1)


def _format_top_res_variant_label(link_name, idx):
    """Tworzy czytelny opis wariantu audio dla najwyższej rozdzielczości (bez obniżania rozdzielczości)."""
    s = clean_epg_text(str(link_name or ""), single_line=True).strip()
    if not s:
        return f"Wariant #{idx}"

    lang_map = {
        "pl": "PL",
        "pol": "PL",
        "polski": "PL",
        "qaa": "ORYG (qaa)",
        "org": "ORYG",
        "qad_desc": "Audiodeskrypcja",
        "pl-x-aux_desc": "Audiodeskrypcja",
        "audiodeskrypcja": "Audiodeskrypcja",
        "en": "EN",
        "eng": "EN",
        "de": "DE",
        "fr": "FR",
    }
    lang_tag = ""
    m_lang = re.match(r"^\[([^\]]+)\]\s*(.*)$", s)
    rest = s
    if m_lang:
        raw_lang = m_lang.group(1).strip()
        lang_tag = lang_map.get(raw_lang.lower(), raw_lang.upper())
        rest = m_lang.group(2).strip()

    low = rest.lower()
    audio_codec = ""
    if "ec-3" in low or "eac3" in low:
        audio_codec = "E-AC3 (DD+)"
    elif "ac-3" in low or "ac3" in low or "a52" in low:
        audio_codec = "AC3"
    elif "mp4a" in low or "aac" in low:
        audio_codec = "AAC"
    elif "opus" in low:
        audio_codec = "OPUS"
    elif "mp3" in low or "mpga" in low:
        audio_codec = "MPEG"

    bitrate_txt = ""
    m_br = re.search(r"\b(?:bitrate:\s*)?(\d{6,9})\b", rest, flags=re.IGNORECASE)
    if m_br:
        bps = int(m_br.group(1))
        if bps >= 1000000:
            bitrate_txt = f"{bps / 1000000.0:.1f} Mbps"
        elif bps >= 1000:
            bitrate_txt = f"{bps // 1000} kbps"

    fps_txt = ""
    m_fps = re.search(r"\b(\d{2,3})\s*fps\b", rest, flags=re.IGNORECASE)
    if m_fps:
        fps_txt = f"{m_fps.group(1)} fps"

    parts = [p for p in (lang_tag, audio_codec, bitrate_txt, fps_txt) if p]
    if len(parts) >= 2:
        return "  •  ".join(parts)

    cleaned = re.sub(r"\b\d{3,4}\s*[x×]\s*\d{3,4}\b", "", s)
    cleaned = re.sub(r"\b(?:res|bitrate):\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" -|•")
    return cleaned if cleaned else s


def extract_top_res_audio_variants(links):
    """Filtruje listę linków z /resolve do wariantów mających najwyższą rozdzielczość wideo.

    Zwraca None, jeśli wariantów jest mniej niż 2 (np. tylko 1 strumień najwyższej rozdzielczości).
    Każdy element to słownik: {'idx': int, 'label': str, 'raw_name': str, 'res_text': str}.
    """
    if not isinstance(links, list) or len(links) < 2:
        return None

    parsed = []
    for pos, it in enumerate(links):
        if not isinstance(it, dict):
            continue
        if str(it.get("needsResolve", "0")) != "0":
            continue
        raw_idx = it.get("idx", pos)
        try:
            idx = int(raw_idx)
        except Exception:
            idx = pos
        raw_name = str(it.get("name") or "")
        score = _parse_link_res_score(raw_name)
        parsed.append((score, idx, raw_name))

    if len(parsed) < 2:
        return None

    top_score = max(p[0] for p in parsed)
    if top_score[0] <= 0:
        return None

    top_variants = [p for p in parsed if p[0] == top_score]
    if len(top_variants) < 2:
        return None

    res_text = f"{top_score[2]}x{top_score[1]}"
    out = []
    for _, idx, raw_name in top_variants:
        out.append({
            "idx": idx,
            "label": _format_top_res_variant_label(raw_name, idx),
            "raw_name": raw_name,
            "res_text": res_text,
        })
    return out


def parse_e2iplayer_host(sref):
    """Wyciąga nazwę hosta (np. canalplus, tvpvod, max) z zakodowanego payloadu E2iPlayer://."""
    if not sref:
        return ""
    try:
        m = re.search(r"E2iPlayer(?:%3[aA]|:)//([A-Za-z0-9_\-=]+)", sref)
        if not m:
            dec = urllib.parse.unquote(sref)
            m = re.search(r"E2iPlayer://([A-Za-z0-9_\-=]+)", dec)
        if not m:
            return ""
        b64_part = m.group(1)
        pad = "=" * (-len(b64_part) % 4)
        payload = json.loads(base64.urlsafe_b64decode((b64_part + pad).encode("ascii")).decode("utf-8"))
        return str(payload.get("hostName") or payload.get("resolver") or "").strip().lower()
    except Exception:
        return ""


def extract_e2iplayer_name_id(sref):
    """Wyciąga identyfikator sprzed E2iPlayer:// (np. C+Premium.pl -> cpluspremium) na potrzeby pikon."""
    if not sref:
        return ""
    parts = sref.split(":", 10)
    if len(parts) < 11:
        return ""
    uri_part = parts[10].split(":", 1)[0]
    m = re.split(r"E2iPlayer(?:%3[aA]|:)//", uri_part, maxsplit=1)
    if len(m) < 2 or not m[0]:
        return ""
    prefix = m[0].strip()
    if "." in prefix:
        prefix = prefix.rsplit(".", 1)[0]
    prefix = prefix.replace("&", "and").replace("+", "plus")
    return re.sub(r"[^a-zA-Z0-9]+", "", prefix).lower()


def format_e2i_source_tag(sref):
    host = parse_e2iplayer_host(sref)
    if not host:
        return "E2I PROXY"
    lbl = E2I_HOST_LABELS.get(host, host.upper())
    return f"E2I • {lbl}"


def is_valid_ipv4(ip_str):
    parts = (ip_str or "").strip().split(".")
    return len(parts) == 4 and all(p.isascii() and p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def probe_e2i_proxy_status(cfg, timeout=2.5, ip_override=None):
    """Sprawdza czy na dekoderze działa aktywny serwis E2iStreamProxy (/status)."""
    ip = (ip_override if ip_override is not None else (cfg or {}).get("ip", "")).strip()
    port = get_e2i_proxy_port(cfg)
    if not ip or not port:
        return False
    try:
        url = f"http://{ip}:{port}/status"
        req = urllib.request.Request(url, headers={"User-Agent": "SIECIOR-TV-PRO"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if getattr(resp, "status", 200) != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", "replace"))
            return isinstance(data, dict) and data.get("service") == "E2iStreamProxy"
    except Exception:
        return False


def notify_e2i_proxy_stop(cfg, ip_override=None):
    """Asynchronicznie zwalnia bieżącą sesję tego klienta w E2iStreamProxy (/stop?self=1)."""
    ip = (ip_override if ip_override is not None else (cfg or {}).get("ip", "")).strip()
    port = get_e2i_proxy_port(cfg)
    if not ip or not port:
        return

    def _worker():
        try:
            url = f"http://{ip}:{port}/stop?self=1"
            req = urllib.request.Request(url, headers={"User-Agent": "SIECIOR-TV-PRO"})
            with urllib.request.urlopen(req, timeout=2.0):
                pass
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def pig_mode_label(mode_key):
    for k, lbl in PIG_MODES:
        if k == mode_key:
            return lbl
    return PIG_MODES[0][1]


def remote_mode_label(mode_key):
    for k, lbl in REMOTE_MODES:
        if k == mode_key:
            return lbl
    return REMOTE_MODES[0][1]


def android_kc_to_key_id(kc):
    if kc in ANDROID_KC_TO_KEY_ID:
        return ANDROID_KC_TO_KEY_ID[kc]
    return f"ANDROID_{int(kc)}" if kc is not None and int(kc) > 0 else ""


def kivy_key_to_key_id(nkey):
    if nkey in KIVY_KEY_TO_KEY_ID:
        return KIVY_KEY_TO_KEY_ID[nkey]
    if nkey is not None and 32 < int(nkey) < 127:
        return f"CHAR_{chr(int(nkey)).upper()}"
    return f"KEY_{int(nkey)}" if nkey is not None and int(nkey) > 0 else ""


def key_id_to_label(key_id):
    if not key_id:
        return "(brak)"
    if key_id in KEY_ID_LABELS:
        return KEY_ID_LABELS[key_id]
    if key_id.startswith("ANDROID_"):
        return f"PILOT #{key_id[8:]}"
    if key_id.startswith("CHAR_"):
        return key_id[5:]
    if key_id.startswith("KEY_"):
        return f"KLAWISZ #{key_id[4:]}"
    return str(key_id)


def normalize_custom_keymap(raw_map):
    out = dict(DEFAULT_CUSTOM_KEYMAP_ANDROID)
    if isinstance(raw_map, dict):
        for aid in CUSTOM_ACTION_META:
            if aid in raw_map:
                val = raw_map.get(aid)
                out[aid] = str(val).strip() if val else ""
    return out


def extract_custom_android_keycodes(keymap):
    """Zwraca listę niestandardowych kodów Android (CSV) do zarejestrowania w PythonActivity."""
    codes = []
    for kid in (keymap or {}).values():
        if isinstance(kid, str) and kid.startswith("ANDROID_"):
            num = kid[8:]
            if num.isascii() and num.isdigit():
                codes.append(num)
    return ",".join(sorted(set(codes)))


def is_valid_port(port_str):
    p = (port_str or "").strip()
    return p.isascii() and p.isdigit() and 1 <= int(p) <= 65535


def get_decoder_profile(cfg, use_backup=False):
    """Zwraca parametry połączenia (IP, porty, login/hasło, autoryzacja strumienia) dla dekodera podstawowego lub zapasowego."""
    cfg = cfg or {}
    if use_backup:
        return {
            "is_backup": True,
            "ip": (cfg.get("backup_ip") or "").strip(),
            "web_port": (str(cfg.get("backup_web_port", "") or "").strip()) or "80",
            "stream_port": (str(cfg.get("backup_stream_port", "") or "").strip()) or "8001",
            "username": (cfg.get("backup_username", "") or "").strip(),
            "password": cfg.get("backup_password", "") or "",
            "stream_auth": bool(cfg.get("backup_stream_auth", False)),
        }
    return {
        "is_backup": False,
        "ip": (cfg.get("ip") or "").strip(),
        "web_port": (str(cfg.get("web_port", "") or "").strip()) or "80",
        "stream_port": (str(cfg.get("stream_port", "") or "").strip()) or "8001",
        "username": (cfg.get("username", "") or "").strip(),
        "password": cfg.get("password", "") or "",
        "stream_auth": bool(cfg.get("stream_auth", False)),
    }


def get_ordered_webif_profiles(cfg, prefer_backup=False):
    """Zwraca uporządkowaną listę profili OpenWebif (podstawowy + opcjonalny zapasowy) do próby połączenia."""
    primary = get_decoder_profile(cfg, use_backup=False)
    backup = get_decoder_profile(cfg, use_backup=True)
    has_backup = bool(backup["ip"] and backup["ip"] != primary["ip"])
    if not has_backup:
        return [primary] if primary["ip"] else []
    if prefer_backup:
        return [backup, primary] if primary["ip"] else [backup]
    return [primary, backup] if primary["ip"] else [backup]


def build_auth_headers(username="", password=""):
    headers = {"User-Agent": "SIECIOR-TV-PRO"}
    u = (username or "").strip()
    p = password or ""
    if u or p:
        token = base64.b64encode(f"{u}:{p}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return headers


def make_webif_request(url, cfg=None, username=None, password=None, profile=None):
    if profile is not None:
        username = profile.get("username", "")
        password = profile.get("password", "")
    elif username is None and password is None and cfg is not None:
        username = cfg.get("username", "")
        password = cfg.get("password", "")
    return urllib.request.Request(url, headers=build_auth_headers(username or "", password or ""))


# === PALETA KOLORÓW ENIGMA2 DARK SKIN ===
C_BLACK = (0.015, 0.018, 0.025, 1)
C_PANEL = (0.025, 0.030, 0.042, 1)
C_BORDER = (0.28, 0.31, 0.36, 0.75)
C_BORDER_SUB = (0.18, 0.21, 0.26, 0.7)
C_CYAN = (0.40, 0.78, 0.96, 1)
C_MINT = (0.34, 0.80, 0.62, 1)
C_WHITE = (0.95, 0.96, 0.98, 1)
C_GRAY = (0.72, 0.76, 0.81, 1)
C_MUTED = (0.48, 0.52, 0.58, 1)
C_SEL_BG = (0.12, 0.14, 0.18, 0.95)
C_FOCUS_BG = (0.12, 0.34, 0.54, 0.98)
C_ERROR = (0.95, 0.35, 0.35, 1)
C_KEY_RED = (0.94, 0.22, 0.24, 1)
C_KEY_RED_DIM = (0.94, 0.22, 0.24, 0.14)
C_KEY_RED_RING = (0.94, 0.22, 0.24, 0.52)
C_KEY_GREEN = (0.24, 0.88, 0.48, 1)
C_KEY_GREEN_DIM = (0.24, 0.88, 0.48, 0.14)
C_KEY_GREEN_RING = (0.24, 0.88, 0.48, 0.52)

PL_DAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
PL_MONTHS = [
    "", "stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia",
]
PL_MONTHS_SHORT = ["", "sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]

_RAINBOW_TEX = None


def get_rainbow_texture():
    global _RAINBOW_TEX
    if _RAINBOW_TEX is not None:
        return _RAINBOW_TEX
    stops = [
        (0.00, (145, 70, 255)), (0.25, (40, 140, 255)), (0.50, (35, 220, 235)),
        (0.72, (95, 230, 95)), (0.88, (250, 225, 45)), (1.00, (255, 125, 35)),
    ]
    buf = bytearray()
    for i in range(64):
        t = i / 63.0
        r, g, b = stops[-1][1]
        for s in range(len(stops) - 1):
            t0, c0 = stops[s]
            t1, c1 = stops[s + 1]
            if t0 <= t <= t1:
                f = (t - t0) / (t1 - t0) if t1 > t0 else 0
                r = int(c0[0] + (c1[0] - c0[0]) * f)
                g = int(c0[1] + (c1[1] - c0[1]) * f)
                b = int(c0[2] + (c1[2] - c0[2]) * f)
                break
        buf.extend((r, g, b, 255))
    tex = Texture.create(size=(64, 1), colorfmt="rgba")
    tex.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    tex.wrap = "clamp_to_edge"
    _RAINBOW_TEX = tex
    return tex


def make_label(text="", font_size=15, color=C_WHITE, halign="left", valign="middle",
               bold=False, markup=False, shorten=True, **kwargs):
    lbl = Label(
        text=text, font_size=sp(font_size), color=color, halign=halign, valign=valign,
        bold=bold, markup=markup, shorten=shorten, shorten_from="right", **kwargs
    )
    lbl.bind(size=lambda inst, val: setattr(inst, "text_size", val))
    return lbl


def fmt_epg_date_short(ts):
    if not ts:
        return ""
    dt = datetime.datetime.fromtimestamp(ts)
    return f"{dt.day} {PL_MONTHS_SHORT[dt.month]}"


def fmt_epg_time(ts):
    return datetime.datetime.fromtimestamp(ts).strftime("%H:%M") if ts else "--:--"


def normalize_remote_key(key, scancode):
    """Normalizuje kody klawiszy pilota Android TV (SDL2 / Mi Box) oraz klawiatury PC."""
    if key in (273, 19) or scancode == 82:
        return 273
    if key in (274, 20) or scancode == 81:
        return 274
    if key in (276, 21) or scancode == 80:
        return 276
    if key in (275, 22) or scancode == 79:
        return 275
    if key in (13, 271, 23, 1073741943) or scancode in (40, 88, 119):
        return 13
    if key in (27, 4, 1073742094) or scancode in (41, 270):
        return 27
    if key in (319, 1073741942) or scancode == 118:
        return ord("m")
    if key in (280,) or scancode == 75:
        return 280
    if key in (281,) or scancode == 78:
        return 281
    return key


# =============================================================================
# WARSTWA ODTWARZANIA WIDEO: Android (natywny LibVLC HW) / Windows (VLC)
# =============================================================================
class DesktopVLCBackend:
    """Na Windows/Linux uruchamia płynny, sprzętowy VLC (okno podglądu PIG lub pełny ekran)."""
    def __init__(self):
        self.current_sref = ""
        self.is_playing = False
        self.is_embedded = False
        self._proc = None

    @staticmethod
    def _find_vlc():
        return next((p for p in (
            shutil.which("vlc"),
            r"C:\Program Files\VideoLAN\VLC\vlc.exe",
            r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
        ) if p and os.path.exists(p)), None)

    def _kill_previous(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception:
                pass
        self._proc = None

    def get_status(self):
        return ""

    def get_playback_state(self):
        if not self.is_playing:
            return 0
        if self._proc is not None:
            rc = self._proc.poll()
            if rc is not None:
                return -1 if rc != 0 else 0
            return 2
        return 0

    def set_infobar_hint(self, hint_text):
        pass

    def play_pig(self, url, sref, name, widget=None):
        vlc = self._find_vlc()
        if not vlc:
            return False, f"Zainstaluj VLC lub otwórz ręcznie: {url}"
        self._kill_previous()
        self._proc = subprocess.Popen([
            vlc, "--qt-minimal-view", "--no-video-title-show",
            "--video-on-top", "--width=520", "--height=292", url,
        ])
        self.current_sref = sref
        self.is_playing = True
        return True, f"Podgląd PIG w VLC: {name}"

    def play_fullscreen(self, url, sref, name, infobar_data=None):
        vlc = self._find_vlc()
        if not vlc:
            return False, f"Nie znaleziono VLC. URL: {url}"
        self._kill_previous()
        self._proc = subprocess.Popen([vlc, "--fullscreen", "--no-video-title-show", url])
        self.current_sref = sref
        self.is_playing = True
        return True, f"Pełny ekran VLC: {name}"

    def sync_pig_widget(self, widget):
        pass

    def show_infobar_rich(self, data, duration=6.0):
        pass

    def update_infobar_picon(self, path):
        pass

    def show_toast(self, title, subtitle, duration=2.0):
        pass

    def toggle_infobar(self):
        pass

    def is_track_menu_open(self):
        return False

    def open_track_menu(self, tab=0):
        pass

    def open_custom_audio_menu(self, title_text, variants, current_idx):
        return False

    def poll_custom_audio_choice(self):
        return -1

    def close_track_menu(self):
        pass

    def move_track_menu(self, delta):
        pass

    def toggle_track_tab(self):
        pass

    def confirm_track_menu(self):
        pass

    def toggle_mute(self):
        return False

    def change_volume(self, delta):
        return 100

    def hide(self):
        pass

    def stop(self):
        self._kill_previous()
        self.is_playing = False
        self.current_sref = ""


class AndroidLibVLCBackend:
    """Na Android TV: natywny sprzętowy LibVLC (TvVlcController.java na TextureView) + Infobar Enigma2."""
    def __init__(self):
        self.current_sref = ""
        self.is_playing = False
        self.is_embedded = False
        self._initialized = False
        self._use_intent = False
        self._muted = False
        self._volume = 100
        self._ctrl = None
        self._infobar_hint = ""

    def _ensure_init(self):
        if self._initialized:
            return not self._use_intent
        self._initialized = True
        try:
            from jnius import autoclass
            self._ctrl = autoclass("org.kivy.android.TvVlcController")
            self.is_embedded = True
            if self._infobar_hint:
                try:
                    self._ctrl.setInfobarHint(self._infobar_hint)
                except Exception:
                    pass
            return True
        except Exception:
            self._use_intent = True
            self.is_embedded = False
            return False

    @staticmethod
    def _open_intent(url):
        from jnius import autoclass
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Intent = autoclass("android.content.Intent")
        Uri = autoclass("android.net.Uri")
        intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(Uri.parse(url), "video/*")
        PythonActivity.mActivity.startActivity(intent)

    @staticmethod
    def _widget_norm_bounds(widget):
        ww = max(1.0, float(Window.width))
        wh = max(1.0, float(Window.height))
        if not widget:
            return 0.02, 0.14, 0.33, 0.34
        x, y = widget.to_window(*widget.pos)
        w, h = widget.size
        if w < 10 or h < 10:
            return 0.02, 0.14, 0.33, 0.34
        pad = float(dp(3))
        fx = max(0.0, (x + pad) / ww)
        fy = max(0.0, (wh - (y + h) + pad) / wh)
        fw = max(0.05, (w - pad * 2.0) / ww)
        fh = max(0.05, (h - pad * 2.0) / wh)
        return fx, fy, fw, fh

    def get_status(self):
        if self.is_embedded and self._ctrl:
            try:
                return str(self._ctrl.getStatus() or "")
            except Exception:
                return ""
        return ""

    def get_playback_state(self):
        if self.is_embedded and self._ctrl:
            try:
                return int(self._ctrl.getPlaybackState())
            except Exception:
                return 0
        return 0

    def set_infobar_hint(self, hint_text):
        if not hint_text:
            return
        self._infobar_hint = str(hint_text)
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.setInfobarHint(self._infobar_hint)
            except Exception:
                pass

    def sync_pig_widget(self, widget):
        if not self.is_embedded or not self.is_playing or not self._ctrl or not widget:
            return
        fx, fy, fw, fh = self._widget_norm_bounds(widget)
        try:
            self._ctrl.setBounds(fx, fy, fw, fh, False)
        except Exception:
            pass

    def play_pig(self, url, sref, name, widget=None):
        if not self._ensure_init():
            self._open_intent(url)
            return True, f"Otwarto w zewnętrznym odtwarzaczu: {name}"
        fx, fy, fw, fh = self._widget_norm_bounds(widget)
        self.current_sref = sref
        self.is_playing = True
        try:
            self._ctrl.play(url, fx, fy, fw, fh, False)
        except Exception as e:
            return False, f"Błąd startu PIG: {e}"
        if widget:
            Clock.schedule_once(lambda dt: self.sync_pig_widget(widget), 0.12)
        return True, f"PIG: {name} (łączenie...)"

    def play_fullscreen(self, url, sref, name, infobar_data=None):
        if not self._ensure_init():
            self._open_intent(url)
            return False, f"Otwarto w zewnętrznym odtwarzaczu: {name}"
        self.current_sref = sref
        self.is_playing = True
        try:
            self._ctrl.play(url, 0.0, 0.0, 1.0, 1.0, True)
        except Exception as e:
            return False, f"Błąd startu Fullscreen: {e}"
        if infobar_data:
            self.show_infobar_rich(infobar_data, 6.0)
        return True, f"Fullscreen: {name} (łączenie...)"

    def show_infobar_rich(self, data, duration=6.0):
        if not self.is_embedded or not self._ctrl or not data:
            return
        try:
            if self._infobar_hint:
                self._ctrl.setInfobarHint(self._infobar_hint)
            self._ctrl.showInfobarRich(
                clean_epg_text(data.get("ch_title", ""), single_line=True),
                str(data.get("now_time", "")),
                clean_epg_text(data.get("now_title", ""), single_line=True),
                int(data.get("now_begin", 0) or 0),
                int(data.get("now_dur", 0) or 0),
                str(data.get("next_time", "")),
                clean_epg_text(data.get("next_title", ""), single_line=True),
                str(data.get("next_dur_text", "")),
                str(data.get("picon_path", "")),
                str(data.get("source_tag", "ENIGMA2")),
                int(duration * 1000),
            )
        except Exception:
            pass

    def update_infobar_picon(self, path):
        if self.is_embedded and self._ctrl and path:
            try:
                self._ctrl.updateInfobarPicon(str(path))
            except Exception:
                pass

    def show_toast(self, title, subtitle, duration=2.0):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.showToast(str(title), str(subtitle), int(duration * 1000))
            except Exception:
                pass

    def toggle_infobar(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.toggleInfobar()
            except Exception:
                pass

    def is_track_menu_open(self):
        if self.is_embedded and self._ctrl:
            try:
                return bool(self._ctrl.isTrackMenuOpen())
            except Exception:
                return False
        return False

    def open_track_menu(self, tab=0):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.openTrackMenu(int(tab))
            except Exception:
                pass

    def open_custom_audio_menu(self, title_text, variants, current_idx):
        if not self.is_embedded or not self._ctrl or not variants:
            return False
        try:
            payload = json.dumps(
                [{"id": int(v.get("idx", 0)), "label": str(v.get("label", ""))} for v in variants],
                ensure_ascii=False,
            )
            self._ctrl.openCustomAudioMenu(str(title_text or "AUDIO I NAPISY"), payload, int(current_idx))
            return True
        except Exception:
            return False

    def poll_custom_audio_choice(self):
        if self.is_embedded and self._ctrl:
            try:
                return int(self._ctrl.pollCustomAudioChoice())
            except Exception:
                return -1
        return -1

    def close_track_menu(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.closeTrackMenu()
            except Exception:
                pass

    def move_track_menu(self, delta):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.moveTrackMenu(int(delta))
            except Exception:
                pass

    def toggle_track_tab(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.toggleTrackTab()
            except Exception:
                pass

    def confirm_track_menu(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.confirmTrackMenu()
            except Exception:
                pass

    def toggle_mute(self):
        self._muted = not self._muted
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.setVolume(0 if self._muted else self._volume)
            except Exception:
                pass
        return self._muted

    def change_volume(self, delta):
        self._volume = max(0, min(100, self._volume + int(delta * 100)))
        if self.is_embedded and self._ctrl and not self._muted:
            try:
                self._ctrl.setVolume(self._volume)
            except Exception:
                pass
        return self._volume

    def hide(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.hide()
            except Exception:
                pass
        self.is_playing = False
        self.current_sref = ""

    def stop(self):
        if self.is_embedded and self._ctrl:
            try:
                self._ctrl.stopAndRelease()
            except Exception:
                pass
        self.is_playing = False
        self.current_sref = ""

    def finish_app(self):
        try:
            from jnius import autoclass
            autoclass("org.kivy.android.TvVlcController").finishApp()
            return
        except Exception:
            pass
        self.stop()


# =============================================================================
# KOMPONENTY UI (ENIGMA2 SKIN)
# =============================================================================
class EnigmaFrame(BoxLayout):
    def __init__(self, bg=C_PANEL, border=C_BORDER, radius=10, lw=1.0, **kwargs):
        super().__init__(**kwargs)
        self._r = dp(radius)
        with self.canvas.before:
            self._bg_col = Color(*bg)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[self._r])
            self._bd_col = Color(*border)
            self._bd_line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, self._r), width=lw)
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *args):
        self._bg_rect.pos, self._bg_rect.size = self.pos, self.size
        self._bd_line.rounded_rectangle = (self.x, self.y, self.width, self.height, self._r)


class RedKeyIcon(Widget):
    """Wektorowa grafika klucza (czerwony = brak proxy, zielony = aktywny E2iStreamProxy)."""
    def __init__(self, glow=False, color=C_KEY_RED, **kwargs):
        super().__init__(**kwargs)
        self._glow = glow
        with self.canvas:
            if glow:
                self._halo_col = Color(color[0], color[1], color[2], 0.14)
                self._halo_fill = Ellipse(pos=self.pos, size=(0, 0))
                self._halo_bd_col = Color(color[0], color[1], color[2], 0.52)
                self._halo_bd = Line(circle=(0, 0, 1), width=dp(1.4))
            else:
                self._halo_col = None
                self._halo_bd_col = None
                self._halo_fill = None
                self._halo_bd = None
            self._key_col = Color(*color)
            self._bow = Line(circle=(0, 0, 1), width=dp(1.3))
            self._shaft = RoundedRectangle(pos=self.pos, size=(0, 0), radius=[dp(2)])
            self._tooth1 = RoundedRectangle(pos=self.pos, size=(0, 0), radius=[dp(1)])
            self._tooth2 = RoundedRectangle(pos=self.pos, size=(0, 0), radius=[dp(1)])
        self.bind(pos=self._redraw, size=self._redraw)

    def _redraw(self, *args):
        w, h = self.width, self.height
        if w < 4 or h < 4:
            if self._halo_fill is not None:
                self._halo_fill.size = (0, 0)
                self._halo_bd.circle = (0, 0, 0.1)
            self._bow.circle = (0, 0, 0.1)
            self._shaft.size = (0, 0)
            self._tooth1.size = (0, 0)
            self._tooth2.size = (0, 0)
            return

        if self._glow:
            dia = min(w, h) * 0.94
            self._halo_fill.pos = (self.center_x - dia / 2.0, self.center_y - dia / 2.0)
            self._halo_fill.size = (dia, dia)
            self._halo_bd.circle = (self.center_x, self.center_y, dia / 2.0)
            avail_w = dia * 0.72
            avail_h = dia * 0.46
        else:
            avail_w = w * 0.92
            avail_h = h * 0.68

        kw = min(avail_w, avail_h * 1.65)
        kh = kw / 1.65
        ox = self.center_x - kw / 2.0
        oy = self.center_y - kh / 2.0

        cx = ox + kw * 0.25
        cy = oy + kh * 0.56
        r_mid = max(dp(2.4), kh * 0.28)
        stroke_half = max(dp(1.1), kh * 0.085)
        self._bow.width = stroke_half
        self._bow.circle = (cx, cy, r_mid)

        sh = max(dp(2.2), stroke_half * 1.95)
        sx = cx + r_mid + stroke_half * 0.30
        ex = ox + kw * 0.96
        sw = max(dp(2.0), ex - sx)
        self._shaft.pos = (sx, cy - sh / 2.0)
        self._shaft.size = (sw, sh)
        self._shaft.radius = [sh / 2.0]

        t1_w = max(dp(2.0), kw * 0.09)
        t1_h = max(dp(3.0), kh * 0.32)
        t1_x = ex - t1_w - kw * 0.04
        t1_y = cy - sh / 2.0 - t1_h + sh * 0.25
        self._tooth1.pos = (t1_x, t1_y)
        self._tooth1.size = (t1_w, t1_h)
        self._tooth1.radius = [max(dp(0.8), t1_w * 0.25)]

        t2_w = max(dp(1.8), kw * 0.08)
        t2_h = max(dp(2.2), kh * 0.22)
        t2_x = t1_x - t2_w - kw * 0.075
        t2_y = cy - sh / 2.0 - t2_h + sh * 0.25
        self._tooth2.pos = (t2_x, t2_y)
        self._tooth2.size = (t2_w, t2_h)
        self._tooth2.radius = [max(dp(0.8), t2_w * 0.25)]

    def set_color(self, color, dim_color=None, ring_color=None):
        self._key_col.rgba = color
        if self._glow and self._halo_col is not None and self._halo_bd_col is not None:
            self._halo_col.rgba = dim_color or (color[0], color[1], color[2], 0.14)
            self._halo_bd_col.rgba = ring_color or (color[0], color[1], color[2], 0.52)


class EncryptedStreamModal(ModalView):
    """Okno informacyjne po włączeniu szyfrowanego kanału (format wtyczkowy E2iPlayer)."""
    def __init__(self, channel_name="", detail_text="", **kwargs):
        super().__init__(
            size_hint=(0.55, None),
            height=dp(430),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            background_color=(0, 0, 0, 0.72),
            **kwargs,
        )
        frame = EnigmaFrame(
            bg=(0.032, 0.036, 0.052, 0.99),
            border=C_KEY_RED,
            radius=14,
            lw=1.6,
            orientation="vertical",
            padding=(dp(24), dp(24)),
            spacing=dp(10),
        )
        frame.add_widget(make_label(
            "STREAMING SZYFROWANY", 13, C_KEY_RED, halign="center", bold=True,
            size_hint_y=None, height=dp(20), shorten=False,
        ))
        
        # Dodatkowy odstęp, aby aureola klucza nie nachodziła na napis
        frame.add_widget(Widget(size_hint_y=None, height=dp(4)))
        
        icon_wrap = BoxLayout(size_hint_y=None, height=dp(116))
        icon_wrap.add_widget(Widget())
        icon_wrap.add_widget(RedKeyIcon(glow=True, size_hint=(None, None), size=(dp(110), dp(110))))
        icon_wrap.add_widget(Widget())
        frame.add_widget(icon_wrap)
        
        ch_clean = clean_epg_text(channel_name, single_line=True)
        if ch_clean:
            frame.add_widget(make_label(
                ch_clean, 17.5, C_WHITE, halign="center", bold=True,
                size_hint_y=None, height=dp(26),
            ))
        frame.add_widget(make_label(
            "Ten streaming jest szyfrowany", 16, C_KEY_RED, halign="center", bold=True,
            size_hint_y=None, height=dp(24), shorten=False,
        ))
        info_msg = detail_text or "Włącz port E2iStreamProxy (domyślnie 8099) w Ustawieniach lub uruchom plugin na dekoderze."
        frame.add_widget(make_label(
            info_msg,
            13, C_GRAY, halign="center", valign="top", shorten=False,
            size_hint_y=None, height=dp(36),
        ))
        
        frame.add_widget(Widget(size_hint_y=None, height=dp(10)))
        
        btn_wrap = BoxLayout(size_hint_y=None, height=dp(44), padding=(dp(60), 0))
        ok_btn = PillButton(text="OK — Zamknij", accent=C_KEY_RED, font_size=14)
        ok_btn.set_tv_focus(True, danger=True)
        ok_btn.bind(on_release=lambda *a: self.dismiss())
        btn_wrap.add_widget(ok_btn)
        frame.add_widget(btn_wrap)
        self.add_widget(frame)

    def handle_key(self, key):
        if key in (13, 271, 23, 27):
            self.dismiss()
            return True
        return True


class E2iAudioVariantModal(ModalView):
    """Wybór strumienia o najwyższej rozdzielczości na liście kanałów (nie zasłania PIG)."""
    def __init__(self, channel_name, variants, current_idx, on_select, **kwargs):
        row_h = dp(42)
        list_h = min(dp(340), max(dp(90), len(variants) * (row_h + dp(5))))
        total_h = min(Window.height * 0.88, dp(155) + list_h)
        super().__init__(
            size_hint=(0.58, None),
            height=total_h,
            pos_hint={"right": 0.98, "center_y": 0.5},
            background_color=(0, 0, 0, 0.55),
            **kwargs,
        )
        self.variants = list(variants or [])
        self.on_select = on_select
        res_tag = self.variants[0].get("res_text", "") if self.variants else ""

        init_pos = 0
        for i, v in enumerate(self.variants):
            if v.get("idx") == current_idx:
                init_pos = i
                break
        self.sel_idx = init_pos
        self.rows = []

        frame = EnigmaFrame(
            bg=(0.030, 0.038, 0.058, 0.99),
            border=C_KEY_GREEN,
            radius=14,
            lw=1.6,
            orientation="vertical",
            padding=(dp(20), dp(16)),
            spacing=dp(8),
        )
        hdr_txt = f"ŚCIEŻKA AUDIO  •  {res_tag}" if res_tag else "WYBÓR ŚCIEŻKI AUDIO"
        frame.add_widget(make_label(
            hdr_txt, 13, C_KEY_GREEN, halign="center", bold=True,
            size_hint_y=None, height=dp(20), shorten=False,
        ))
        ch_clean = clean_epg_text(channel_name, single_line=True)
        if ch_clean:
            frame.add_widget(make_label(
                ch_clean, 17, C_WHITE, halign="center", bold=True,
                size_hint_y=None, height=dp(26),
            ))

        self.scroll = ScrollView(bar_width=dp(4), bar_color=C_CYAN)
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(5))
        box.bind(minimum_height=box.setter("height"))

        for i, v in enumerate(self.variants):
            active_mark = "[AKTYWNA]  " if v.get("idx") == current_idx else "   "
            btn = PillButton(
                text=f"{active_mark}{v.get('label', '')}",
                accent=C_KEY_GREEN if v.get("idx") == current_idx else C_CYAN,
                font_size=14.5,
                size_hint_y=None,
                height=row_h,
            )
            btn.lbl.halign = "left"
            btn.padding = (dp(14), dp(4))
            btn.bind(on_release=lambda *a, pos=i: self._choose(pos))
            box.add_widget(btn)
            self.rows.append(btn)

        self.scroll.add_widget(box)
        frame.add_widget(self.scroll)

        frame.add_widget(make_label(
            "Góra/Dół = wybór   •   OK = włącz   •   Wstecz = zamknij",
            12, C_MUTED, halign="center", size_hint_y=None, height=dp(20), shorten=False,
        ))
        self.add_widget(frame)
        self._refresh()

    def _refresh(self):
        for i, r in enumerate(self.rows):
            v = self.variants[i]
            is_cur = (v.get("idx") == self.variants[self.sel_idx].get("idx")) if False else (i == self.sel_idx)
            r.set_tv_focus(is_cur)
        if self.rows:
            self.scroll.scroll_to(self.rows[self.sel_idx], padding=dp(20), animate=False)

    def _choose(self, pos):
        if 0 <= pos < len(self.variants):
            chosen = self.variants[pos]
            self.dismiss()
            if self.on_select:
                self.on_select(chosen)

    def handle_key(self, key):
        if not self.rows:
            self.dismiss()
            return True
        if key == 273:
            self.sel_idx = (self.sel_idx - 1) % len(self.rows)
            self._refresh()
            return True
        if key == 274:
            self.sel_idx = (self.sel_idx + 1) % len(self.rows)
            self._refresh()
            return True
        if key in (13, 271, 23, 275):
            self._choose(self.sel_idx)
            return True
        if key in (27, 276):
            self.dismiss()
            return True
        return True


class CustomRemoteModal(ModalView):
    """Inteligentny konfigurator własnych klawiszy pilota (uczenie na żywo + rozwiązywanie konfliktów)."""
    def __init__(self, initial_keymap, on_save, **kwargs):
        super().__init__(
            size_hint=(0.78, 0.90),
            pos_hint={"center_x": 0.5, "center_y": 0.5},
            background_color=(0, 0, 0, 0.72),
            auto_dismiss=False,
            **kwargs,
        )
        self.keymap = normalize_custom_keymap(initial_keymap)
        self.on_save = on_save
        self.zone = "list"      # "list" | "buttons"
        self.sel_idx = 0
        self.btn_idx = 0        # 0=ZAPISZ, 1=BAZA ANDROID, 2=BAZA ENIGMA2, 3=ANULUJ
        self.capturing_action_id = None
        self.action_rows = []
        self.action_ids = []

        frame = EnigmaFrame(
            bg=(0.028, 0.036, 0.056, 0.99),
            border=C_CYAN,
            radius=14,
            lw=1.6,
            orientation="vertical",
            padding=(dp(18), dp(14)),
            spacing=dp(7),
        )
        frame.add_widget(make_label(
            "WŁASNE STEROWANIE PILOTEM", 17.5, C_CYAN, halign="center", bold=True,
            size_hint_y=None, height=dp(26), shorten=False,
        ))
        self.banner_lbl = make_label(
            "Wybierz funkcję i naciśnij OK, aby przypisać klawisz z pilota  |  DEL = wyczyść  |  WSTECZ = zamknij",
            12.5, C_GRAY, halign="center", size_hint_y=None, height=dp(22), shorten=False,
        )
        frame.add_widget(self.banner_lbl)

        self.scroll = ScrollView(bar_width=dp(5), bar_color=C_CYAN, do_scroll_x=False)
        box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4), padding=(0, dp(2), dp(6), dp(2)))
        box.bind(minimum_height=box.setter("height"))

        last_grp = None
        for aid, grp, title, _short in CUSTOM_REMOTE_ACTIONS:
            if grp != last_grp:
                last_grp = grp
                sec_title = "──  PEŁNY EKRAN (OGLĄDANIE TV)  ──" if grp == "player" else "──  LISTA KANAŁÓW  ──"
                box.add_widget(make_label(
                    sec_title, 12, C_MINT if grp == "player" else C_CYAN, halign="center", bold=True,
                    size_hint_y=None, height=dp(22), shorten=False,
                ))
            row_idx = len(self.action_ids)
            row = self._make_action_row(row_idx, aid, title)
            box.add_widget(row)
            self.action_rows.append(row)
            self.action_ids.append(aid)

        self.scroll.add_widget(box)
        frame.add_widget(self.scroll)

        btn_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(40), spacing=dp(8))
        self.btn_save = PillButton(text="ZAPISZ", accent=C_MINT, font_size=13.5)
        self.btn_save.bind(on_release=lambda *a: self._save_and_close())
        self.btn_android = PillButton(text="Baza: Android", accent=C_CYAN, font_size=13)
        self.btn_android.bind(on_release=lambda *a: self._load_preset("android"))
        self.btn_enigma2 = PillButton(text="Baza: Enigma2", accent=(0.92, 0.78, 0.22, 1), font_size=13)
        self.btn_enigma2.bind(on_release=lambda *a: self._load_preset("enigma2"))
        self.btn_cancel = PillButton(text="ANULUJ", accent=C_MUTED, font_size=13.5)
        self.btn_cancel.bind(on_release=lambda *a: self.dismiss())
        self.bottom_btns = [self.btn_save, self.btn_android, self.btn_enigma2, self.btn_cancel]
        for b in self.bottom_btns:
            btn_row.add_widget(b)
        frame.add_widget(btn_row)

        self.add_widget(frame)
        self.bind(on_dismiss=self._on_modal_dismiss)
        self._refresh_ui()

    def _make_action_row(self, idx, aid, title):
        row = PillButton(text="", accent=C_CYAN, font_size=13.5, size_hint_y=None, height=dp(38))
        row.remove_widget(row.lbl)
        row.orientation = "horizontal"
        row.padding = (dp(12), dp(4))
        row.spacing = dp(8)
        row._title_lbl = make_label(title, 13.5, C_WHITE, bold=False)
        row._key_lbl = make_label("", 13.5, C_CYAN, halign="right", bold=True, size_hint_x=None, width=dp(155), shorten=False)
        row.add_widget(row._title_lbl)
        row.add_widget(row._key_lbl)
        row.bind(on_release=lambda *a, i=idx: self._on_row_click(i))
        return row

    def is_capturing(self):
        return self.capturing_action_id is not None

    def _set_capture(self, aid):
        self.capturing_action_id = aid
        app = App.get_running_app()
        if app and hasattr(app, "set_android_key_capture"):
            app.set_android_key_capture(aid is not None)
        if aid is not None:
            meta = CUSTOM_ACTION_META.get(aid, {})
            self.banner_lbl.color = (1.0, 0.84, 0.28, 1)
            self.banner_lbl.text = f"NASŁUCHIWANIE: Naciśnij klawisz na pilocie dla [{meta.get('title', aid)}]  (WSTECZ = anuluj)"
        self._refresh_ui()

    def _on_modal_dismiss(self, *args):
        self.capturing_action_id = None
        app = App.get_running_app()
        if app and hasattr(app, "set_android_key_capture"):
            app.set_android_key_capture(False)

    def _on_row_click(self, idx):
        self.zone = "list"
        self.sel_idx = idx
        self._set_capture(self.action_ids[idx])

    def _load_preset(self, preset_name):
        if preset_name == "enigma2":
            self.keymap = dict(DEFAULT_CUSTOM_KEYMAP_ENIGMA2)
            self.banner_lbl.color = C_MINT
            self.banner_lbl.text = "Załadowano bazowy układ: Enigma2. Możesz dostosować wybrane klawisze i nacisnąć ZAPISZ."
        else:
            self.keymap = dict(DEFAULT_CUSTOM_KEYMAP_ANDROID)
            self.banner_lbl.color = C_CYAN
            self.banner_lbl.text = "Załadowano bazowy układ: Android. Możesz dostosować wybrane klawisze i nacisnąć ZAPISZ."
        self._refresh_ui()

    def _save_and_close(self):
        if not (self.keymap.get("list_settings") or self.keymap.get("list_bouquets")):
            # Bez żadnego z tych klawiszy z listy kanałów nie dałoby się wrócić do Ustawień
            self.banner_lbl.color = C_ERROR
            self.banner_lbl.text = "Przypisz klawisz do „Lista: Konfiguracja dekodera” lub „Lista: Bukiety i Ustawienia”."
            return
        self._set_capture(None)
        self.dismiss()
        if self.on_save:
            self.on_save(dict(self.keymap))

    def on_captured_key(self, key_id):
        aid = self.capturing_action_id
        if not aid:
            return False
        if not key_id or key_id == "BACK":
            self._set_capture(None)
            self.banner_lbl.color = C_GRAY
            self.banner_lbl.text = "Anulowano przypisywanie klawisza."
            return True

        target_group = CUSTOM_ACTION_META[aid]["group"]
        cleared_titles = []
        for other_aid, other_kid in list(self.keymap.items()):
            if other_aid != aid and other_kid == key_id:
                if CUSTOM_ACTION_META.get(other_aid, {}).get("group") == target_group:
                    self.keymap[other_aid] = ""
                    cleared_titles.append(CUSTOM_ACTION_META[other_aid]["title"])

        self.keymap[aid] = key_id
        self._set_capture(None)
        lbl = key_id_to_label(key_id)
        self.banner_lbl.color = C_MINT
        if cleared_titles:
            self.banner_lbl.text = f"Przypisano [{lbl}]  (przeniesiono z: {cleared_titles[0]})"
        else:
            self.banner_lbl.text = f"Przypisano [{lbl}] do: {CUSTOM_ACTION_META[aid]['title']}"
        return True

    def _clear_selected(self):
        if self.zone == "list" and 0 <= self.sel_idx < len(self.action_ids):
            aid = self.action_ids[self.sel_idx]
            self.keymap[aid] = ""
            self.banner_lbl.color = C_GRAY
            self.banner_lbl.text = f"Wyczyszczono przypisanie dla: {CUSTOM_ACTION_META[aid]['title']}"
            self._refresh_ui()

    def _refresh_ui(self):
        for i, row in enumerate(self.action_rows):
            aid = self.action_ids[i]
            kid = self.keymap.get(aid, "")
            is_cap = (self.capturing_action_id == aid)
            is_foc = (self.zone == "list" and i == self.sel_idx)
            if is_cap:
                row._bg_col.rgba = (0.36, 0.28, 0.06, 0.98)
                row._bd_col.rgba = (1.0, 0.82, 0.25, 1)
                row._bd_line.width = 2.0
                row._acc_col.rgba = (1.0, 0.82, 0.25, 1)
                row._title_lbl.color = (1, 1, 1, 1)
                row._key_lbl.color = (1.0, 0.88, 0.40, 1)
                row._key_lbl.text = "[NACIŚNIJ KLAWISZ...]"
            elif is_foc:
                row._bg_col.rgba = C_FOCUS_BG
                row._bd_col.rgba = C_CYAN
                row._bd_line.width = 1.9
                row._acc_col.rgba = C_CYAN
                row._title_lbl.color = (1, 1, 1, 1)
                row._key_lbl.color = (1, 1, 1, 1)
                row._key_lbl.text = f"[{key_id_to_label(kid)}]"
            else:
                row._bg_col.rgba = (0.06, 0.078, 0.11, 0.90)
                row._bd_col.rgba = (0.24, 0.29, 0.36, 0.55)
                row._bd_line.width = 1.0
                row._acc_col.rgba = C_MINT if kid else (0.3, 0.34, 0.4, 0.4)
                row._title_lbl.color = C_WHITE
                row._key_lbl.color = C_MINT if kid else C_MUTED
                row._key_lbl.text = key_id_to_label(kid)

        for j, b in enumerate(self.bottom_btns):
            b.set_tv_focus(self.zone == "buttons" and j == self.btn_idx, danger=(j == 3))

        if self.zone == "list" and self.action_rows:
            self.scroll.scroll_to(self.action_rows[self.sel_idx], padding=dp(24), animate=False)

    def handle_key(self, key):
        if self.capturing_action_id is not None:
            return self.on_captured_key(kivy_key_to_key_id(key))

        if key == 8:
            self._clear_selected()
            return True

        if self.zone == "list":
            if key == 273:
                if self.sel_idx > 0:
                    self.sel_idx -= 1
                else:
                    self.zone = "buttons"
                    self.btn_idx = 0
                self._refresh_ui()
                return True
            if key == 274:
                if self.sel_idx < len(self.action_rows) - 1:
                    self.sel_idx += 1
                else:
                    self.zone = "buttons"
                    self.btn_idx = 0
                self._refresh_ui()
                return True
            if key in (13, 271, 23, 275):
                self._set_capture(self.action_ids[self.sel_idx])
                return True
            if key == 27:
                self.dismiss()
                return True
        else:
            if key == 273:
                self.zone = "list"
                self.sel_idx = len(self.action_rows) - 1
                self._refresh_ui()
                return True
            if key == 274:
                self.zone = "list"
                self.sel_idx = 0
                self._refresh_ui()
                return True
            if key == 276:
                self.btn_idx = (self.btn_idx - 1) % len(self.bottom_btns)
                self._refresh_ui()
                return True
            if key == 275:
                self.btn_idx = (self.btn_idx + 1) % len(self.bottom_btns)
                self._refresh_ui()
                return True
            if key in (13, 271, 23):
                if self.btn_idx == 0:
                    self._save_and_close()
                elif self.btn_idx == 1:
                    self._load_preset("android")
                elif self.btn_idx == 2:
                    self._load_preset("enigma2")
                else:
                    self.dismiss()
                return True
            if key == 27:
                self.dismiss()
                return True
        return True


class UpdateConfirmModal(ModalView):
    """Okno pytające o zgodę na aktualizację aplikacji (pełna obsługa pilota)."""
    def __init__(self, new_version, on_confirm, **kwargs):
        super().__init__(
            size_hint=(0.56, None),
            height=dp(300),
            pos_hint={"right": 0.97, "center_y": 0.5},
            background_color=(0, 0, 0, 0.55),
            **kwargs,
        )
        self.on_confirm = on_confirm
        self.sel_idx = 0

        frame = EnigmaFrame(
            bg=(0.032, 0.036, 0.052, 0.99),
            border=C_CYAN,
            radius=14,
            lw=1.6,
            orientation="vertical",
            padding=(dp(24), dp(20)),
            spacing=dp(12),
        )
        frame.add_widget(make_label(
            "DOSTĘPNA AKTUALIZACJA", 18, C_CYAN, halign="center", bold=True,
            size_hint_y=None, height=dp(30), shorten=False,
        ))
        frame.add_widget(make_label(
            f"Nowa wersja: v{new_version}\nObecna wersja: v{APP_VERSION}",
            15, C_WHITE, halign="center", bold=True,
            size_hint_y=None, height=dp(50), shorten=False,
        ))
        frame.add_widget(make_label(
            "Czy chcesz pobrać i zainstalować aktualizację?",
            14, C_GRAY, halign="center",
            size_hint_y=None, height=dp(28), shorten=False,
        ))
        frame.add_widget(Widget(size_hint_y=1))

        btn_row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(16), padding=(dp(24), 0))
        self.btn_yes = PillButton(text="Aktualizuj", accent=C_MINT, font_size=14.5)
        self.btn_yes.bind(on_release=lambda *a: self._confirm())
        self.btn_no = PillButton(text="Anuluj", accent=C_MUTED, font_size=14.5)
        self.btn_no.bind(on_release=lambda *a: self.dismiss())
        btn_row.add_widget(self.btn_yes)
        btn_row.add_widget(self.btn_no)
        frame.add_widget(btn_row)

        frame.add_widget(make_label(
            "◄► wybór  •  OK zatwierdź  •  WSTECZ anuluj",
            11.5, C_MUTED, halign="center", size_hint_y=None, height=dp(18), shorten=False,
        ))
        self.add_widget(frame)
        self._refresh_focus()

    def _refresh_focus(self):
        self.btn_yes.set_tv_focus(self.sel_idx == 0)
        self.btn_no.set_tv_focus(self.sel_idx == 1)

    def _confirm(self):
        self.dismiss()
        if self.on_confirm:
            self.on_confirm()

    def handle_key(self, key):
        if key in (275, 276):
            self.sel_idx = 1 - self.sel_idx
            self._refresh_focus()
            return True
        if key in (13, 271, 23):
            if self.sel_idx == 0:
                self._confirm()
            else:
                self.dismiss()
            return True
        if key == 27:
            self.dismiss()
            return True
        return True


class GradientProgressBar(Widget):
    def __init__(self, framed=True, **kwargs):
        super().__init__(**kwargs)
        self._progress = 0.0
        self._visible_bar = True
        self._framed = framed
        with self.canvas:
            self._bg_col = Color(0.08, 0.09, 0.12, 0.9 if framed else 0.45)
            self._bg_rect = Rectangle(pos=self.pos, size=self.size)
            self._fg_col = Color(1, 1, 1, 1)
            self._fg_rect = Rectangle(texture=get_rainbow_texture(), pos=self.pos, size=(0, self.height))
            self._bd_col = Color(0.55, 0.60, 0.68, 0.85 if framed else 0.0)
            self._bd_line = Line(rectangle=(self.x, self.y, self.width, self.height), width=1.0)
        self.bind(pos=self._redraw, size=self._redraw)

    def set_progress(self, value, visible=True):
        self._visible_bar = visible
        self._progress = max(0.0, min(1.0, float(value)))
        self._redraw()

    def _redraw(self, *args):
        if not self._visible_bar:
            self._bg_col.a = self._fg_col.a = self._bd_col.a = 0
            return
        self._bg_col.a = 0.9 if self._framed else 0.45
        self._fg_col.a = 1.0
        self._bd_col.a = 0.85 if self._framed else 0.0
        pad = dp(1.5) if self._framed else 0
        iw, ih = max(0.0, self.width - pad * 2), max(0.0, self.height - pad * 2)
        fw = iw * self._progress
        self._bg_rect.pos, self._bg_rect.size = self.pos, self.size
        self._fg_rect.pos, self._fg_rect.size = (self.x + pad, self.y + pad), (fw, ih)
        p = max(0.01, self._progress) if fw > 0 else 0.0
        self._fg_rect.tex_coords = (0, 0, p, 0, p, 1, 0, 1)
        self._bd_line.rectangle = (self.x, self.y, self.width, self.height)


class LoadingSpinnerWidget(Widget):
    """Płynnie obracające się kółko ładowania rysowane natywnie na Canvas Kivy."""
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._angle = 0.0
        with self.canvas:
            Color(0.22, 0.30, 0.40, 0.55)
            self._track = Line(circle=(0, 0, dp(22), 0, 360), width=dp(3))
            Color(*C_CYAN)
            self._arc = Line(circle=(0, 0, dp(22), 0, 110), width=dp(3.4))
            Color(*C_MINT)
            self._arc2 = Line(circle=(0, 0, dp(14), 180, 260), width=dp(2.4))
        self.bind(pos=self._redraw, size=self._redraw)

    def advance(self, step=18.0):
        self._angle = (self._angle + step) % 360.0
        self._redraw()

    def _redraw(self, *args):
        cx, cy = self.center_x, self.center_y
        r = max(dp(12), min(self.width, self.height) * 0.38)
        self._track.circle = (cx, cy, r, 0, 360)
        self._arc.circle = (cx, cy, r, self._angle, self._angle + 115.0)
        self._arc2.circle = (cx, cy, r * 0.62, 360.0 - self._angle, 360.0 - self._angle + 90.0)


class LoadingPanel(BoxLayout):
    """Panel ładowania z obracającym się kółkiem i wędrującymi kropkami."""
    def __init__(self, base_text="Pobieram EPG z dekodera", **kwargs):
        super().__init__(orientation="vertical", spacing=dp(10), padding=(dp(20), dp(24)), **kwargs)
        self._base_text = base_text
        self._tick_count = 0
        self._ev = None

        self.add_widget(Widget(size_hint_y=1))
        self.spinner = LoadingSpinnerWidget(size_hint=(None, None), size=(dp(58), dp(58)), pos_hint={"center_x": 0.5})
        self.add_widget(self.spinner)
        self.msg_lbl = make_label(f"{base_text} .", 16.5, C_CYAN, halign="center", bold=True,
                                  size_hint_y=None, height=dp(28), shorten=False)
        self.add_widget(self.msg_lbl)
        self.sub_lbl = make_label("Proszę czekać — ładowanie przewodnika z OpenWebif", 12.5, C_MUTED,
                                  halign="center", size_hint_y=None, height=dp(20), shorten=False)
        self.add_widget(self.sub_lbl)
        self.add_widget(Widget(size_hint_y=1))

    def start(self, text=None):
        if text:
            self._base_text = text
        self._tick_count = 0
        self._update_dots()
        if self._ev is None:
            self._ev = Clock.schedule_interval(self._on_tick, 0.08)

    def stop(self):
        if self._ev is not None:
            self._ev.cancel()
            self._ev = None

    def _update_dots(self):
        phase = (self._tick_count // 4) % 4
        dots = "." * phase if phase > 0 else ""
        self.msg_lbl.text = f"{self._base_text} {dots}".rstrip()

    def _on_tick(self, dt):
        self._tick_count += 1
        self.spinner.advance(16.0)
        if self._tick_count % 4 == 0:
            self._update_dots()


class PillButton(ButtonBehavior, BoxLayout):
    def __init__(self, text, accent=C_CYAN, underline=False, font_size=14, **kwargs):
        super().__init__(**kwargs)
        self._underline = underline
        self._default_accent = accent
        self.padding = (dp(10), dp(4))
        with self.canvas.before:
            self._bg_col = Color(0.07, 0.08, 0.11, 0.95 if not underline else 0.0)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
            self._bd_col = Color(0.32, 0.36, 0.42, 0.7 if not underline else 0.0)
            self._bd_line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(7)), width=1.0)
            self._acc_col = Color(*accent)
            self._acc_rect = Rectangle(pos=self.pos, size=(0, 0))
        self.bind(pos=self._redraw, size=self._redraw)
        self.lbl = make_label(text, font_size=font_size, halign="center", bold=not underline, shorten=False)
        self.add_widget(self.lbl)

    def set_tv_focus(self, focused, danger=False):
        if focused:
            self._bg_col.rgba = (0.56, 0.13, 0.15, 0.98) if danger else C_FOCUS_BG
            self._bd_col.rgba = C_ERROR if danger else C_CYAN
            self._bd_line.width = 2.0
            self._acc_col.rgba = C_ERROR if danger else C_CYAN
            self.lbl.color = (1, 1, 1, 1)
        else:
            self._bg_col.rgba = (0.07, 0.08, 0.11, 0.95 if not self._underline else 0.0)
            self._bd_col.rgba = (0.32, 0.36, 0.42, 0.7 if not self._underline else 0.0)
            self._bd_line.width = 1.0
            self._acc_col.rgba = self._default_accent
            self.lbl.color = C_WHITE

    def _redraw(self, *args):
        self._bg_rect.pos, self._bg_rect.size = self.pos, self.size
        self._bd_line.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(7))
        if self._underline:
            bw = min(self.width * 0.72, dp(96))
            self._acc_rect.pos = (self.center_x - bw / 2, self.y + dp(1))
            self._acc_rect.size = (bw, dp(2.5))
        else:
            self._acc_rect.pos = (self.x + dp(3), self.y + dp(5))
            self._acc_rect.size = (dp(2.5), max(0, self.height - dp(10)))


class TVSettingField(ButtonBehavior, BoxLayout):
    """Pole konfiguracji przyjazne pilotowi Android TV z wyraźnym fokusem i wskaźnikiem edycji."""
    def __init__(self, title, value, hint="", empty_placeholder="", is_password=False, **kwargs):
        super().__init__(orientation="vertical", padding=(dp(10), dp(2)), spacing=dp(0), **kwargs)
        self._value = value
        self._empty_placeholder = empty_placeholder
        self._is_password = is_password
        self._focused = False
        self._editing = False
        with self.canvas.before:
            self._bg_col = Color(0.07, 0.09, 0.13, 0.95)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
            self._bd_col = Color(0.28, 0.33, 0.40, 0.75)
            self._bd_line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(7)), width=1.0)
        self.bind(pos=self._redraw, size=self._redraw)

        top = BoxLayout(size_hint_y=None, height=dp(18))
        self.title_lbl = make_label(title, 12.5, C_GRAY, bold=True)
        hint_w = dp(145) if len(hint or "") > 16 else dp(96)
        self.hint_lbl = make_label(hint, 9.5, C_MUTED, halign="right", size_hint_x=None, width=hint_w)
        top.add_widget(self.title_lbl)
        self.hint_lbl.text = ""
        self.hint_lbl.width = 0
        self.hint_lbl.opacity = 0
        top.add_widget(self.hint_lbl)
        self.add_widget(top)

        self.val_lbl = make_label("", 16, C_WHITE, bold=True)
        self.add_widget(self.val_lbl)
        self._refresh_visual()

    def _redraw(self, *args):
        self._bg_rect.pos, self._bg_rect.size = self.pos, self.size
        self._bd_line.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(7))

    @property
    def text(self):
        return self._value

    @text.setter
    def text(self, val):
        self._value = str(val)
        self._refresh_visual()

    def set_state(self, focused, editing):
        self._focused = focused
        self._editing = editing
        self._refresh_visual()

    def _display_text(self):
        if self._editing:
            if self._is_password:
                return "\u2022" * len(self._value) + "_"
            return self._value + "_"
        if not self._value:
            return self._empty_placeholder
        if self._is_password:
            return "•" * len(self._value)
        return self._value

    def _refresh_visual(self):
        shown = self._display_text()
        is_placeholder = (not self._editing and not self._value and bool(self._empty_placeholder))
        if self._focused:
            self._bg_col.rgba = (0.11, 0.27, 0.44, 0.98)
            self._bd_col.rgba = C_CYAN
            self._bd_line.width = 1.9
            self.title_lbl.color = C_CYAN
            self.val_lbl.color = C_GRAY if is_placeholder else (1, 1, 1, 1)
            self.val_lbl.text = shown
        elif self._editing:
            self._bg_col.rgba = (0.07, 0.16, 0.24, 0.96)
            self._bd_col.rgba = C_MINT
            self._bd_line.width = 1.6
            self.title_lbl.color = C_MINT
            self.val_lbl.color = (1, 1, 1, 1)
            self.val_lbl.text = shown
        else:
            self._bg_col.rgba = (0.065, 0.082, 0.115, 0.95)
            self._bd_col.rgba = (0.26, 0.31, 0.38, 0.65)
            self._bd_line.width = 1.0
            self.title_lbl.color = C_GRAY
            self.val_lbl.color = C_MUTED if is_placeholder else C_WHITE
            self.val_lbl.text = shown


class TVCheckboxField(ButtonBehavior, BoxLayout):
    """Checkbox przyjazny pilotowi Android TV."""
    def __init__(self, title, checked=False, hint="[OK/◄►]", **kwargs):
        super().__init__(orientation="horizontal", padding=(dp(10), dp(4)), spacing=dp(8), **kwargs)
        self._checked = bool(checked)
        self._focused = False
        with self.canvas.before:
            self._bg_col = Color(0.065, 0.082, 0.115, 0.95)
            self._bg_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(7)])
            self._bd_col = Color(0.26, 0.31, 0.38, 0.65)
            self._bd_line = Line(rounded_rectangle=(self.x, self.y, self.width, self.height, dp(7)), width=1.0)
        self.bind(pos=self._redraw, size=self._redraw)

        self.box_lbl = make_label("[  ]", 14.5, C_MUTED, halign="center", bold=True,
                                  size_hint_x=None, width=dp(32), shorten=False)
        self.title_lbl = make_label(title, 12, C_WHITE, bold=True)
        self.state_lbl = make_label("", 11, C_MUTED, halign="right", bold=True,
                                    size_hint_x=None, width=dp(122), shorten=False)
        self._hint = hint
        self.add_widget(self.box_lbl)
        self.add_widget(self.title_lbl)
        self.add_widget(self.state_lbl)
        self._refresh_visual()

    def _redraw(self, *args):
        self._bg_rect.pos, self._bg_rect.size = self.pos, self.size
        self._bd_line.rounded_rectangle = (self.x, self.y, self.width, self.height, dp(7))

    @property
    def checked(self):
        return self._checked

    @checked.setter
    def checked(self, val):
        self._checked = bool(val)
        self._refresh_visual()

    def toggle(self):
        self._checked = not self._checked
        self._refresh_visual()

    def set_state(self, focused, editing=False):
        self._focused = focused
        self._refresh_visual()

    def _refresh_visual(self):
        if self._checked:
            self.box_lbl.text = '[X]'
            self.box_lbl.color = C_MINT
            self.state_lbl.text = 'WŁĄCZONA'
            self.state_lbl.color = C_MINT
        else:
            self.box_lbl.text = '[ ]'
            self.box_lbl.color = C_MUTED
            self.state_lbl.text = 'WYŁĄCZONA'
            self.state_lbl.color = C_GRAY if self._focused else C_MUTED
        if self._focused:
            self._bg_col.rgba = (0.11, 0.27, 0.44, 0.98)
            self._bd_col.rgba = C_CYAN
            self._bd_line.width = 1.9
            self.title_lbl.color = (1, 1, 1, 1)
        else:
            self._bg_col.rgba = (0.065, 0.082, 0.115, 0.95)
            self._bd_col.rgba = (0.26, 0.31, 0.38, 0.65)
            self._bd_line.width = 1.0
            self.title_lbl.color = C_WHITE


class PiconManager:
    """Asynchroniczne pobieranie i cache'owanie pikon z /usr/share/enigma2/picon (z obsługą Basic Auth)."""
    def __init__(self, cache_dir):
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        self.executor = ThreadPoolExecutor(max_workers=6)
        self.textures, self.file_paths, self.missing, self.pending = {}, {}, set(), {}
        self.ip, self.web_port, self.picon_dir = "", "80", DEFAULT_PICON_DIR
        self.username, self.password = "", ""

    def configure(self, ip, web_port, picon_dir, username="", password=""):
        pdir = (picon_dir or DEFAULT_PICON_DIR).rstrip("/")
        u = (username or "").strip()
        pw = password or ""
        if (ip, web_port, pdir, u, pw) != (self.ip, self.web_port, self.picon_dir, self.username, self.password):
            self.ip, self.web_port, self.picon_dir = ip, web_port, pdir
            self.username, self.password = u, pw
            self.missing.clear()

    @staticmethod
    def _candidate_names(sref, channel_name=""):
        names = []
        if sref:
            parts = sref.strip().split(":")
            if len(parts) >= 10:
                names.append("_".join(parts[:10]))
                if parts[0] != "1":
                    names.append("1_" + "_".join(parts[1:10]))
                    names.append("1_0_1_" + "_".join(parts[3:10]))
                    if parts[2] != "19":
                        names.append("1_0_19_" + "_".join(parts[3:10]))
            else:
                cleaned = sref.strip().rstrip(":").replace(":", "_")
                if cleaned:
                    names.append(cleaned)
            e2i_nid = extract_e2iplayer_name_id(sref)
            if e2i_nid:
                names.append(e2i_nid)
        
        if channel_name:
            # Zastąpienie znaków specjalnych
            cn_raw = channel_name.strip()
            cn_raw = cn_raw.replace("&", "and").replace("+", "plus")
            
            # Translacja polskich i innych znaków
            trans_map = str.maketrans(
                "ąćęłńóśźżĄĆĘŁŃÓŚŹŻçÇñÑ",
                "acelnoszzACELNOSZZcCnN"
            )
            cn_trans = cn_raw.translate(trans_map)
            
            # Czyszczenie (tylko litery i cyfry)
            snp_trans = re.sub(r"[^a-zA-Z0-9]+", "", cn_trans).lower()
            snp_raw = re.sub(r"[^a-zA-Z0-9]+", "", cn_raw).lower()
            
            # Dodawanie wariantów
            for base in [snp_trans, snp_raw]:
                if base:
                    names.append(base)
                    # Fallback bez "hd" na końcu
                    if base.endswith("hd"):
                        names.append(base[:-2])

        # Nazwy trafiają do ścieżki pliku cache i do URL-a — odrzuć wszystko poza bezpiecznymi znakami
        names = [n for n in names if re.fullmatch(r"[A-Za-z0-9_\-]+", n)]
        return list(dict.fromkeys(names))

    def get_cached_path(self, sref, channel_name=""):
        if not sref:
            return ""
        if sref in self.file_paths and os.path.exists(self.file_paths[sref]):
            return self.file_paths[sref]
        cands = self._candidate_names(sref, channel_name)
        if cands:
            cf = os.path.join(self.cache_dir, f"{cands[0]}.png")
            if os.path.exists(cf):
                self.file_paths[sref] = cf
                return cf
        return ""

    def get_picon(self, sref, channel_name, callback):
        if not sref:
            return callback(sref, None)
        if sref in self.textures:
            return callback(sref, self.textures[sref])
        if sref in self.missing:
            return callback(sref, None)
        if sref in self.pending:
            self.pending[sref].append(callback)
            return
        self.pending[sref] = [callback]
        self.executor.submit(self._worker, sref, channel_name)

    def _worker(self, sref, channel_name):
        cands = self._candidate_names(sref, channel_name)
        if not cands:
            return Clock.schedule_once(lambda dt: self._finish(sref, None, ""))

        cache_file = os.path.join(self.cache_dir, f"{cands[0]}.png")
        raw = None
        if os.path.exists(cache_file):
            try:
                with open(cache_file, "rb") as f:
                    raw = f.read()
            except Exception:
                raw = None

        if not raw and self.ip:
            urls = [f"http://{self.ip}:{self.web_port}/picon/{c}.png" for c in cands]
            for c in cands[:2]:
                p1 = urllib.parse.quote(f"{self.picon_dir}/{c}.png", safe="/")
                urls.append(f"http://{self.ip}:{self.web_port}/file?file={p1}")
                if self.picon_dir != DEFAULT_PICON_DIR:
                    p2 = urllib.parse.quote(f"{DEFAULT_PICON_DIR}/{c}.png", safe="/")
                    urls.append(f"http://{self.ip}:{self.web_port}/file?file={p2}")
            hdrs = build_auth_headers(self.username, self.password)
            for url in urls:
                try:
                    req = urllib.request.Request(url, headers=hdrs)
                    with urllib.request.urlopen(req, timeout=2.5) as resp:
                        data = resp.read()
                        if data and data[:8] == b"\x89PNG\r\n\x1a\n":
                            raw = data
                            try:
                                with open(cache_file, "wb") as f:
                                    f.write(raw)
                            except Exception:
                                pass
                            break
                except Exception:
                    continue

        Clock.schedule_once(lambda dt: self._finish(sref, raw, cache_file if raw else ""))

    def _finish(self, sref, raw, fpath):
        tex = None
        if raw:
            try:
                tex = CoreImage(io.BytesIO(raw), ext="png").texture
                self.textures[sref] = tex
                if fpath and os.path.exists(fpath):
                    self.file_paths[sref] = fpath
            except Exception:
                tex = None
        if tex is None:
            self.missing.add(sref)
        for cb in self.pending.pop(sref, []):
            cb(sref, tex)

    def shutdown(self):
        self.executor.shutdown(wait=False)


class ChannelRowWidget(ButtonBehavior, BoxLayout):
    def __init__(self, slot_idx, on_slot_click, **kwargs):
        super().__init__(orientation="horizontal", **kwargs)
        self.slot_idx, self.on_slot_click = slot_idx, on_slot_click
        self.current_sref, self.is_marker = "", False
        self.padding, self.spacing = (dp(8), dp(2)), dp(8)

        with self.canvas.before:
            self._sel_col = Color(0, 0, 0, 0)
            self._sel_rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(5)])
            self._line_col = Color(0, 0, 0, 0)
            self._top_line = Rectangle(pos=self.pos, size=(self.width, dp(1)))
            self._bot_line = Rectangle(pos=self.pos, size=(self.width, dp(1)))
        self.bind(pos=self._redraw, size=self._redraw)

        self.num_lbl = make_label("", 14.5, halign="right", size_hint_x=None, width=dp(24), shorten=False)
        self.add_widget(self.num_lbl)

        self.bar_wrap = BoxLayout(size_hint_x=None, width=dp(28))
        self.progress = GradientProgressBar(framed=False, size_hint_y=None, height=dp(6), pos_hint={"center_y": 0.5})
        self.bar_wrap.add_widget(self.progress)
        self.add_widget(self.bar_wrap)

        self.picon_wrap = BoxLayout(size_hint_x=None, width=dp(56))
        self.picon_img = Image(allow_stretch=True, keep_ratio=True, opacity=0)
        self.picon_wrap.add_widget(self.picon_img)
        self.add_widget(self.picon_wrap)

        self.name_wrap = BoxLayout(orientation="horizontal", spacing=0, padding=(dp(6), 0, 0, 0))
        self.key_icon = RedKeyIcon(glow=False, size_hint_x=None, width=0, opacity=0)
        self.text_lbl = make_label("", 17, markup=True)
        self.name_wrap.add_widget(self.key_icon)
        from kivy.graphics import Ellipse

        self.live_widget = Widget(size_hint_x=None, width=0, opacity=0)

        with self.live_widget.canvas:
            Color(0.298, 0.878, 0.541, 1)
            self._live_circle = Ellipse(size=(dp(7), dp(7)))

        self.live_widget.bind(
            pos=self._redraw_live_dot,
            size=self._redraw_live_dot
        )

        self.name_wrap.add_widget(self.live_widget)
        self.name_wrap.add_widget(self.text_lbl)
        self.add_widget(self.name_wrap)

    def _redraw(self, *args):
        self._sel_rect.pos, self._sel_rect.size = self.pos, self.size
        w = max(0, self.width - dp(8))
        self._top_line.pos, self._top_line.size = (self.x + dp(4), self.top - dp(1)), (w, dp(1))
        self._bot_line.pos, self._bot_line.size = (self.x + dp(4), self.y), (w, dp(1))

    def _redraw_live_dot(self, *args):
        self._live_circle.pos = (
            self.live_widget.center_x - dp(3.5),
            self.live_widget.center_y - dp(3.5)
        )

    def _set_live_dot(self, active):
        self.live_widget.width = dp(14) if active else 0
        self.live_widget.opacity = 1 if active else 0
        self._redraw_live_dot()

    def on_release(self):
        if not self.is_marker and self.current_sref:
            self.on_slot_click(self.slot_idx)

    def _set_key_icon(self, mode):
        if mode == "green":
            self.key_icon.set_color(C_KEY_GREEN, C_KEY_GREEN_DIM, C_KEY_GREEN_RING)
            self.key_icon.width = dp(22)
            self.key_icon.opacity = 1
            self.name_wrap.spacing = dp(6)
        elif mode == "red":
            self.key_icon.set_color(C_KEY_RED, C_KEY_RED_DIM, C_KEY_RED_RING)
            self.key_icon.width = dp(22)
            self.key_icon.opacity = 1
            self.name_wrap.spacing = dp(6)
        else:
            self.key_icon.width = 0
            self.key_icon.opacity = 0
            self.name_wrap.spacing = 0

    def bind_empty(self):
        self._set_live_dot(False)
        self.current_sref, self.is_marker = "", False
        self.num_lbl.text = self.text_lbl.text = ""
        self.progress.set_progress(0.0, visible=False)
        self.picon_wrap.width, self.picon_wrap.opacity = 0, 0
        self.picon_img.texture, self.picon_img.opacity = None, 0
        self._set_selected(False)
        self._set_key_icon("none")

    def bind_marker(self, title):
        self._set_live_dot(False)
        self.current_sref, self.is_marker = "", True
        self.num_lbl.text, self.num_lbl.width = "", dp(6)
        self.bar_wrap.width, self.bar_wrap.opacity = 0, 0
        self.progress.set_progress(0.0, visible=False)
        self.picon_wrap.width, self.picon_wrap.opacity = 0, 0
        self.picon_img.texture, self.picon_img.opacity = None, 0
        t = escape_markup(clean_epg_text(title, single_line=True))
        if not t.startswith("---"):
            t = f"--- {t} ---"
        self.text_lbl.text = f"[color=#66C7F5]»[/color]  [color=#B8C6D6][b]{t}[/b][/color]"
        self._set_selected(False)
        self._set_key_icon("none")

    def bind_channel(self, item, selected, epg_event, picon_manager, is_live=False, is_blocked=None, key_mode=None):
        self.is_marker = False
        sref = item.get("sref", "")
        name = clean_epg_text(item.get("name", ""), single_line=True)
        if key_mode is None:
            is_enc = bool(item.get("encrypted", False)) if is_blocked is None else bool(is_blocked)
            mode = "red" if is_enc else "none"
        else:
            mode = key_mode
            is_enc = (mode == "red")
        self.current_sref = sref
        self.num_lbl.width, self.bar_wrap.width, self.bar_wrap.opacity = dp(24), dp(28), 1
        self.picon_wrap.width, self.picon_wrap.opacity = dp(56), 1
        self.num_lbl.text = str(item.get("num", 0))
        self.num_lbl.color = C_CYAN if selected else C_WHITE
        self._set_key_icon(mode)

        epg_title = ""
        if epg_event and epg_event.get("title"):
            epg_title = clean_epg_text(epg_event.get("title", ""), single_line=True)
            self.progress.set_progress(epg_event.get("_progress", 0.0), visible=True)
        else:
            self.progress.set_progress(0.0, visible=False)

        ch_hex, epg_hex = ("#5CC8FF", "#73B9D9") if selected else ("#F2F5FA", "#A6B0BD")
        self._set_live_dot(is_live and not is_enc)
        sn, se = escape_markup(name), escape_markup(epg_title)
        self.text_lbl.text = f"[color={ch_hex}]{sn}[/color]" + (f"  [color={epg_hex}]{se}[/color]" if se else "")
        self._set_selected(selected)

        self.picon_img.texture, self.picon_img.opacity = None, 0
        picon_manager.get_picon(sref, name, self._on_picon_ready)

    def _on_picon_ready(self, sref, tex):
        if sref == self.current_sref and not self.is_marker:
            self.picon_img.texture = tex
            self.picon_img.opacity = 1 if tex else 0

    def _set_selected(self, sel):
        self._sel_col.rgba = C_SEL_BG if sel else (0, 0, 0, 0)
        self._line_col.rgba = (0.35, 0.72, 0.95, 0.55) if sel else (0, 0, 0, 0)


class EPGTableRow(ButtonBehavior, BoxLayout):
    def __init__(self, idx, on_click, **kwargs):
        super().__init__(orientation="horizontal", size_hint_y=None, height=dp(42),
                         padding=(dp(10), dp(2)), spacing=dp(8), **kwargs)
        self.idx, self.on_click = idx, on_click
        with self.canvas.before:
            self._bg = Color(0, 0, 0, 0)
            self._rect = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(5)])
            self._ln_col = Color(0.18, 0.22, 0.28, 0.35)
            self._ln = Rectangle(pos=self.pos, size=(self.width, dp(1)))
        self.bind(pos=self._redraw, size=self._redraw)

        self.col1 = make_label("", 13.5, C_GRAY, size_hint_x=None, width=dp(80), shorten=False)
        self.col2 = make_label("", 13.5, C_CYAN, size_hint_x=None, width=dp(100), shorten=False)
        self.col3 = make_label("", 14, C_WHITE, markup=True)
        self.col4 = make_label("", 13, C_MUTED, halign="right", size_hint_x=None, width=dp(64), shorten=False)
        for c in (self.col1, self.col2, self.col3, self.col4):
            self.add_widget(c)

    def _redraw(self, *args):
        self._rect.pos, self._rect.size = self.pos, self.size
        self._ln.pos, self._ln.size = (self.x + dp(4), self.y), (max(0, self.width - dp(8)), dp(1))

    def on_release(self):
        self.on_click(self.idx)

    def set_selected(self, sel):
        if sel:
            self._bg.rgba, self._ln_col.rgba = (0.12, 0.24, 0.38, 0.92), (0.35, 0.72, 0.95, 0.65)
        else:
            self._bg.rgba = (0.04, 0.05, 0.07, 0.35 if self.idx % 2 == 0 else 0.0)
            self._ln_col.rgba = (0.18, 0.22, 0.28, 0.25)


class BouquetModal(ModalView):
    """Menu bukietów i kolorowych opcji — otwiera się nad prawą kolumną, nie zasłania aktywnego PIG."""
    def __init__(self, bouquets, current_idx, current_pig_mode, on_select, on_pig, on_toggle_pig_mode, on_epg, on_refresh, on_settings, on_exit, **kwargs):
        super().__init__(size_hint=(0.58, 0.88), pos_hint={'right': 0.98, 'center_y': 0.5}, background_color=(0, 0, 0, 0.55), **kwargs)
        self.opened_at = time.monotonic()
        self._cache_valid = True
        self._cache_open = False
        self._painted_idx = None
        self.bouquets = bouquets
        self.actions = [('Podgląd bieżącego kanału', on_pig, (0.17, 0.14, 0.04, 0.94), (0.65, 0.52, 0.14, 0.7), (0.95, 0.78, 0.22, 1), (0.98, 0.89, 0.55, 1), (0.34, 0.26, 0.07, 0.98)), (f'Tryb podglądu: {pig_mode_label(current_pig_mode)}', on_toggle_pig_mode, (0.05, 0.17, 0.12, 0.94), (0.2, 0.62, 0.44, 0.7), (0.28, 0.85, 0.58, 1), (0.64, 0.96, 0.78, 1), (0.09, 0.34, 0.24, 0.98)), ('Pełny EPG', on_epg, (0.05, 0.13, 0.2, 0.94), (0.24, 0.58, 0.78, 0.7), (0.35, 0.78, 0.98, 1), (0.7, 0.91, 1.0, 1), (0.1, 0.3, 0.46, 0.98)), ('Odśwież listę bukietów', on_refresh, (0.12, 0.09, 0.21, 0.94), (0.48, 0.38, 0.78, 0.7), (0.68, 0.56, 0.98, 1), (0.85, 0.79, 1.0, 1), (0.24, 0.18, 0.44, 0.98)), ('Ustawienia aplikacji', on_settings, (0.19, 0.11, 0.05, 0.94), (0.72, 0.44, 0.18, 0.7), (0.96, 0.6, 0.24, 1), (1.0, 0.82, 0.6, 1), (0.38, 0.21, 0.08, 0.98)), ('Aktualizacja aplikacji', lambda : App.get_running_app().check_for_updates(), (0.05, 0.1, 0.18, 0.94), (0.2, 0.48, 0.72, 0.7), (0.3, 0.65, 0.95, 1), (0.65, 0.85, 1.0, 1), (0.08, 0.28, 0.48, 0.98)), ('Zamknij aplikację', on_exit, (0.24, 0.06, 0.07, 0.95), (0.76, 0.22, 0.24, 0.8), (0.96, 0.28, 0.28, 1), (1.0, 0.66, 0.66, 1), (0.56, 0.12, 0.14, 0.98))]
        self.on_select = on_select
        self.sel_idx = max(0, min(current_idx, len(bouquets) + len(self.actions) - 1))
        self.rows = []
        self.row_styles = []
        frame = EnigmaFrame(bg=(0.03, 0.04, 0.06, 0.98), border=C_CYAN, radius=12, lw=1.3, orientation='vertical', padding=dp(16), spacing=dp(8))
        header = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10))
        header.add_widget(make_label('BUKIETY', 21, C_CYAN, bold=True, size_hint_x=0.5))
        brand = BoxLayout(orientation='vertical', size_hint_x=0.5)
        brand.add_widget(make_label('SIECIOR DNS', 22, C_CYAN, bold=True, halign='center'))
        brand.add_widget(make_label('by LoTeK71', 11, C_GRAY, halign='center'))
        header.add_widget(brand)
        frame.add_widget(header)
        self.scroll = ScrollView(bar_width=dp(7), bar_color=C_CYAN)
        box = BoxLayout(orientation='vertical', size_hint_y=None, spacing=dp(4))
        box.bind(minimum_height=box.setter('height'))
        for (idx, b) in enumerate(bouquets):
            cnt = sum((1 for c in b.get('subservices', []) if not c.get('servicereference', '').startswith('1:64:')))
            bname = clean_epg_text(b.get('servicename', 'Bukiet'), single_line=True)
            row = self._make_row(f'{bname}   ({cnt})', idx)
            box.add_widget(row)
            self.rows.append(row)
            self.row_styles.append(None)
        sep_lbl = make_label('OPCJE APLIKACJI', 12, C_CYAN, halign='center', bold=True, size_hint_y=None, height=dp(24))
        box.add_widget(sep_lbl)
        for (a_idx, spec) in enumerate(self.actions):
            row = self._make_row(spec[0], len(bouquets) + a_idx)
            box.add_widget(row)
            self.rows.append(row)
            self.row_styles.append(spec[2:])
        self.scroll.add_widget(box)
        frame.add_widget(self.scroll)
        close_btn = PillButton(text='POWRÓT', accent=C_CYAN, font_size=15, size_hint_y=None, height=dp(46))
        close_btn.bind(on_release=lambda *a: self.dismiss())
        frame.add_widget(close_btn)
        self.add_widget(frame)
        self._refresh()

    def _make_row(self, text, idx):
        btn = PillButton(text=text, accent=(0, 0, 0, 0), font_size=16, size_hint_y=None, height=dp(44))
        btn.lbl.halign = "left"
        btn.padding = (dp(14), dp(4))
        btn.bind(on_release=lambda *a: self._activate(idx))
        return btn

    def prepare_cached_open(self, current_idx, current_pig_mode):
        self.opened_at = time.monotonic()
        self.sel_idx = max(0, min(current_idx, len(self.rows) - 1))
        mode_text = f'Tryb podglądu: {pig_mode_label(current_pig_mode)}'
        spec = self.actions[1]
        if spec[0] != mode_text:
            self.actions[1] = (mode_text,) + spec[1:]
            self.rows[len(self.bouquets) + 1].lbl.text = mode_text
        self._cache_open = True
        self._refresh()

    def dismiss(self, *args, **kwargs):
        # Reusable modal: avoid reopening during dismissal animation.
        kwargs["animation"] = False
        return super().dismiss(*args, **kwargs)

    def _refresh(self):
        if self._painted_idx is None:
            indexes = range(len(self.rows))
        elif self._painted_idx != self.sel_idx:
            indexes = (self._painted_idx, self.sel_idx)
        else:
            indexes = ()

        for i in indexes:
            r = self.rows[i]
            st = self.row_styles[i]
            if i == self.sel_idx:
                if st is not None:
                    _, _, acc, _, bg_foc = st
                    r._bg_col.rgba, r._bd_col.rgba, r._acc_col.rgba = bg_foc, acc, acc
                    r._bd_line.width = 1.8
                else:
                    r._bg_col.rgba, r._bd_col.rgba, r._acc_col.rgba = C_FOCUS_BG, C_CYAN, C_CYAN
                    r._bd_line.width = 1.6
                r.lbl.color = (1, 1, 1, 1)
            else:
                if st is not None:
                    bg_id, bd_id, acc, txt_id, _ = st
                    r._bg_col.rgba, r._bd_col.rgba, r._acc_col.rgba = bg_id, bd_id, acc
                    r._bd_line.width = 1.1
                    r.lbl.color = txt_id
                else:
                    r._bg_col.rgba, r._bd_col.rgba, r._acc_col.rgba = (0.06, 0.075, 0.10, 0.8), (0.2, 0.23, 0.28, 0.4), (0, 0, 0, 0)
                    r._bd_line.width = 1.0
                    r.lbl.color = C_GRAY
        self._painted_idx = self.sel_idx

        if self.rows:
            self.scroll.scroll_to(
                self.rows[self.sel_idx],
                padding=dp(24),
                animate=False,
            )

    def _activate(self, idx):
        if not self._cache_valid or not self._cache_open:
            return
        if not 0 <= idx < len(self.rows):
            return

        self.dismiss()
        if idx < len(self.bouquets):
            self.on_select(idx)
        else:
            a_idx = idx - len(self.bouquets)
            if 0 <= a_idx < len(self.actions):
                self.actions[a_idx][1]()

    def handle_key(self, key):
        if key == 273:
            self.sel_idx = (self.sel_idx - 1) % len(self.rows)
            self._refresh()
            return True
        if key == 274:
            self.sel_idx = (self.sel_idx + 1) % len(self.rows)
            self._refresh()
            return True
        if key in (13, 271, 23):
            self._activate(self.sel_idx)
            return True
        if key in (27, 276):
            self.dismiss()
            return True
        return False


# =============================================================================
# EKRANY APLIKACJI
# =============================================================================
class SettingsScreen(Screen):
    """Konfiguracja v1.8: Osobne dane i porty dekodera podstawowego/zapasowego, E2iStreamProxy, pikony, PIP i tryb pilota."""
    KB_MODES = ["123", "abc", "ABC", "#@!"]
    KB_LAYOUTS = {
        '123': [
            ['1', '2', '3'],
            ['4', '5', '6'],
            ['7', '8', '9'],
            ['.', '0', '⌫'],
        ],
        'abc': [
            ['q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o', 'p'],
            ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l'],
            ['z', 'x', 'c', 'v', 'b', 'n', 'm'],
            ['/', '_', '-', '.', 'SPC', '⌫'],
        ],
        'ABC': [
            ['Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O', 'P'],
            ['A', 'S', 'D', 'F', 'G', 'H', 'J', 'K', 'L'],
            ['Z', 'X', 'C', 'V', 'B', 'N', 'M'],
            ['/', '_', '-', '.', 'SPC', '⌫'],
        ],
        '#@!': [
            ['0', '1', '2', '3', '4', '5', '6', '7'],
            ['8', '9', '!', '@', '#', '$', '%', '^'],
            ['&', '*', '(', ')', '-', '_', '=', '+'],
            ['/', '\\', ':', ';', '.', ',', '?', '⌫'],
        ],
    }
    KB_ACTIONS = ["WYCZYŚĆ", "GOTOWE", "ZAPISZ"]

    # Dekoder podstawowy
    IDX_IP = 0
    IDX_USER = 1
    IDX_PASS = 2
    IDX_STREAM_AUTH = 3
    IDX_WEB_PORT = 4
    IDX_STREAM_PORT = 5
    # Dekoder zapasowy (opcjonalny)
    IDX_BACKUP_IP = 6
    IDX_BACKUP_USER = 7
    IDX_BACKUP_PASS = 8
    IDX_BACKUP_STREAM_AUTH = 9
    IDX_BACKUP_WEB_PORT = 10
    IDX_BACKUP_STREAM_PORT = 11
    # Opcje wspólne
    IDX_E2I_PORT = 12
    IDX_PICON = 13
    IDX_PIG_MODE = 14
    IDX_REMOTE_MODE = 15
    # Przyciski dolne
    IDX_BTN_SAVE = 16
    IDX_BTN_CANCEL = 17
    IDX_BTN_EXIT = 18

    EDITABLE_FIELDS = (
        IDX_IP, IDX_USER, IDX_PASS, IDX_WEB_PORT, IDX_STREAM_PORT,
        IDX_BACKUP_IP, IDX_BACKUP_USER, IDX_BACKUP_PASS, IDX_BACKUP_WEB_PORT, IDX_BACKUP_STREAM_PORT,
        IDX_E2I_PORT, IDX_PICON,
    )
    NUMERIC_FIELDS = (
        IDX_IP, IDX_WEB_PORT, IDX_STREAM_PORT,
        IDX_BACKUP_IP, IDX_BACKUP_WEB_PORT, IDX_BACKUP_STREAM_PORT,
        IDX_E2I_PORT,
    )
    IP_FIELDS = (IDX_IP, IDX_BACKUP_IP)
    PORT_FIELDS = (IDX_WEB_PORT, IDX_STREAM_PORT, IDX_BACKUP_WEB_PORT, IDX_BACKUP_STREAM_PORT, IDX_E2I_PORT)
    CHECKBOX_FIELDS = (IDX_STREAM_AUTH, IDX_BACKUP_STREAM_AUTH)

    FIELD_NAMES = {
        IDX_IP: "Adres IP dekodera podstawowego",
        IDX_USER: "Użytkownik OpenWebif dekodera podstawowego",
        IDX_PASS: "Hasło OpenWebif dekodera podstawowego",
        IDX_WEB_PORT: "Port OpenWebif dekodera podstawowego",
        IDX_STREAM_PORT: "Port strumienia dekodera podstawowego",
        IDX_BACKUP_IP: "Adres IP dekodera zapasowego",
        IDX_BACKUP_USER: "Użytkownik OpenWebif dekodera zapasowego",
        IDX_BACKUP_PASS: "Hasło OpenWebif dekodera zapasowego",
        IDX_BACKUP_WEB_PORT: "Port OpenWebif dekodera zapasowego",
        IDX_BACKUP_STREAM_PORT: "Port strumienia dekodera zapasowego",
        IDX_E2I_PORT: "Port E2iStreamProxy (0=wył)",
        IDX_PICON: "Ścieżka pikon w dekoderze",
    }

    def __init__(self, video_backend, **kwargs):
        super().__init__(**kwargs)
        self.video_backend = video_backend
        self.zone = "fields"
        self.field_idx = 0
        self.active_edit_idx = 0
        self.kb_mode = "123"
        self.pad_r, self.pad_c = 1, 0
        self.picon_options = list(PICON_PRESETS)
        self.pig_mode_key = "follow"
        self.remote_mode_key = "android"
        self.custom_keymap_draft = dict(DEFAULT_CUSTOM_KEYMAP_ANDROID)
        self.active_modal = None
        self.pad_rows_btns = []
        self.pad_rows_keys = []

        outer = BoxLayout(orientation="vertical", padding=(dp(18), dp(10)))
        card = EnigmaFrame(
            bg=(0.032, 0.042, 0.064, 1), border=C_CYAN, radius=14, lw=1.3,
            orientation="vertical", padding=(dp(14), dp(9)), spacing=dp(6),
        )

        hdr = BoxLayout(
            size_hint_y=None, height=dp(54), spacing=dp(12)
        )

        hdr.add_widget(make_label(
            "KONFIGURACJA DEKODERA ENIGMA2",
            20, C_CYAN, bold=True,
            size_hint_x=0.62,
        ))

        brand = BoxLayout(
            orientation="vertical",
            size_hint_x=0.38,
            spacing=0,
        )
        brand.add_widget(make_label(
            "SIECIOR DNS", 24, C_CYAN,
            bold=True, halign="center",
        ))
        brand.add_widget(make_label(
            "by LoTeK71", 12, C_GRAY,
            halign="center",
        ))
        hdr.add_widget(brand)
        card.add_widget(hdr)

        body = BoxLayout(orientation="horizontal", spacing=dp(12))

        # === LEWA KOLUMNA: PRZEWIJANA LISTA PÓL KONFIGURACJI ===
        left_col = BoxLayout(orientation="vertical", size_hint_x=0.51, spacing=dp(4))

        self.fields_scroll = ScrollView(
            bar_width=dp(7),
            bar_color=C_CYAN,
            bar_inactive_color=(0.24, 0.34, 0.44, 0.55),
            scroll_type=["bars", "content"],
            do_scroll_x=False,
        )
        fields_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(5),
            padding=(0, dp(2), dp(6), dp(4)),
        )
        fields_box.bind(minimum_height=fields_box.setter("height"))

        field_h = dp(56)
        chk_h = dp(46)

        # --- Sekcja 1: Dekoder podstawowy ---
        self.ip_field = TVSettingField(
            "Adres IP dekodera podstawowego", "192.168.1.50", "[OK / ►] wpisz",
            size_hint_y=None, height=field_h,
        )
        self.user_field = TVSettingField(
            "Użytkownik OpenWebif dekodera podstawowego", "", "[OK / ►] wpisz",
            empty_placeholder="(opcjonalny — bez logowania)",
            size_hint_y=None, height=field_h,
        )
        self.pass_field = TVSettingField(
            "Hasło OpenWebif dekodera podstawowego", "", "[OK / ►] wpisz",
            empty_placeholder="(opcjonalne — bez hasła)", is_password=True,
            size_hint_y=None, height=field_h,
        )
        self.stream_auth_field = TVCheckboxField(
            "Autoryzacja strumienia dekodera podstawowego", checked=False,
            size_hint_y=None, height=chk_h,
        )
        self.web_field = TVSettingField(
            "Port OpenWebif dekodera podstawowego", "80", "[OK / ►] wpisz",
            empty_placeholder="80 (domyślnie)",
            size_hint_y=None, height=field_h,
        )
        self.stream_field = TVSettingField(
            "Port strumienia dekodera podstawowego", "8001", "[OK / ►] wpisz",
            empty_placeholder="8001 (domyślnie)",
            size_hint_y=None, height=field_h,
        )

        # --- Sekcja 2: Dekoder zapasowy (opcjonalny) ---
        self.backup_ip_field = TVSettingField(
            "Adres IP dekodera zapasowego (opcjonalnie)", "", "[OK / ►] wpisz",
            empty_placeholder="(brak — tylko dekoder podstawowy)",
            size_hint_y=None, height=field_h,
        )
        self.backup_user_field = TVSettingField(
            "Użytkownik OpenWebif dekodera zapasowego", "", "[OK / ►] wpisz",
            empty_placeholder="(opcjonalny — bez logowania)",
            size_hint_y=None, height=field_h,
        )
        self.backup_pass_field = TVSettingField(
            "Hasło OpenWebif dekodera zapasowego", "", "[OK / ►] wpisz",
            empty_placeholder="(opcjonalne — bez hasła)", is_password=True,
            size_hint_y=None, height=field_h,
        )
        self.backup_stream_auth_field = TVCheckboxField(
            "Autoryzacja strumienia dekodera zapasowego", checked=False,
            size_hint_y=None, height=chk_h,
        )
        self.backup_web_field = TVSettingField(
            "Port OpenWebif dekodera zapasowego", "80", "[OK / ►] wpisz",
            empty_placeholder="80 (domyślnie)",
            size_hint_y=None, height=field_h,
        )
        self.backup_stream_field = TVSettingField(
            "Port strumienia dekodera zapasowego", "8001", "[OK / ►] wpisz",
            empty_placeholder="8001 (domyślnie)",
            size_hint_y=None, height=field_h,
        )

        # --- Sekcja 3: Opcje wspólne ---
        self.e2i_proxy_field = TVSettingField(
            "Port E2iStreamProxy (8099, 0=wył)", DEFAULT_E2I_PROXY_PORT, "[OK / ►] wpisz",
            empty_placeholder="0 (wyłączone)",
            size_hint_y=None, height=field_h,
        )
        self.picon_field = TVSettingField(
            "Ścieżka pikon w dekoderze", DEFAULT_PICON_DIR, "[OK/►] edytuj  [◄] preset",
            size_hint_y=None, height=field_h,
        )
        self.pig_field = TVSettingField(
            "Tryb podglądu", pig_mode_label("follow"), "[OK / ◄ ►] zmień",
            size_hint_y=None, height=field_h,
        )
        self.remote_field = TVSettingField(
            "Tryb sterowania pilotem", remote_mode_label("android"), "[OK / ◄ ►] zmień",
            size_hint_y=None, height=field_h,
        )

        self.fields = [
            self.ip_field,
            self.user_field,
            self.pass_field,
            self.stream_auth_field,
            self.web_field,
            self.stream_field,
            self.backup_ip_field,
            self.backup_user_field,
            self.backup_pass_field,
            self.backup_stream_auth_field,
            self.backup_web_field,
            self.backup_stream_field,
            self.e2i_proxy_field,
            self.picon_field,
            self.pig_field,
            self.remote_field,
        ]

        section_headers = {
            self.IDX_IP: ("DEKODER PODSTAWOWY", C_CYAN),
            self.IDX_BACKUP_IP: ("DEKODER ZAPASOWY (OPCJONALNIE)", (1.0, 0.80, 0.30, 1)),
            self.IDX_E2I_PORT: ("OPCJE WSPÓLNE I STEROWANIE", C_MINT),
        }
        for idx, fld in enumerate(self.fields):
            if idx in section_headers:
                sec_txt, sec_col = section_headers[idx]
                fields_box.add_widget(make_label(
                    sec_txt, 12.5, sec_col, halign="center", bold=True,
                    size_hint_y=None, height=dp(24), shorten=False,
                ))
            fld.bind(on_release=lambda *a, i=idx: self._on_field_click(i))
            fields_box.add_widget(fld)

        self.fields_scroll.add_widget(fields_box)
        left_col.add_widget(self.fields_scroll)

        self.status_lbl = make_label("", 12, C_ERROR, size_hint_y=None, height=dp(16))
        left_col.add_widget(self.status_lbl)

        btn_row = BoxLayout(spacing=dp(8), size_hint_y=None, height=dp(48))
        self.save_btn = PillButton(text="ZAPISZ", accent=C_MINT, font_size=15)
        self.save_btn.bind(on_release=self.save_and_connect)
        self.cancel_btn = PillButton(text="ANULUJ", accent=C_MUTED, font_size=15)
        self.cancel_btn.bind(on_release=self.go_back)
        self.exit_btn = PillButton(text="ZAMKNIJ", accent=C_ERROR, font_size=15)
        self.exit_btn.bind(on_release=lambda *a: App.get_running_app().exit_application())
        btn_row.add_widget(self.save_btn)
        btn_row.add_widget(self.cancel_btn)
        btn_row.add_widget(self.exit_btn)
        left_col.add_widget(btn_row)
        body.add_widget(left_col)

        # === PRAWA KOLUMNA: PRZEŁĄCZANA KLAWIATURA TV ===
        right_col = EnigmaFrame(
            bg=(0.022, 0.030, 0.048, 0.96), border=C_BORDER_SUB, radius=10,
            orientation="vertical", size_hint_x=0.49, padding=dp(9), spacing=dp(6),
        )
        self.pad_title = make_label("Edycja: Adres IP dekodera podstawowego", 16, C_MINT, halign="center",
                                    bold=True, size_hint_y=None, height=dp(20))
        right_col.add_widget(self.pad_title)

        self.pad_value_frame = EnigmaFrame(
            bg=(0.045, 0.075, 0.11, 1),
            border=C_CYAN, radius=8, lw=1.0,
            orientation="vertical",
            padding=(dp(10), dp(4)),
            size_hint_y=None, height=dp(54),
        )
        self.pad_value = make_label(
            "", 24, C_WHITE,
            bold=True, halign="center",
        )
        self.pad_value_frame.add_widget(self.pad_value)
        right_col.add_widget(self.pad_value_frame)

        # Rząd 0: wybór trybu klawiatury (123 / abc / ABC / #@!)
        self.mode_bar = BoxLayout(orientation="horizontal", spacing=dp(5), size_hint_y=None, height=dp(42))
        self.mode_btns = []
        for idx, m_lbl in enumerate(self.KB_MODES):
            b = PillButton(text=m_lbl, accent=C_CYAN, font_size=13.5)
            b.padding = (dp(4), dp(2))
            b.bind(on_release=lambda *a, c=idx: self._on_pad_click(0, c))
            self.mode_bar.add_widget(b)
            self.mode_btns.append(b)
        right_col.add_widget(self.mode_bar)

        # Środek: dynamiczna siatka klawiszy (wiersze 1..4)
        self.keys_holder = BoxLayout(orientation="vertical")
        right_col.add_widget(self.keys_holder)

        # Dół (wiersz 5): zmniejszony rząd akcji WYCZYŚĆ / GOTOWE / ZAPISZ
        self.action_bar = BoxLayout(orientation="horizontal", spacing=dp(6), size_hint_y=None, height=dp(48))
        self.action_btns = []
        for idx, a_lbl in enumerate(self.KB_ACTIONS):
            acc = C_MINT if a_lbl == "ZAPISZ" else (C_CYAN if a_lbl == "GOTOWE" else C_ERROR)
            b = PillButton(text=a_lbl, accent=acc, font_size=14.5)
            b.padding = (dp(4), dp(2))
            b.bind(on_release=lambda *a, c=idx: self._on_pad_click(5, c))
            self.action_bar.add_widget(b)
            self.action_btns.append(b)
        right_col.add_widget(self.action_bar)

        body.add_widget(right_col)
        card.add_widget(body)
        outer.add_widget(card)
        self.add_widget(outer)

        self._rebuild_keyboard("123")

    def _rebuild_keyboard(self, mode):
        self.kb_mode = mode if mode in self.KB_LAYOUTS else "123"
        layout = self.KB_LAYOUTS[self.kb_mode]
        cols = len(layout[0])
        is_qwerty = self.kb_mode in ("abc", "ABC")
        self.keys_holder.clear_widgets()
        if is_qwerty:
            grid = BoxLayout(
                orientation="vertical",
                spacing=dp(6),
            )
        else:
            grid = GridLayout(
                cols=cols,
                spacing=dp(5 if cols > 4 else 7),
            )

        mid_btns = []
        for r_off, row_keys in enumerate(layout):
            r_idx = r_off + 1
            row_btns = []
            if is_qwerty:
                key_row = BoxLayout(
                    orientation="horizontal",
                    spacing=dp(5),
                )
            for c_idx, key_lbl in enumerate(row_keys):
                if cols <= 3:
                    fs = 30
                elif len(key_lbl) > 1:
                    fs = 12
                else:
                    fs = 22
                display_key = "DEL" if key_lbl == "\u232b" else key_lbl
                if display_key == "DEL":
                    fs = 17
                if is_qwerty:
                    fs = 22
                    if key_lbl == "SPC":
                        display_key = "SPACJA"
                        fs = 15
                    elif display_key == "DEL":
                        fs = 17

                btn = PillButton(
                    text=display_key,
                    accent=(0, 0, 0, 0),
                    font_size=fs,
                )
                btn.padding = (dp(2), dp(2))
                btn.bind(on_release=lambda *a, rr=r_idx, cc=c_idx: self._on_pad_click(rr, cc))
                if is_qwerty:
                    if key_lbl == "SPC":
                        btn.size_hint_x = 4
                    elif key_lbl == "\u232b":
                        btn.size_hint_x = 2
                    else:
                        btn.size_hint_x = 1
                    key_row.add_widget(btn)
                else:
                    grid.add_widget(btn)
                row_btns.append(btn)
            if is_qwerty:
                grid.add_widget(key_row)
            mid_btns.append(row_btns)
        self.keys_holder.add_widget(grid)

        self.pad_rows_btns = [self.mode_btns] + mid_btns + [self.action_btns]
        self.pad_rows_keys = [list(self.KB_MODES)] + [list(r) for r in layout] + [list(self.KB_ACTIONS)]
        self.pad_r = max(0, min(self.pad_r, len(self.pad_rows_btns) - 1))
        self.pad_c = max(0, min(self.pad_c, len(self.pad_rows_btns[self.pad_r]) - 1))

    def _has_saved_ip(self):
        app = App.get_running_app()
        return bool(app and app.config_data.get("ip"))

    def on_pre_enter(self):
        app = App.get_running_app()
        cfg = app.config_data
        if is_e2iplayer_sref(getattr(self.video_backend, "current_sref", "")):
            active_ip = getattr(app.main_screen, "_active_stream_ip", "") or cfg.get("ip", "")
            notify_e2i_proxy_stop(cfg, ip_override=active_ip)
        app.main_screen._cancel_failover_monitor()
        self.video_backend.hide()

        self.ip_field.text = cfg.get("ip", "192.168.1.50")
        self.user_field.text = cfg.get("username", "")
        self.pass_field.text = cfg.get("password", "")
        self.stream_auth_field.checked = bool(cfg.get("stream_auth", False))
        self.web_field.text = str(cfg.get("web_port", "80") or "80")
        self.stream_field.text = str(cfg.get("stream_port", "8001") or "8001")

        self.backup_ip_field.text = cfg.get("backup_ip", "")
        self.backup_user_field.text = cfg.get("backup_username", "")
        self.backup_pass_field.text = cfg.get("backup_password", "")
        self.backup_stream_auth_field.checked = bool(cfg.get("backup_stream_auth", False))
        self.backup_web_field.text = str(cfg.get("backup_web_port", "80") or "80")
        self.backup_stream_field.text = str(cfg.get("backup_stream_port", "8001") or "8001")

        self.e2i_proxy_field.text = str(cfg.get("e2i_proxy_port", DEFAULT_E2I_PROXY_PORT))

        pdir = cfg.get("picon_dir", DEFAULT_PICON_DIR) or DEFAULT_PICON_DIR
        self.picon_options = list(PICON_PRESETS)
        if pdir not in self.picon_options:
            self.picon_options.insert(0, pdir)
        self.picon_field.text = pdir

        pm = cfg.get("pig_mode", "follow")
        self.pig_mode_key = pm if any(k == pm for k, _ in PIG_MODES) else "follow"
        self.pig_field.text = pig_mode_label(self.pig_mode_key)

        rm = cfg.get("remote_mode", "android")
        self.remote_mode_key = rm if any(k == rm for k, _ in REMOTE_MODES) else "android"
        self.custom_keymap_draft = normalize_custom_keymap(cfg.get("custom_keymap"))
        self._update_remote_field_ui()

        self.status_lbl.text = ""
        self.zone = "fields"
        self.field_idx = self.IDX_IP
        self.active_edit_idx = self.IDX_IP
        self._rebuild_keyboard("123")
        self.pad_r, self.pad_c = 1, 0
        has_ip = self._has_saved_ip()
        self.cancel_btn.disabled = not has_ip
        self.cancel_btn.opacity = 1.0 if has_ip else 0.35
        self._refresh_focus()
        Clock.schedule_once(lambda dt: setattr(self.fields_scroll, "scroll_y", 1.0), 0.05)

    def _update_remote_field_ui(self):
        self.remote_field.text = remote_mode_label(self.remote_mode_key)
        if self.remote_mode_key == "custom":
            self.remote_field.hint_lbl.text = "[OK] edytuj  [◄ ►] zmień"
        else:
            self.remote_field.hint_lbl.text = "[OK / ◄ ►] zmień"

    def _select_default_kb_for_field(self, idx):
        desired = "123" if idx in self.NUMERIC_FIELDS else "abc"
        if self.kb_mode != desired:
            self._rebuild_keyboard(desired)

    def _scroll_focused_field_into_view(self):
        if self.field_idx == 0:
            self.fields_scroll.scroll_y = 1.0
            return
        if 0 < self.field_idx < len(self.fields):
            target = self.fields[self.field_idx]
            try:
                self.fields_scroll.scroll_to(target, padding=dp(18), animate=False)
            except Exception:
                pass

    def _refresh_focus(self):
        fname = self.FIELD_NAMES.get(self.active_edit_idx, "Pole tekstowe")
        self.pad_title.text = f"Edycja: {fname}   [{self.kb_mode}]"

        if self.active_edit_idx in self.EDITABLE_FIELDS:
            edit_field = self.fields[self.active_edit_idx]
            value = str(edit_field.text or "")
            if edit_field is self.pass_field or edit_field is self.backup_pass_field:
                value = "\u2022" * len(value)
            if len(value) > 30:
                value = "\u2026" + value[-29:]
            self.pad_value.text = value or "\u2014"
        else:
            self.pad_value.text = "\u2014"

        for idx, fld in enumerate(self.fields):
            fld.set_state(
                focused=(self.zone == "fields" and self.field_idx == idx),
                editing=(self.zone == "pad" and idx == self.active_edit_idx and idx in self.EDITABLE_FIELDS),
            )

        for idx, btn, base_bg, foc_bg, acc in (
            (self.IDX_BTN_SAVE, self.save_btn, (0.08, 0.26, 0.20, 0.95), (0.14, 0.44, 0.34, 0.98), C_MINT),
            (self.IDX_BTN_CANCEL, self.cancel_btn, (0.08, 0.09, 0.12, 0.95), C_FOCUS_BG, C_MUTED),
            (self.IDX_BTN_EXIT, self.exit_btn, (0.25, 0.07, 0.08, 0.95), (0.56, 0.13, 0.15, 0.98), C_ERROR),
        ):
            focused = (self.zone == "fields" and self.field_idx == idx)
            btn._bg_col.rgba = foc_bg if focused else base_bg
            btn._bd_col.rgba = (acc if idx == self.IDX_BTN_EXIT else C_CYAN) if focused else (0.30, 0.35, 0.42, 0.7)
            btn._bd_line.width = 2.0 if focused else 1.0
            btn._acc_col.rgba = (acc if idx == self.IDX_BTN_EXIT else C_CYAN) if focused else acc
            btn.lbl.color = (1, 1, 1, 1) if focused else C_WHITE

        for r, row_btns in enumerate(self.pad_rows_btns):
            for c, btn in enumerate(row_btns):
                key_lbl = self.pad_rows_keys[r][c]
                focused = (self.zone == "pad" and self.pad_r == r and self.pad_c == c)
                if focused:
                    btn._bg_col.rgba = C_FOCUS_BG
                    btn._bd_col.rgba = C_CYAN
                    btn._bd_line.width = 2.0
                    btn.lbl.color = (1, 1, 1, 1)
                elif r == 0:
                    active_mode = (key_lbl == self.kb_mode)
                    btn._bg_col.rgba = (0.09, 0.30, 0.24, 0.96) if active_mode else (0.065, 0.082, 0.115, 0.95)
                    btn._bd_col.rgba = C_MINT if active_mode else (0.28, 0.33, 0.40, 0.65)
                    btn._bd_line.width = 1.5 if active_mode else 1.0
                    btn._acc_col.rgba = C_MINT if active_mode else (0, 0, 0, 0)
                    btn.lbl.color = (1, 1, 1, 1) if active_mode else C_GRAY
                else:
                    if key_lbl == "ZAPISZ":
                        btn._bg_col.rgba = (0.09, 0.28, 0.22, 0.95)
                    elif key_lbl == "WYCZYŚĆ":
                        btn._bg_col.rgba = (0.22, 0.09, 0.11, 0.95)
                    elif key_lbl in ("⌫", "SPC"):
                        btn._bg_col.rgba = (0.12, 0.14, 0.20, 0.95)
                    else:
                        btn._bg_col.rgba = (0.075, 0.095, 0.135, 0.95)
                    btn._bd_col.rgba = (0.28, 0.33, 0.40, 0.65)
                    btn._bd_line.width = 1.0
                    btn.lbl.color = C_WHITE

        numeric_only = self.active_edit_idx in self.NUMERIC_FIELDS
        for idx, btn in enumerate(self.mode_btns):
            blocked = numeric_only and self.KB_MODES[idx] != "123"
            btn.disabled = blocked
            btn.opacity = 0.35 if blocked else 1.0

        if self.zone == "fields":
            self._scroll_focused_field_into_view()

    def _cycle_picon(self, step):
        cur = self.picon_field.text
        idx = self.picon_options.index(cur) if cur in self.picon_options else 0
        self.picon_field.text = self.picon_options[(idx + step) % len(self.picon_options)]

    def _cycle_pig_mode(self, step):
        keys = [k for k, _ in PIG_MODES]
        idx = keys.index(self.pig_mode_key) if self.pig_mode_key in keys else 0
        self.pig_mode_key = keys[(idx + step) % len(keys)]
        self.pig_field.text = pig_mode_label(self.pig_mode_key)

    def _cycle_remote_mode(self, step, open_custom_if_selected=False):
        keys = [k for k, _ in REMOTE_MODES]
        idx = keys.index(self.remote_mode_key) if self.remote_mode_key in keys else 0
        self.remote_mode_key = keys[(idx + step) % len(keys)]
        self._update_remote_field_ui()
        if open_custom_if_selected and self.remote_mode_key == "custom":
            self._open_custom_remote_modal()

    def _open_custom_remote_modal(self):
        if self.active_modal:
            return
        self.remote_mode_key = "custom"
        self._update_remote_field_ui()

        def _on_saved(new_map):
            self.custom_keymap_draft = normalize_custom_keymap(new_map)
            self.status_lbl.color = C_MINT
            self.status_lbl.text = "Zapisano własne klawisze pilota (naciśnij ZAPISZ, aby zastosować)."

        modal = CustomRemoteModal(self.custom_keymap_draft, on_save=_on_saved)
        modal.bind(on_dismiss=lambda *a: setattr(self, "active_modal", None))
        self.active_modal = modal
        modal.open()

    def _apply_char(self, ch):
        if self.active_edit_idx not in self.EDITABLE_FIELDS:
            return
        fld = self.fields[self.active_edit_idx]
        cur = fld.text

        if ch in self.KB_MODES:
            if self.active_edit_idx in self.NUMERIC_FIELDS:
                if ch != "123":
                    self.pad_r = 0
                    self.pad_c = self.KB_MODES.index("123")
                    self._refresh_focus()
                    return
            self._rebuild_keyboard(ch)
            self.pad_r = 0
            self.pad_c = self.KB_MODES.index(ch)
            self._refresh_focus()
            return
        if ch == "⌫":
            fld.text = cur[:-1]
        elif ch == "WYCZYŚĆ":
            fld.text = ""
        elif ch == "GOTOWE":
            self.zone = "fields"
            self.field_idx = self.active_edit_idx
        elif ch == "ZAPISZ":
            self.save_and_connect()
            return
        else:
            out_ch = " " if ch == "SPC" else ch
            if self.active_edit_idx in self.IP_FIELDS:
                if out_ch in "0123456789." and len(cur) < 15:
                    fld.text = cur + out_ch
            elif self.active_edit_idx in self.PORT_FIELDS:
                if out_ch in "0123456789" and len(cur) < 5:
                    fld.text = cur + out_ch
            else:
                if len(cur) < 96:
                    fld.text = cur + out_ch
        self.status_lbl.color = C_ERROR
        self.status_lbl.text = ""
        self._refresh_focus()

    def _enter_pad_for_field(self, idx):
        self.active_edit_idx = idx
        self._select_default_kb_for_field(idx)
        self.zone = "pad"
        self.pad_r, self.pad_c = 1, 0
        self._refresh_focus()

    def _on_field_click(self, idx):
        self.field_idx = idx
        if idx in self.EDITABLE_FIELDS:
            self._enter_pad_for_field(idx)
            return
        if idx in self.CHECKBOX_FIELDS:
            self.fields[idx].toggle()
            self.zone = "fields"
        elif idx == self.IDX_PIG_MODE:
            self._cycle_pig_mode(1)
            self.zone = "fields"
        elif idx == self.IDX_REMOTE_MODE:
            self.zone = "fields"
            if self.remote_mode_key == "custom":
                self._open_custom_remote_modal()
            else:
                self._cycle_remote_mode(1, open_custom_if_selected=True)
        self._refresh_focus()

    def _on_pad_click(self, r, c):
        self.zone = "pad"
        if r < len(self.pad_rows_keys) and c < len(self.pad_rows_keys[r]):
            self.pad_r, self.pad_c = r, c
            self._apply_char(self.pad_rows_keys[r][c])

    def handle_dpad(self, key, codepoint=""):
        if self.active_modal:
            if hasattr(self.active_modal, "handle_key"):
                return self.active_modal.handle_key(key)
            return True

        if key == 8:
            if self.field_idx in self.EDITABLE_FIELDS:
                self.active_edit_idx = self.field_idx
            self._apply_char("⌫")
            return True
        if codepoint and len(codepoint) == 1 and ord(codepoint) >= 32:
            if self.zone == "fields" and self.field_idx in self.EDITABLE_FIELDS:
                self.active_edit_idx = self.field_idx
            if self.active_edit_idx in self.EDITABLE_FIELDS:
                self._apply_char(codepoint)
                return True

        valid = list(range(len(self.fields))) + (
            [self.IDX_BTN_SAVE, self.IDX_BTN_CANCEL, self.IDX_BTN_EXIT]
            if self._has_saved_ip()
            else [self.IDX_BTN_SAVE, self.IDX_BTN_EXIT]
        )

        if self.zone == "fields":
            if key == 273:
                pos = valid.index(self.field_idx) if self.field_idx in valid else 0
                self.field_idx = valid[(pos - 1) % len(valid)]
                if self.field_idx in self.EDITABLE_FIELDS:
                    self.active_edit_idx = self.field_idx
                    self._select_default_kb_for_field(self.field_idx)
                self._refresh_focus()
                return True
            if key == 274:
                pos = valid.index(self.field_idx) if self.field_idx in valid else 0
                self.field_idx = valid[(pos + 1) % len(valid)]
                if self.field_idx in self.EDITABLE_FIELDS:
                    self.active_edit_idx = self.field_idx
                    self._select_default_kb_for_field(self.field_idx)
                self._refresh_focus()
                return True
            if key == 275:
                if self.field_idx in self.EDITABLE_FIELDS:
                    self._enter_pad_for_field(self.field_idx)
                    return True
                if self.field_idx in self.CHECKBOX_FIELDS:
                    self.fields[self.field_idx].toggle()
                elif self.field_idx == self.IDX_PIG_MODE:
                    self._cycle_pig_mode(1)
                elif self.field_idx == self.IDX_REMOTE_MODE:
                    self._cycle_remote_mode(1, open_custom_if_selected=False)
                elif self.field_idx == self.IDX_BTN_SAVE:
                    self.field_idx = self.IDX_BTN_CANCEL if self._has_saved_ip() else self.IDX_BTN_EXIT
                elif self.field_idx == self.IDX_BTN_CANCEL:
                    self.field_idx = self.IDX_BTN_EXIT
                self._refresh_focus()
                return True
            if key == 276:
                if self.field_idx in self.CHECKBOX_FIELDS:
                    self.fields[self.field_idx].toggle()
                elif self.field_idx == self.IDX_PICON:
                    self._cycle_picon(1)
                elif self.field_idx == self.IDX_PIG_MODE:
                    self._cycle_pig_mode(-1)
                elif self.field_idx == self.IDX_REMOTE_MODE:
                    self._cycle_remote_mode(-1, open_custom_if_selected=False)
                elif self.field_idx == self.IDX_BTN_EXIT:
                    self.field_idx = self.IDX_BTN_CANCEL if self._has_saved_ip() else self.IDX_BTN_SAVE
                elif self.field_idx == self.IDX_BTN_CANCEL:
                    self.field_idx = self.IDX_BTN_SAVE
                self._refresh_focus()
                return True
            if key in (13, 271, 23):
                if self.field_idx in self.EDITABLE_FIELDS:
                    self._enter_pad_for_field(self.field_idx)
                elif self.field_idx in self.CHECKBOX_FIELDS:
                    self.fields[self.field_idx].toggle()
                    self._refresh_focus()
                elif self.field_idx == self.IDX_PIG_MODE:
                    self._cycle_pig_mode(1)
                    self._refresh_focus()
                elif self.field_idx == self.IDX_REMOTE_MODE:
                    if self.remote_mode_key == "custom":
                        self._open_custom_remote_modal()
                    else:
                        self._cycle_remote_mode(1, open_custom_if_selected=True)
                    self._refresh_focus()
                elif self.field_idx == self.IDX_BTN_SAVE:
                    self.save_and_connect()
                elif self.field_idx == self.IDX_BTN_CANCEL:
                    self.go_back()
                elif self.field_idx == self.IDX_BTN_EXIT:
                    App.get_running_app().exit_application()
                return True
            if key == 27:
                if self._has_saved_ip():
                    self.go_back()
                    return True
                self.status_lbl.color = C_ERROR
                self.status_lbl.text = "Naciśnij WSTECZ ponownie, aby zamknąć aplikację"
                return True

        else:
            num_rows = len(self.pad_rows_btns)
            old_cols = len(self.pad_rows_btns[self.pad_r])
            if key == 273:
                self.pad_r = (self.pad_r - 1) % num_rows
                new_cols = len(self.pad_rows_btns[self.pad_r])
                if new_cols != old_cols:
                    self.pad_c = min(new_cols - 1, int(round(self.pad_c * (new_cols - 1) / max(1, old_cols - 1))))
                self._refresh_focus()
                return True
            if key == 274:
                self.pad_r = (self.pad_r + 1) % num_rows
                new_cols = len(self.pad_rows_btns[self.pad_r])
                if new_cols != old_cols:
                    self.pad_c = min(new_cols - 1, int(round(self.pad_c * (new_cols - 1) / max(1, old_cols - 1))))
                self._refresh_focus()
                return True
            if key == 275:
                self.pad_c = (self.pad_c + 1) % old_cols
                self._refresh_focus()
                return True
            if key == 276:
                if self.pad_c > 0:
                    self.pad_c -= 1
                else:
                    self.zone = "fields"
                    self.field_idx = self.active_edit_idx
                self._refresh_focus()
                return True
            if key in (13, 271, 23):
                self._apply_char(self.pad_rows_keys[self.pad_r][self.pad_c])
                return True
            if key == 27:
                self.zone = "fields"
                self.field_idx = self.active_edit_idx
                self._refresh_focus()
                return True

        return False

    def go_back(self, *args):
        app = App.get_running_app()
        if app.config_data.get("ip"):
            app.root.current = "main"

    def save_and_connect(self, *args):
        ip = self.ip_field.text.strip()
        if not is_valid_ipv4(ip):
            self.status_lbl.color = C_ERROR
            self.status_lbl.text = "Podaj poprawny adres IPv4 dekodera podstawowego (np. 192.168.1.50)"
            return
        backup_ip = self.backup_ip_field.text.strip()
        if backup_ip:
            if not is_valid_ipv4(backup_ip):
                self.status_lbl.color = C_ERROR
                self.status_lbl.text = "Podaj poprawny adres IPv4 dekodera zapasowego lub zostaw puste"
                return
            if backup_ip == ip:
                self.status_lbl.color = C_ERROR
                self.status_lbl.text = "Adres IP dekodera zapasowego musi różnić się od podstawowego"
                return

        web_port = self.web_field.text.strip() or "80"
        stream_port = self.stream_field.text.strip() or "8001"
        backup_web_port = self.backup_web_field.text.strip() or "80"
        backup_stream_port = self.backup_stream_field.text.strip() or "8001"
        for p_val, p_lbl in (
            (web_port, "Port OpenWebif dekodera podstawowego"),
            (stream_port, "Port strumienia dekodera podstawowego"),
            (backup_web_port, "Port OpenWebif dekodera zapasowego"),
            (backup_stream_port, "Port strumienia dekodera zapasowego"),
        ):
            if not is_valid_port(p_val):
                self.status_lbl.color = C_ERROR
                self.status_lbl.text = f"{p_lbl} musi wynosić 1-65535"
                return

        e2i_port_raw = self.e2i_proxy_field.text.strip()
        if not e2i_port_raw or e2i_port_raw == "0":
            e2i_port = "0"
        elif is_valid_port(e2i_port_raw):
            e2i_port = e2i_port_raw
        else:
            self.status_lbl.color = C_ERROR
            self.status_lbl.text = "Port E2iStreamProxy musi wynosić 1-65535 (lub 0 aby wyłączyć)"
            return

        app = App.get_running_app()
        previous_cfg = dict(app.config_data)
        app.save_config(
            ip=ip,
            web_port=web_port,
            stream_port=stream_port,
            username=self.user_field.text.strip(),
            password=self.pass_field.text,
            stream_auth=self.stream_auth_field.checked,
            backup_ip=backup_ip,
            backup_web_port=backup_web_port,
            backup_stream_port=backup_stream_port,
            backup_username=self.backup_user_field.text.strip(),
            backup_password=self.backup_pass_field.text,
            backup_stream_auth=self.backup_stream_auth_field.checked,
            picon_dir=self.picon_field.text.strip() or DEFAULT_PICON_DIR,
            pig_mode=self.pig_mode_key,
            remote_mode=self.remote_mode_key,
            custom_keymap=self.custom_keymap_draft,
            e2i_proxy_port=e2i_port,
        )
        app.apply_remote_settings()
        reload_keys = (
            "ip", "web_port", "stream_port",
            "username", "password", "stream_auth",
            "backup_ip", "backup_web_port",
            "backup_stream_port", "backup_username",
            "backup_password", "backup_stream_auth",
            "picon_dir", "e2i_proxy_port",
        )
        needs_reload = (
            not app.main_screen.bouquets
            or any(
                previous_cfg.get(k) != app.config_data.get(k)
                for k in reload_keys
            )
        )
        app.root.current = "main"
        if needs_reload:
            app.main_screen.load_bouquets(reset_selection=True)
        else:
            print("[SIECIOR_REFRESH] SETTINGS: KEEP LIST")
            app.main_screen._on_selection_changed(autoplay=False)


class FullscreenPlayerScreen(Screen):
    """Ekran pełnoekranowy dla Android TV (obsługuje tryby pilota Android / Enigma2 / Własne)."""
    def __init__(self, video_backend, **kwargs):
        super().__init__(**kwargs)
        self.video_backend = video_backend
        self._touch_mode_cache = None
        self._touch_ctrl_cache = None
        Clock.schedule_interval(self._poll_native_touch, 0.15)

    def _poll_native_touch(self, dt):
        app = App.get_running_app()

        if not app or not app.root:
            return

        if app.root.current_screen is not self:
            self._touch_mode_cache = None
            return

        ctrl = getattr(self.video_backend, "_ctrl", None)

        if ctrl is None:
            return

        try:
            tablet_mode = app.get_remote_mode() == "android"

            if (self._touch_mode_cache != tablet_mode or
                    self._touch_ctrl_cache != ctrl):
                ctrl.setTabletControls(tablet_mode)
                self._touch_mode_cache = tablet_mode
                self._touch_ctrl_cache = ctrl

            action = str(ctrl.consumeTouchAction() or "")

            if action:
                self._exec_player_action(app, action)

        except Exception as exc:
            print("TOUCH CONTROL:", type(exc).__name__)

    def _exit_to_main(self, app):
        app._awaiting_e2i_audio_pick = False
        app.main_screen._e2i_var_req += 1
        app.root.current = "main"

    def _open_audio(self, app):
        if app.main_screen.try_open_e2i_audio_selector(return_to_player=True):
            return
        self.video_backend.open_track_menu(0)

    def _exec_player_action(self, app, action):
        if action == "player_infobar":
            self.video_backend.toggle_infobar()
            return True
        if action == "player_list":
            self._exit_to_main(app)
            return True
        if action == "player_zap_prev":
            app.main_screen.zap_in_fullscreen(-1)
            return True
        if action == "player_zap_next":
            app.main_screen.zap_in_fullscreen(1)
            return True
        if action == "player_audio":
            self._open_audio(app)
            return True
        if action == "player_subs":
            self.video_backend.open_track_menu(1)
            return True
        if action == "player_epg":
            app.open_epg_from("player")
            return True
        if action == "player_menu":
            app._awaiting_e2i_audio_pick = False
            app.main_screen._e2i_var_req += 1
            app.root.current = "settings"
            return True
        if action == "player_bouquets":
            self._exit_to_main(app)
            Clock.schedule_once(lambda dt: app.main_screen.open_bouquet_modal(), 0.08)
            return True
        return False

    def handle_dpad(self, key, key_id=None):
        app = App.get_running_app()
        if self.video_backend.is_track_menu_open():
            if key == 27:
                app._awaiting_e2i_audio_pick = False
                self.video_backend.close_track_menu()
                return True
            if key == 273:
                self.video_backend.move_track_menu(-1)
                return True
            if key == 274:
                self.video_backend.move_track_menu(1)
                return True
            if key in (275, 276):
                self.video_backend.toggle_track_tab()
                return True
            if key in (13, 271, 23):
                self.video_backend.confirm_track_menu()
                return True
            return True

        if key in (ord("+"), ord("=")):
            v = self.video_backend.change_volume(0.1)
            self.video_backend.show_toast("Głośność", f"{v}%", 2.0)
            return True
        if key == ord("-"):
            v = self.video_backend.change_volume(-0.1)
            self.video_backend.show_toast("Głośność", f"{v}%", 2.0)
            return True

        rmode = app.get_remote_mode()
        kid = key_id or kivy_key_to_key_id(key)

        if rmode == "custom":
            act = app.resolve_custom_action("player", kid)
            if act and self._exec_player_action(app, act):
                return True
            # Bezpieczny powrót do listy na WSTECZ, jeśli nie został inaczej przypisany
            if key == 27 or kid == "BACK":
                self._exit_to_main(app)
                return True
            if key == ord("m"):
                self._exec_player_action(app, "player_menu")
                return True
            return False

        if rmode == "enigma2":
            if key in (27, 273, 274, ord("r")):
                self._exit_to_main(app)
                return True
            if key in (13, 271, 23):
                self.video_backend.toggle_infobar()
                return True
            if key in (276, 281):
                app.main_screen.zap_in_fullscreen(-1)
                return True
            if key in (275, 280):
                app.main_screen.zap_in_fullscreen(1)
                return True
            if key in (ord("a"), ord("y")):
                self._open_audio(app)
                return True
            if key == ord("s"):
                self.video_backend.open_track_menu(1)
                return True
            if key in (ord("e"), ord("i")):
                app.open_epg_from("player")
                return True
            if key == ord("m"):
                app._awaiting_e2i_audio_pick = False
                app.main_screen._e2i_var_req += 1
                app.root.current = "settings"
                return True
            if key == ord("g"):
                self._exit_to_main(app)
                Clock.schedule_once(lambda dt: app.main_screen.open_bouquet_modal(), 0.08)
                return True
            if key == ord("b"):
                self._exit_to_main(app)
                Clock.schedule_once(lambda dt: app.main_screen.load_bouquets(), 0.08)
                return True
            return False

        # Domyślny tryb "android" (identyczny z v1.6)
        if key == 27:
            self._exit_to_main(app)
            return True
        if key in (13, 271, 23):
            self.video_backend.toggle_infobar()
            return True
        if key == 273:
            app.main_screen.zap_in_fullscreen(-1)
            return True
        if key == 274:
            app.main_screen.zap_in_fullscreen(1)
            return True
        if key in (276, ord("a"), ord("m")):
            self._open_audio(app)
            return True
        if key == ord("s"):
            self.video_backend.open_track_menu(1)
            return True
        if key in (ord("e"), 275):
            app.open_epg_from("player")
            return True
        return False


class EPGScreen(Screen):
    """Pełny ekran EPG v1.3: natychmiastowy interfejs z animacją ładowania + 2x Lewo na EPG/MENU/EXIT."""
    def __init__(self, video_backend, picon_manager, **kwargs):
        super().__init__(**kwargs)
        self.video_backend = video_backend
        self.picon_manager = picon_manager
        self.return_screen = "main"
        self.channel_item = None
        self.bouquet_items, self.bouquet_ref = [], ""
        self.mode, self.single_events, self.multi_rows = "single", [], []
        self.sel_idx, self.row_widgets = 0, []
        self._req_id = self._sim_req_id = 0
        self._sim_ev = None
        self._pending_fetch_mode = None
        self._lbtn_focus = False
        self._lbtn_idx = 0
        self._left_timer = None
        self._epg_active_is_backup = False

        root = BoxLayout(orientation="horizontal", padding=dp(8), spacing=dp(8))

        left_col = BoxLayout(orientation="vertical", size_hint_x=0.35, spacing=dp(6))
        left_box = EnigmaFrame(bg=C_PANEL, border=C_BORDER, radius=10, orientation="vertical",
                               padding=(dp(10), dp(8)), spacing=dp(5))

        self.left_ev_title = make_label("EPG", 18, C_CYAN, halign="center", size_hint_y=None, height=dp(26))
        self.left_ch_name = make_label("", 16.5, C_WHITE, halign="center", bold=True, size_hint_y=None, height=dp(24))
        left_box.add_widget(self.left_ev_title)
        left_box.add_widget(self.left_ch_name)

        self.pig_frame = EnigmaFrame(bg=(0.01, 0.015, 0.025, 1), border=C_BORDER, radius=6,
                                     padding=dp(3), size_hint_y=0.45)
        self.pig_image = Image(allow_stretch=True, keep_ratio=True, opacity=0)
        self.pig_frame.add_widget(self.pig_image)
        self.pig_frame.bind(pos=self._sync_pig, size=self._sync_pig, on_touch_down=self._on_pig_touch)
        self.pig_frame.size_hint_y = None
        self.pig_frame.bind(
            width=lambda inst, w:
                setattr(inst, "height", w * 9.0 / 16.0 + dp(6))
        )
        left_box.add_widget(self.pig_frame)

        trow = BoxLayout(size_hint_y=None, height=dp(22), spacing=dp(8))
        self.left_start = make_label("", 14, C_WHITE, bold=True, size_hint_x=None, width=dp(48), shorten=False)
        bh = BoxLayout(padding=(0, dp(7)))
        self.left_progress = GradientProgressBar(framed=False)
        bh.add_widget(self.left_progress)
        self.left_end = make_label("", 14, C_WHITE, halign="right", bold=True, size_hint_x=None, width=dp(48), shorten=False)
        trow.add_widget(self.left_start)
        trow.add_widget(bh)
        trow.add_widget(self.left_end)
        left_box.add_widget(trow)

        self.left_sub_title = make_label("", 14, C_CYAN, halign="center", valign="top",
                                         shorten=False, size_hint_y=None, height=dp(36))
        left_box.add_widget(self.left_sub_title)

        info_card = EnigmaFrame(bg=(0.02, 0.03, 0.05, 0.9), border=C_BORDER_SUB, radius=10,
                                orientation="horizontal", padding=dp(10), spacing=dp(10), size_hint_y=None, height=dp(82))
        self.left_picon = Image(allow_stretch=True, keep_ratio=True, size_hint_x=0.58, opacity=0)
        info_card.add_widget(self.left_picon)
        info_card.add_widget(make_label(
            "PROGRAM TV", 14, C_MUTED,
            halign="center", bold=True,
            size_hint_x=0.42,
        ))
        left_box.add_widget(info_card)
        details_card = EnigmaFrame(
            bg=(0.018, 0.024, 0.036, 1),
            border=C_BORDER_SUB,
            radius=8,
            orientation="vertical",
            padding=(dp(10), dp(8)),
            spacing=dp(6),
        )

        details_card.add_widget(make_label(
            "SZCZEGÓŁY AUDYCJI",
            13, C_CYAN,
            bold=True,
            size_hint_y=None,
            height=dp(20),
        ))

        self.details_time = make_label(
            "", 12.5, C_MINT,
            size_hint_y=None,
            height=dp(20),
            shorten=False,
        )

        details_card.add_widget(self.details_time)

        self.details_scroll = ScrollView(
            bar_width=dp(6),
            bar_color=C_CYAN,
            do_scroll_x=False,
        )

        self.tbl_desc = Label(
            text="",
            font_size=sp(14.5),
            color=C_GRAY,
            halign="left",
            valign="top",
            markup=False,
            size_hint_y=None,
        )

        self.tbl_desc.bind(
            width=lambda inst, w:
                setattr(inst, "text_size", (max(dp(1), w - dp(8)), None)),
            texture_size=lambda inst, ts:
                setattr(inst, "height", ts[1] + dp(12)),
        )

        self.details_scroll.add_widget(self.tbl_desc)
        details_card.add_widget(self.details_scroll)
        left_box.add_widget(details_card)
        left_col.add_widget(left_box)

        lbtns = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8), padding=(dp(8), 0))
        self._lbtn_actions = [self._toggle_info_single, self._open_settings, self.go_back]
        self._lbtn_widgets = []
        for txt, fn in (("EPG", self._toggle_info_single), ("USTAWIENIA", self._open_settings), ("POWRÓT", self.go_back)):
            b = PillButton(text=txt, accent=C_CYAN, font_size=13.5)
            b.bind(on_release=lambda *a, f=fn: f())
            lbtns.add_widget(b)
            self._lbtn_widgets.append(b)
        left_col.add_widget(lbtns)
        root.add_widget(left_col)

        right_col = BoxLayout(orientation="vertical", size_hint_x=0.65, spacing=dp(6))

        top_row = BoxLayout(size_hint_y=None, height=dp(58), spacing=dp(6))
        self.toast_lbl = make_label("", 13.5, C_MINT, bold=True)
        self.toast_lbl.size_hint_x = 1
        top_row.add_widget(self.toast_lbl)

        brand_box = BoxLayout(
            orientation="vertical",
            size_hint_x=None,
            width=dp(220),
            padding=(dp(4), dp(6)),
            spacing=0,
        )

        brand_title = make_label(
            "SIECIOR DNS", 22, C_CYAN,
            bold=True, halign="center",
            shorten=False,
        )

        brand_signature = make_label(
            "by LoTeK71", 12, C_MUTED,
            halign="center",
            size_hint_y=None,
            height=dp(16),
            shorten=False,
        )

        brand_box.add_widget(brand_title)
        brand_box.add_widget(brand_signature)
        top_row.add_widget(brand_box)
        clk_box = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(220))
        self.clock_lbl = make_label("00:00:00", 18, C_CYAN, halign="right", valign="bottom", shorten=False)
        self.date_lbl = make_label("", 13.5, C_CYAN, halign="right", valign="top", shorten=False)
        clk_box.add_widget(self.clock_lbl)
        clk_box.add_widget(self.date_lbl)
        top_row.add_widget(clk_box)
        right_col.add_widget(top_row)

        main_card = EnigmaFrame(bg=C_PANEL, border=C_BORDER, radius=10, orientation="vertical",
                                padding=(dp(14), dp(10)), spacing=dp(6))
        hdr = BoxLayout(size_hint_y=None, height=dp(28), spacing=dp(10))
        self.hdr_channel = make_label("", 18, C_MINT, bold=True, size_hint_x=0.46)
        self.hdr_time = make_label("", 16, C_CYAN, halign="center", size_hint_x=0.38, shorten=False)
        self.hdr_dur = make_label("", 16, C_CYAN, halign="right", size_hint_x=0.16, shorten=False)
        hdr.add_widget(self.hdr_channel)
        hdr.add_widget(self.hdr_time)
        hdr.add_widget(self.hdr_dur)
        main_card.add_widget(hdr)

        sep = Widget(size_hint_y=None, height=dp(1))
        with sep.canvas:
            Color(*C_BORDER)
            sep_r = Rectangle(pos=sep.pos, size=sep.size)
        sep.bind(pos=lambda i, v: setattr(sep_r, "pos", v), size=lambda i, v: setattr(sep_r, "size", v))
        main_card.add_widget(sep)

        self.body_container = BoxLayout(orientation="vertical", spacing=dp(6))
        main_card.add_widget(self.body_container)

        self.loading_panel = LoadingPanel("Pobieram EPG z dekodera")

        self.info_scroll = ScrollView(bar_width=dp(4), bar_color=C_CYAN)
        self.info_text = Label(text="", markup=True, font_size=sp(15), color=C_GRAY,
                               halign="left", valign="top", size_hint_y=None)
        self.info_text.bind(
            width=lambda inst, w: setattr(inst, "text_size", (w - dp(8), None)),
            texture_size=lambda inst, ts: setattr(inst, "height", ts[1] + dp(12)),
        )
        self.info_scroll.add_widget(self.info_text)

        self.table_view = BoxLayout(orientation="vertical", spacing=dp(5))
        self.tbl_hdr = BoxLayout(size_hint_y=None, height=dp(22), padding=(dp(10), 0), spacing=dp(8))
        self.th1 = make_label("DATA", 12, C_MUTED, bold=True, size_hint_x=None, width=dp(80), shorten=False)
        self.th2 = make_label("GODZINA", 12, C_MUTED, bold=True, size_hint_x=None, width=dp(100), shorten=False)
        self.th3 = make_label("AUDYCJA", 12, C_MUTED, bold=True)
        self.th4 = make_label("CZAS", 12, C_MUTED, halign="right", bold=True, size_hint_x=None, width=dp(64), shorten=False)
        for th in (self.th1, self.th2, self.th3, self.th4):
            self.tbl_hdr.add_widget(th)
        self.multi_hdr = BoxLayout(
            size_hint_y=None,
            height=dp(28),
            padding=(dp(10), 0),
            spacing=dp(8),
        )

        for txt, color, weight in (
            ("KANAŁ", C_MUTED, 0.23),
            ("TERAZ", C_CYAN, 0.385),
            ("NASTĘPNE", C_MINT, 0.385),
        ):
            self.multi_hdr.add_widget(make_label(
                txt, 13, color,
                bold=True,
                size_hint_x=weight,
                shorten=False,
            ))

        self.table_view.add_widget(self.tbl_hdr)

        self.tbl_scroll = ScrollView(bar_width=dp(8), bar_color=C_CYAN, size_hint_y=1)
        self.tbl_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        self.tbl_box.bind(minimum_height=self.tbl_box.setter("height"))
        self.tbl_scroll.add_widget(self.tbl_box)
        self.table_view.add_widget(self.tbl_scroll)



        right_col.add_widget(main_card)

        bbar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8), padding=(dp(8), 0))
        for txt, col, fn in (
            ("INFO / OPIS", (0.88, 0.24, 0.24, 1), lambda: self.set_mode("info")),
            ("DODAJ TIMER", (0.24, 0.78, 0.40, 1), self.add_timer_for_selected),
            ("POJEDYNCZY", (0.92, 0.78, 0.22, 1), lambda: self.set_mode("single")),
            ("MULTI EPG", C_CYAN, lambda: self.set_mode("multi")),
        ):
            btn = PillButton(text=txt, accent=col, font_size=14)
            btn.bind(on_release=lambda *a, f=fn: f())
            bbar.add_widget(btn)
        right_col.add_widget(bbar)

        root.add_widget(right_col)
        self.add_widget(root)
        Clock.schedule_interval(self._update_clock, 1.0)
        self._update_clock(0)

    def _show_loading_state(self, message="Pobieram EPG z dekodera"):
        self.body_container.clear_widgets()
        self.body_container.add_widget(self.loading_panel)
        self.loading_panel.start(message)

    def _stop_loading_state(self):
        ev = getattr(self, "_epg_loading_ev", None)

        if ev is not None:
            ev.cancel()
            self._epg_loading_ev = None

        self.loading_panel.stop()

    def _refresh_lbtn_focus(self):
        for i, b in enumerate(self._lbtn_widgets):
            b.set_tv_focus(self._lbtn_focus and i == self._lbtn_idx, danger=(i == 2))

    def _enter_lbtn_focus(self, idx=0):
        self._lbtn_focus = True
        self._lbtn_idx = idx
        self._refresh_lbtn_focus()
        self.toast_lbl.text = "Pasek EPG / MENU / EXIT   •   ◄► wybór   •   OK zatwierdź   •   ▲▼ powrót"

    def _exit_lbtn_focus(self):
        if self._lbtn_focus:
            self._lbtn_focus = False
            self._refresh_lbtn_focus()
            self.toast_lbl.text = ""

    def on_enter(self):
        self._exit_lbtn_focus()
        self._sync_pig()
        Clock.schedule_once(lambda dt: self._sync_pig(), 0.08)
        Clock.schedule_once(lambda dt: self._sync_pig(), 0.25)
        if self._pending_fetch_mode:
            mode = self._pending_fetch_mode
            self._pending_fetch_mode = None
            Clock.schedule_once(lambda dt, m=mode: self._trigger_fetch_for_mode(m), 0.05)

    def on_leave(self):
        self._req_id += 1
        self._pending_fetch_mode = None
        self._stop_loading_state()
        self._exit_lbtn_focus()
        if self._sim_ev is not None:
            self._sim_ev.cancel()
            self._sim_ev = None
        if self._left_timer:
            self._left_timer.cancel()
            self._left_timer = None

    def _sync_pig(self, *args):
        app = App.get_running_app()
        if app and app.root and app.root.current == "epg":
            self.video_backend.sync_pig_widget(self.pig_frame)

    def _update_clock(self, dt):
        now = datetime.datetime.now()
        self.clock_lbl.text = now.strftime("%H:%M:%S")
        self.date_lbl.text = f"{PL_DAYS[now.weekday()]} {now.day} {PL_MONTHS[now.month]} {now.year}"

    def _open_settings(self):
        self._exit_lbtn_focus()
        App.get_running_app().root.current = "settings"

    def _toggle_info_single(self):
        self._exit_lbtn_focus()
        self.set_mode("info" if self.mode != "info" else "single")

    def _on_pig_touch(self, widget, touch):
        if widget.collide_point(*touch.pos) and touch.button == "left" and self.channel_item:
            App.get_running_app().main_screen.play_channel_fullscreen(self.channel_item)
            return True
        return False

    def go_back(self):
        self._exit_lbtn_focus()
        app = App.get_running_app()
        if self.return_screen == "player" and self.channel_item and self.video_backend.is_embedded:
            app.main_screen.play_channel_fullscreen(self.channel_item)
        else:
            app.root.current = "main"

    def open_for_channel(self, channel_item, bouquet_items, bouquet_ref,
                         return_screen="main", start_mode="single", initial_now_ev=None):
        self._req_id += 1
        self._exit_lbtn_focus()
        self.channel_item = channel_item
        self.bouquet_items = [it for it in bouquet_items if it["type"] == "channel"]
        self.bouquet_ref = bouquet_ref
        self.return_screen = return_screen
        app = App.get_running_app()
        self._epg_active_is_backup = bool(
            app and app.main_screen and (app.main_screen._webif_active_is_backup or app.main_screen._using_backup_decoder)
        )
        self.toast_lbl.text = ""
        self.single_events, self.multi_rows, self.sel_idx = [], [], 0
        self.row_widgets = []
        self.tbl_box.clear_widgets()
        self.mode = start_mode

        sref = channel_item.get("sref", "")
        name = clean_epg_text(channel_item.get("name", ""), single_line=True)
        self.left_ch_name.text = self.hdr_channel.text = name
        self._update_event_headers(name, initial_now_ev or {})
        self.left_picon.opacity = self.pig_image.opacity = 0
        self.picon_manager.get_picon(sref, name, self._on_picon)

        self._stop_loading_state()
        self.body_container.clear_widgets()
        self._epg_open_started = time.perf_counter()

        self._pending_fetch_mode = start_mode

    def _trigger_fetch_for_mode(self, mode):
        if mode == "multi":
            self._fetch_multi_epg()
        else:
            self._fetch_single_epg()

    def _on_picon(self, sref, tex):
        if self.channel_item and self.channel_item.get("sref") == sref and tex:
            self.left_picon.texture, self.left_picon.opacity = tex, 1.0
            if not (self.video_backend.is_embedded and self.video_backend.is_playing):
                self.pig_image.texture, self.pig_image.opacity = tex, 0.85

    def set_mode(self, mode, fetch=False):
        if self.mode != mode:
            self._req_id += 1
            self._stop_loading_state()

        self.mode = mode
        if mode == "info":
            if not self.single_events or fetch:
                self._stop_loading_state()
                self._fetch_single_epg(force=fetch)
            else:
                self._stop_loading_state()
                self.body_container.clear_widgets()
                self.body_container.add_widget(self.info_scroll)
                self._render_info_view()
        elif mode == "single":
            self.th1.text, self.th2.text, self.th3.text, self.th4.text = "DATA", "GODZINA", "AUDYCJA", "CZAS"
            if not self.single_events or fetch:
                self._stop_loading_state()
                self._fetch_single_epg(force=fetch)
            else:
                self._stop_loading_state()
                self.body_container.clear_widgets()
                self.body_container.add_widget(self.table_view)
                self._render_single_table()
        elif mode == "multi":
            self.th1.text, self.th2.text, self.th3.text, self.th4.text = "KANAŁ", "TERAZ", "AUDYCJA  /  NASTĘPNIE", "KONIEC"
            self._stop_loading_state()
            self.body_container.clear_widgets()
            self.row_widgets = []
            self.multi_rows = []
            self.tbl_box.clear_widgets()
            self.toast_lbl.text = ""
            self._fetch_multi_epg()

    def _get_epg_profiles(self, cfg):
        return get_ordered_webif_profiles(cfg, prefer_backup=self._epg_active_is_backup)

    def _fetch_single_epg(self, force=False):
        if not self.channel_item:
            return

        self._req_id += 1
        rid = self._req_id

        self._stop_loading_state()

        started = time.perf_counter()

        def delayed_loading(dt):
            self._epg_loading_ev = None

            app = App.get_running_app()

            if (
                rid == self._req_id
                and self.mode in ("single", "info")
                and app
                and app.root
                and app.root.current == "epg"
            ):
                self._show_loading_state(
                    "Wczytywanie EPG"
                )

        self._epg_loading_ev = Clock.schedule_once(
            delayed_loading, 0.35
        )

        sref = self.channel_item.get("sref", "")
        app = App.get_running_app()
        data_dir = app.user_data_dir

        cfg = dict(app.config_data)
        profiles = self._get_epg_profiles(cfg)

        def fetch(prof, ref):
            base = f"http://{prof['ip']}:{prof['web_port']}"
            url = f"{base}/api/epgservice?sRef={urllib.parse.quote(ref, safe='')}"

            req = make_webif_request(url, profile=prof)

            with urllib.request.urlopen(req, timeout=8) as r:
                evs = clean_epg_events(
                    json.loads(r.read().decode("utf-8")).get("events", [])
                )

            if not evs and is_e2iplayer_sref(ref):
                alt = short_sref(ref)

                if alt and alt != ref:
                    url = f"{base}/api/epgservice?sRef={urllib.parse.quote(alt, safe='')}"
                    req = make_webif_request(url, profile=prof)

                    with urllib.request.urlopen(req, timeout=6) as r:
                        evs = clean_epg_events(
                            json.loads(r.read().decode("utf-8")).get("events", [])
                        )

            return evs

        def worker():
            from epg_runtime_pro import fetch_service

            evs, prof, status = [], None, "CACHE_MISS"

            cache_fresh = False

            if not force and profiles:
                try:
                    from epg_runtime_pro import get_runtime

                    cache, _ = get_runtime(data_dir)

                    preferred = profiles[0]
                    source = cache.source_key(preferred)

                    local = cache.read(source, sref)

                    current, upcoming = cache.now_next(local)

                    age = cache.age(source, sref)

                    if local and (current or upcoming):
                        evs = local
                        prof = preferred

                        cache_fresh = (
                            age is not None
                            and 0 <= age < cache.TTL
                            and current is not None
                            and upcoming is not None
                        )

                        status = (
                            "CACHE_INSTANT"
                            if cache_fresh
                            else "CACHE_STALE"
                        )

                except Exception as exc:
                    print(
                        "[SIECIOR_EPG_PRO] INSTANT_READ_ERROR",
                        type(exc).__name__
                    )

            if not evs:
                evs, prof, status = fetch_service(
                    data_dir, profiles, sref, fetch,
                    priority=0, force=force,
                )

            elapsed = (
                time.perf_counter() - started
            ) * 1000

            print(
                "[SIECIOR_EPG_PRO]",
                status,
                "events=" + str(len(evs)),
                "delivery_ms=%.2f" % elapsed,
            )

            err = "" if evs else "Brak dostepnych danych EPG."
            notice = ""
            used_backup = bool(prof and prof.get("is_backup"))

            if status in ("OFFLINE_CACHE", "RETRY_COOLDOWN") and evs:
                notice = "EPG CACHE PRO - OFFLINE"
            elif status in ("CACHE_HIT", "CACHE_INSTANT"):
                notice = "EPG CACHE PRO"

            elif status == "CACHE_STALE":
                notice = "EPG CACHE PRO - aktualizacja w tle"

            if used_backup:
                notice = (notice + " | " if notice else "") + "Dekoder zapasowy"

            Clock.schedule_once(
                lambda dt: self._on_single_epg(
                    rid, evs, err, notice, used_backup
                )
            )

            if status == "CACHE_STALE":
                # Refresh the persistent cache without
                # replacing the user's active EPG view.
                fetch_service(
                    data_dir, profiles, sref, fetch,
                    priority=10, force=False,
                )

        threading.Thread(
            target=worker, daemon=True
        ).start()

    def _on_single_epg(self, rid, events, err_msg="", notice_msg="", used_backup=False):
        if rid != self._req_id:
            return
        self._stop_loading_state()

        app = App.get_running_app()

        if not app or not app.root or app.root.current != "epg":
            return

        started = getattr(self, "_epg_open_started", None)

        if started is not None:
            elapsed = (
                time.perf_counter() - started
            ) * 1000

            print(
                "[SIECIOR_EPG_PRO] OPEN_TO_APPLY",
                "%.2f ms" % elapsed
            )

            self._epg_open_started = None
        if not err_msg:
            self._epg_active_is_backup = bool(used_backup)
        now_ts = time.time()
        self.single_events = [e for e in events if (e.get("begin_timestamp") or 0) + (e.get("duration_sec") or 0) >= now_ts - 60] or events
        self.sel_idx = 0
        if err_msg:
            self.toast_lbl.text = err_msg
        elif notice_msg:
            self.toast_lbl.text = notice_msg
        if self.mode == "info":
            self.body_container.clear_widgets()
            self.body_container.add_widget(self.info_scroll)
            self._render_info_view(err_msg)
        elif self.mode == "single":
            self.th1.text, self.th2.text, self.th3.text, self.th4.text = "DATA", "GODZINA", "AUDYCJA", "CZAS"
            self.body_container.clear_widgets()
            self.body_container.add_widget(self.table_view)
            self._render_single_table(err_msg)

    def _render_single_table(self, err_msg=""):
        if self.multi_hdr.parent is self.table_view:
            self.table_view.remove_widget(self.multi_hdr)

        if self.tbl_hdr.parent is None:
            self.table_view.add_widget(
                self.tbl_hdr,
                index=len(self.table_view.children),
            )

        self.tbl_box.clear_widgets()
        self.row_widgets = []
        if not self.single_events:
            txt = err_msg or "Brak danych EPG dla tego kanału."
            self.tbl_box.add_widget(make_label(txt, 15, C_ERROR if err_msg else C_MUTED, halign="center",
                                               size_hint_y=None, height=dp(60)))
            self.tbl_desc.text = ""
            self.details_time.text = ""
            self.details_scroll.scroll_y = 1
            return

        rid = self._req_id
        events_slice = self.single_events[:100]

        def add_batch(start_i):
            if rid != self._req_id or self.mode != "single":
                return
            end_i = min(len(events_slice), start_i + 24)
            for i in range(start_i, end_i):
                ev = events_slice[i]
                b, d = ev.get("begin_timestamp") or 0, ev.get("duration_sec") or 0
                row = EPGTableRow(i, self._on_table_row_click)
                row.col1.text = fmt_epg_date_short(b)
                row.col2.text = f"{fmt_epg_time(b)} - {fmt_epg_time(b + d)}" if b else ""
                row.col3.text = f"[b]{escape_markup(clean_epg_text(ev.get('title', ''), single_line=True))}[/b]"
                row.col4.text = f"{int(d // 60)} min" if d else ""
                self.tbl_box.add_widget(row)
                self.row_widgets.append(row)
            if start_i == 0:
                self.sel_idx = max(0, min(self.sel_idx, len(self.row_widgets) - 1))
                self._highlight_table_row()
            if end_i < len(events_slice):
                Clock.schedule_once(lambda dt, nxt=end_i: add_batch(nxt), 0.015)

        add_batch(0)

    def _fetch_multi_epg(self):
        if not self.bouquet_ref:
            self._stop_loading_state()
            return

        self._req_id += 1
        rid = self._req_id
        bref = self.bouquet_ref

        self._stop_loading_state()

        started = time.perf_counter()

        def delayed_loading(dt):
            self._epg_loading_ev = None

            app = App.get_running_app()

            if (
                rid == self._req_id
                and self.mode == "multi"
                and app
                and app.root
                and app.root.current == "epg"
                and getattr(self, "_multi_render_rid", None) != rid
            ):
                self._show_loading_state(
                    "Wczytywanie Multi EPG"
                )

        self._epg_loading_ev = Clock.schedule_once(
            delayed_loading, 0.35
        )

        app = App.get_running_app()
        data_dir = app.user_data_dir
        cfg = dict(app.config_data)

        refs = [
            item["sref"]
            for item in self.bouquet_items
            if item.get("sref")
        ]
        profiles = self._get_epg_profiles(cfg)

        def fetch_one(prof, bref, kind):
            base = f"http://{prof['ip']}:{prof['web_port']}"
            ref = urllib.parse.quote(bref, safe="")
            url = f"{base}/api/epg{kind}?bRef={ref}"

            req = make_webif_request(url, profile=prof)

            with urllib.request.urlopen(req, timeout=8) as r:
                return clean_epg_events(
                    json.loads(r.read().decode("utf-8")).get("events", [])
                )

        def build_map(events):
            mapping = {}

            for event in events:
                ref = event.get("sref")

                if not ref:
                    continue

                mapping[ref] = event

                short = short_sref(ref)

                if short and short != ref:
                    mapping.setdefault(short, event)

            return mapping

        def worker():
            from epg_runtime_pro import fetch_bouquet_pro

            now_map, next_map = {}, {}
            err_msg = "Brak dostepnych danych Multi EPG."
            notice_msg = ""
            used_backup = False

            local_published = [False]

            def publish_local(events_now, events_next, profile):
                local_now = build_map(events_now)
                local_next = build_map(events_next)
                backup = bool(profile.get("is_backup"))

                if not local_now and not local_next:
                    return

                local_published[0] = True

                notice = "EPG CACHE PRO - aktualizacja w tle"

                if backup:
                    notice += " | Dekoder zapasowy"

                print(
                    "[SIECIOR_EPG_PRO] MULTI_LOCAL_FIRST",
                    "delivery_ms=%.2f" % (
                        (time.perf_counter() - started) * 1000
                    )
                )

                Clock.schedule_once(
                    lambda dt, nm=local_now, nx=local_next,
                           msg=notice, bk=backup:
                        self._on_multi_epg(
                            rid, nm, nx, "", msg, bk
                        )
                )

            for prof in profiles:
                try:
                    evs_now, evs_next = fetch_bouquet_pro(
                        data_dir, prof, bref, refs, fetch_one,
                        on_local=lambda en, ex, p=prof:
                            publish_local(en, ex, p),
                    )

                    now_map = build_map(evs_now)
                    next_map = build_map(evs_next)

                    if not now_map and not next_map:
                        continue

                    err_msg = ""
                    used_backup = bool(prof["is_backup"])

                    notice_msg = "EPG CACHE PRO"

                    if used_backup:
                        notice_msg += " | Dekoder zapasowy"

                    break

                except Exception:
                    continue

            if err_msg and local_published[0]:
                def offline_notice(dt):
                    if rid == self._req_id and self.mode == "multi":
                        self.toast_lbl.text = "EPG CACHE PRO - OFFLINE"

                Clock.schedule_once(offline_notice)
                return

            print(
                "[SIECIOR_EPG_PRO] MULTI_FINAL",
                "delivery_ms=%.2f" % (
                    (time.perf_counter() - started) * 1000
                )
            )

            Clock.schedule_once(
                lambda dt: self._on_multi_epg(
                    rid,
                    now_map,
                    next_map,
                    err_msg,
                    notice_msg,
                    used_backup,
                )
            )

        threading.Thread(
            target=worker,
            daemon=True,
        ).start()

    def _on_multi_epg(self, rid, now_map, next_map, err_msg="", notice_msg="", used_backup=False):
        if rid != self._req_id or self.mode != "multi":
            return
        app = App.get_running_app()

        if not app or not app.root or app.root.current != "epg":
            return

        self._stop_loading_state()

        def event_text(event, current=False):
            if not event or not event.get("title"):
                return "[color=#6D7682]Brak danych EPG[/color]"

            b = event.get("begin_timestamp") or 0
            d = event.get("duration_sec") or 0

            time_text = fmt_epg_time(b) if b else "--:--"

            if current and b and d:
                time_text += " - " + fmt_epg_time(b + d)

            title = escape_markup(clean_epg_text(
                event.get("title", ""),
                single_line=True,
            ))

            accent = "#53C6EF" if current else "#48BF84"

            return (
                f"[size=11sp][color={accent}]"
                f"{time_text}[/color][/size]\n"
                f"[color=#F2F5FA]{title}[/color]"
            )


        if getattr(self, "_multi_render_rid", None) == rid:
            if err_msg:
                self.toast_lbl.text = "EPG CACHE PRO - OFFLINE"
                return

            changed_count = 0

            for idx, rec in enumerate(self.multi_rows):
                sref = rec["ch"]["sref"]
                sh = short_sref(sref)

                new_now = now_map.get(sref) or now_map.get(sh)
                new_next = next_map.get(sref) or next_map.get(sh)

                if rec["now"] == new_now and rec["next"] == new_next:
                    continue

                rec["now"] = new_now
                rec["next"] = new_next

                if idx < len(self.row_widgets):
                    row = self.row_widgets[idx]
                    row.col3.text = event_text(new_now, current=True)
                    row.col4.text = event_text(new_next)

                changed_count += 1

            self._epg_active_is_backup = bool(used_backup)
            self.toast_lbl.text = notice_msg or "EPG CACHE PRO"

            if (
                changed_count
                and 0 <= self.sel_idx < len(self.multi_rows)
            ):
                rec = self.multi_rows[self.sel_idx]
                self._update_event_headers(
                    rec["ch"]["name"], rec["now"] or {}
                )

            print(
                "[SIECIOR_EPG_PRO] MULTI_REFRESH_IN_PLACE",
                "changed=" + str(changed_count)
            )
            return

        self._multi_render_rid = rid
        if not err_msg:
            self._epg_active_is_backup = bool(used_backup)
        self.body_container.clear_widgets()
        self.body_container.add_widget(self.table_view)
        self.multi_rows, self.row_widgets = [], []
        self.tbl_box.clear_widgets()
        if self.tbl_hdr.parent is self.table_view:
            self.table_view.remove_widget(self.tbl_hdr)

        if self.multi_hdr.parent is None:
            self.table_view.add_widget(
                self.multi_hdr,
                index=len(self.table_view.children),
            )
        if err_msg:
            self.toast_lbl.text = err_msg
        elif notice_msg:
            self.toast_lbl.text = notice_msg

        cur_sref = self.channel_item.get("sref", "") if self.channel_item else ""
        start_sel = 0
        for idx, ch in enumerate(self.bouquet_items):
            sref = ch["sref"]
            sh = short_sref(sref)
            self.multi_rows.append({
                "ch": ch,
                "now": now_map.get(sref) or now_map.get(sh),
                "next": next_map.get(sref) or next_map.get(sh),
            })
            if sref == cur_sref:
                start_sel = idx

        if not self.multi_rows:
            self.tbl_desc.text = ""
            self.details_time.text = ""
            self.details_scroll.scroll_y = 1
            self.tbl_box.add_widget(make_label("Brak kanałów w bieżącym bukiecie.", 15, C_MUTED, halign="center",
                                               size_hint_y=None, height=dp(60)))
            return

        total = len(self.multi_rows)
        highlighted = [False]

        def add_batch(start_i):
            if rid != self._req_id or self.mode != "multi":
                return
            end_i = min(total, start_i + 25)
            for idx in range(start_i, end_i):
                rec = self.multi_rows[idx]
                ch, ev_now, ev_nxt = rec["ch"], rec["now"], rec["next"]
                row = EPGTableRow(
                    idx, self._on_table_row_click
                )

                row.height = dp(46)

                row.col1.size_hint_x = 0.23
                row.col1.color = C_MINT
                row.col1.shorten = True
                row.col1.text = (
                    f"{ch['num']}. "
                    + clean_epg_text(
                        ch["name"], single_line=True
                    )
                )

                row.remove_widget(row.col2)

                channel_cell = BoxLayout(
                    orientation="horizontal",
                    size_hint_x=0.23,
                    spacing=dp(6),
                )

                picon = Image(
                    allow_stretch=True,
                    keep_ratio=True,
                    size_hint=(None, None),
                    size=(dp(48), dp(30)),
                    pos_hint={"center_y": 0.5},
                    opacity=0,
                )

                row.remove_widget(row.col1)
                row.col1.size_hint_x = 1

                channel_cell.add_widget(picon)
                channel_cell.add_widget(row.col1)

                row.add_widget(
                    channel_cell,
                    index=len(row.children),
                )

                row.epg_picon = picon
                row.epg_picon_sref = ch["sref"]

                def picon_ready(
                    ref, tex, target=row, request_id=rid
                ):
                    if request_id != self._req_id:
                        return
                    if self.mode != "multi":
                        return
                    if ref != target.epg_picon_sref:
                        return

                    target.epg_picon.texture = tex
                    target.epg_picon.opacity = 1 if tex else 0

                self.picon_manager.get_picon(
                    ch["sref"],
                    ch["name"],
                    picon_ready,
                )

                row.col3.size_hint_x = 0.385
                row.col4.size_hint_x = 0.385

                row.col3.markup = True
                row.col4.markup = True

                for col in (row.col3, row.col4):
                    col.halign = "left"
                    col.valign = "middle"
                    col.shorten = False
                    col.font_size = sp(13)

                row.col3.text = event_text(
                    ev_now, current=True
                )

                row.col4.text = event_text(ev_nxt)

                self.tbl_box.add_widget(row)
                self.row_widgets.append(row)

            if not highlighted[0] and len(self.row_widgets) > start_sel:
                self.sel_idx = start_sel
                self._highlight_table_row()
                highlighted[0] = True
            elif start_i == 0 and not highlighted[0] and self.row_widgets:
                self.sel_idx = 0
                self._highlight_table_row()
                highlighted[0] = True

            if end_i < total:
                Clock.schedule_once(lambda dt, nxt=end_i: add_batch(nxt), 0.015)

        add_batch(0)

    def _on_table_row_click(self, idx):
        self._exit_lbtn_focus()
        if idx == self.sel_idx:
            self._activate_selected()
        else:
            self.sel_idx = idx
            self._highlight_table_row()

    def _highlight_table_row(self):
        if not self.row_widgets:
            return
        self.sel_idx = max(0, min(self.sel_idx, len(self.row_widgets) - 1))
        for i, rw in enumerate(self.row_widgets):
            rw.set_selected(i == self.sel_idx)
        self.tbl_scroll.scroll_to(self.row_widgets[self.sel_idx], padding=dp(36), animate=False)

        if self.mode == "single" and self.sel_idx < len(self.single_events):
            ev = self.single_events[self.sel_idx]
            self._update_event_headers(self.channel_item.get("name", ""), ev)
        elif self.mode == "multi" and self.sel_idx < len(self.multi_rows):
            rec = self.multi_rows[self.sel_idx]
            ev = rec["now"] or {}
            self._update_event_headers(rec["ch"]["name"], ev)

    def _update_event_headers(self, ch_name, ev):
        ch_clean = clean_epg_text(ch_name, single_line=True)
        title = clean_epg_text(ev.get("title", ""), single_line=True) if ev else ""
        b, d = (ev.get("begin_timestamp") or 0) if ev else 0, (ev.get("duration_sec") or 0) if ev else 0
        now_ts = time.time()
        self.hdr_channel.text = self.left_ch_name.text = ch_clean
        self.left_ev_title.text, self.left_sub_title.text = (title or ch_clean), title
        description = clean_epg_text(
            (ev.get("longdesc") or ev.get("shortdesc") or "")
            if ev else "",
            single_line=False,
        )

        self.tbl_desc.text = (
            description or "Brak szczegółowego opisu audycji."
        )

        self.details_scroll.scroll_y = 1

        self.details_time.text = (
            f"{fmt_epg_time(b)} - {fmt_epg_time(b + d)}"
            f"  |  {int(d // 60)} min"
            if b > 0 and d > 0 else ""
        )

        if b > 0 and d > 0:
            t1, t2 = fmt_epg_time(b), fmt_epg_time(b + d)
            self.hdr_time.text = f"{fmt_epg_date_short(b)}, {t1} - {t2}"
            self.hdr_dur.text = f"{int(d // 60)} min"
            self.left_start.text, self.left_end.text = t1, t2
            self.left_progress.set_progress(max(0.0, min(1.0, (now_ts - b) / d)) if b <= now_ts else 0.0, visible=True)
        else:
            self.hdr_time.text = self.hdr_dur.text = self.left_start.text = self.left_end.text = ""
            self.left_progress.set_progress(0.0, visible=False)

    def _render_info_view(self, err_msg=""):
        if not self.single_events:
            self.info_text.text = err_msg or "Brak danych EPG dla wybranego kanału."
            return
        self.sel_idx = max(0, min(self.sel_idx, len(self.single_events) - 1))
        ev = self.single_events[self.sel_idx]
        self._update_event_headers(self.channel_item.get("name", "") if self.channel_item else "", ev)
        self._set_info_markup(ev, None)
        # Krótkie opóźnienie: przy przewijaniu ▲/▼ zapytanie idzie tylko dla audycji, na której się zatrzymano
        if self._sim_ev is not None:
            self._sim_ev.cancel()
            self._sim_ev = None
        self._sim_req_id += 1
        self._sim_ev = Clock.schedule_once(lambda dt, e=ev: self._fetch_similar_events(e), 0.35)

    def _set_info_markup(self, ev, similar_lines):
        title = escape_markup(clean_epg_text(ev.get("title") or "", single_line=True))
        shortd = escape_markup(clean_epg_text(ev.get("shortdesc") or "", single_line=False))
        longd = escape_markup(clean_epg_text(ev.get("longdesc") or "", single_line=False))
        parts = []
        if title:
            parts.append(f"[color=#F2F5FA][b]{title}[/b][/color]\n")
        if shortd and shortd != title:
            parts.append(f"[color=#D5DCE4]{shortd}[/color]\n")
        parts.append(f"[color=#C4CDD8]{longd}[/color]\n" if longd else ("" if shortd else "[color=#7A8492]Brak opisu audycji.[/color]\n"))
        if similar_lines is None:
            parts.append("\n[color=#7A8492]Szukam podobnych audycji...[/color]")
        elif similar_lines:
            parts.append("\n[color=#F2F5FA]Podobne audycje:[/color]")
            parts.extend(f"[color=#B5C0CE]{escape_markup(ln)}[/color]" for ln in similar_lines)
        self.info_text.text = "\n".join(parts)

    def _fetch_similar_events(self, ev):
        title = clean_epg_text(ev.get("title") or "", single_line=True)
        if not title:
            return self._set_info_markup(ev, [])
        self._sim_req_id += 1
        rid = self._sim_req_id
        q = title.split(":")[0].strip() if ":" in title and len(title.split(":")[0].strip()) >= 5 else title
        cfg = dict(App.get_running_app().config_data)
        profiles = self._get_epg_profiles(cfg)

        def worker():
            lines = []
            for prof in profiles:
                url = f"http://{prof['ip']}:{prof['web_port']}/api/epgsearch?search={urllib.parse.quote(q)}"
                try:
                    req = make_webif_request(url, profile=prof)
                    with urllib.request.urlopen(req, timeout=5) as r:
                        evs = clean_epg_events(json.loads(r.read().decode("utf-8")).get("events", []))
                    for e in evs:
                        if e.get("id") == ev.get("id"):
                            continue
                        b = e.get("begin_timestamp") or 0
                        if b > 0:
                            dt = datetime.datetime.fromtimestamp(b)
                            sname = clean_epg_text(e.get("sname", ""), single_line=True)
                            lines.append(f"{dt.day} {PL_MONTHS_SHORT[dt.month]} {dt.year}, {dt.strftime('%H:%M')} - {sname}")
                            if len(lines) >= 6:
                                break
                    break
                except Exception:
                    continue
            Clock.schedule_once(lambda dt: self._apply_similar(rid, ev, lines))

        threading.Thread(target=worker, daemon=True).start()

    def _apply_similar(self, rid, ev, lines):
        if rid == self._sim_req_id and self.mode == "info":
            self._set_info_markup(ev, lines)

    def add_timer_for_selected(self):
        ev, sref = None, self.channel_item.get("sref", "") if self.channel_item else ""
        if self.mode in ("single", "info") and self.sel_idx < len(self.single_events):
            ev = self.single_events[self.sel_idx]
        elif self.mode == "multi" and self.sel_idx < len(self.multi_rows):
            rec = self.multi_rows[self.sel_idx]
            sref, ev = rec["ch"]["sref"], rec["now"]

        event_id = ev.get("id") if ev else None
        if not sref or not event_id:
            self.toast_lbl.text = "Brak ID audycji do dodania timera."
            return
        cfg = dict(App.get_running_app().config_data)
        profiles = self._get_epg_profiles(cfg)
        if profiles and profiles[0]["is_backup"]:
            self.toast_lbl.text = f"Wysyłam timer do dekodera zapasowego ({profiles[0]['ip']})..."
        else:
            self.toast_lbl.text = "Wysyłam timer do dekodera..."

        def worker():
            msg = "Błąd dodawania timera"
            for prof in profiles:
                url = f"http://{prof['ip']}:{prof['web_port']}/api/timeraddbyeventid?sRef={urllib.parse.quote(sref, safe='')}&eventid={event_id}"
                try:
                    req = make_webif_request(url, profile=prof)
                    with urllib.request.urlopen(req, timeout=5) as r:
                        res = json.loads(r.read().decode("utf-8"))
                        raw_msg = clean_epg_text(res.get("message") or "", single_line=True)
                        base_msg = raw_msg or ("Timer dodany pomyślnie!" if res.get("result") else "Nie udało się dodać timera")
                        msg = f"[Zapasowy {prof['ip']}] {base_msg}" if prof["is_backup"] else base_msg
                    break
                except urllib.error.HTTPError as e:
                    msg = f"Błąd 401 ({prof['ip']}): wymagane logowanie OpenWebif" if e.code == 401 else f"Błąd HTTP {e.code} ({prof['ip']})"
                except Exception as e:
                    msg = f"Błąd timera ({prof['ip']}): {e}"
            Clock.schedule_once(lambda dt: setattr(self.toast_lbl, "text", msg))

        threading.Thread(target=worker, daemon=True).start()

    def _activate_selected(self):
        if self.mode == "single":
            self.set_mode("info")
        elif self.mode == "info":
            self.set_mode("single")
        elif self.mode == "multi" and self.sel_idx < len(self.multi_rows):
            App.get_running_app().main_screen.play_channel_fullscreen(self.multi_rows[self.sel_idx]["ch"])

    def _delayed_prev_mode(self, dt):
        self._left_timer = None
        prv = {"single": "info", "info": "multi", "multi": "single"}
        self.set_mode(prv.get(self.mode, "single"))

    def handle_dpad(self, key):
        if self._lbtn_focus:
            if key == 276:
                self._lbtn_idx = (self._lbtn_idx - 1) % len(self._lbtn_widgets)
                self._refresh_lbtn_focus()
                return True
            if key == 275:
                self._lbtn_idx = (self._lbtn_idx + 1) % len(self._lbtn_widgets)
                self._refresh_lbtn_focus()
                return True
            if key in (13, 271, 23):
                fn = self._lbtn_actions[self._lbtn_idx]
                self._exit_lbtn_focus()
                fn()
                return True
            if key in (273, 274, 27):
                self._exit_lbtn_focus()
                return True
            return True

        if key == 27:
            if self._left_timer:
                self._left_timer.cancel()
                self._left_timer = None
            self.go_back()
            return True
        if key == 276:
            if self._left_timer is not None:
                self._left_timer.cancel()
                self._left_timer = None
                self._enter_lbtn_focus(0)
            else:
                self._left_timer = Clock.schedule_once(self._delayed_prev_mode, 0.25)
            return True

        if self._left_timer is not None:
            self._left_timer.cancel()
            self._left_timer = None

        if key == 273:
            if self.mode == "info" and self.single_events:
                self.sel_idx = (self.sel_idx - 1) % len(self.single_events)
                self._render_info_view()
            elif self.row_widgets:
                self.sel_idx = max(0, self.sel_idx - 1)
                self._highlight_table_row()
            return True
        if key == 274:
            if self.mode == "info" and self.single_events:
                self.sel_idx = (self.sel_idx + 1) % len(self.single_events)
                self._render_info_view()
            elif self.row_widgets:
                self.sel_idx = min(len(self.row_widgets) - 1, self.sel_idx + 1)
                self._highlight_table_row()
            return True
        if key == 275:
            nxt = {"single": "multi", "multi": "info", "info": "single"}
            self.set_mode(nxt.get(self.mode, "single"))
            return True
        if key in (13, 271, 23):
            self._activate_selected()
            return True
        if key == ord("m"):
            self._open_settings()
            return True
        if key == ord("1"):
            self.set_mode("info")
            return True
        if key == ord("2"):
            self.add_timer_for_selected()
            return True
        if key == ord("3"):
            self.set_mode("single")
            return True
        if key == ord("4"):
            self.set_mode("multi")
            return True
        return False



# SIECIOR PERFORMANCE ENGINE

from functools import wraps as _perf_wraps

def _siecior_perf(label):
    def decorate(func):
        @_perf_wraps(func)
        def wrapper(*args, **kwargs):
            started = time.perf_counter()
            try:
                return func(*args, **kwargs)
            finally:
                elapsed = (time.perf_counter() - started) * 1000.0
                print(
                    f"[SIECIOR_PERF] {label} {elapsed:.2f} ms",
                    flush=True
                )
        return wrapper
    return decorate


class EnigmaChannelSelectionScreen(Screen):
    VISIBLE_ROWS = 14 if platform == "android" else 16
    EPG_REFRESH_SEC = 60.0

    def __init__(self, video_backend, picon_manager, **kwargs):
        super().__init__(**kwargs)
        self.video_backend = video_backend
        self.picon_manager = picon_manager
        self.bouquets, self.bouquet_idx = [], 0
        self.items, self.selected_idx, self.top_idx = [], 0, 0
        self.epg_now, self.epg_next, self.epg_service_cache = {}, {}, {}
        self._epg_b_req = self._epg_s_req = 0
        self._e2i_probe_req = 0
        self._e2i_probe_ts = 0.0
        self.e2i_proxy_active = False
        self.e2i_proxy_active_backup = False
        self._e2i_variants_cache = {}
        self._e2i_selected_idx = {}
        self._e2i_var_req = 0
        self._play_attempt_id = 0
        self._active_stream_ip = ""
        self._webif_active_ip = ""
        self._webif_active_is_backup = False
        self._using_backup_decoder = False
        self._failover_tried = False
        self._failover_ctx = None
        # Po failoverze przez PRIMARY_RETRY_SEC kolejne kanały startują od razu z dekodera zapasowego
        self.PRIMARY_RETRY_SEC = 60.0
        self._primary_down_until = 0.0
        self._failover_ev = None
        self._backup_err_ev = None
        self._backup_err_notified = False
        self._detail_ev = None
        self._pig_auto_ev = None
        self._toast_until = 0.0
        self.active_modal = None
        self.playing_item = None
        self._lbtn_focus = False
        self._lbtn_idx = 0
        self._left_timer = None

        root = BoxLayout(orientation="horizontal", padding=dp(8), spacing=dp(8))

        left_col = BoxLayout(orientation="vertical", size_hint_x=0.35, spacing=dp(6))
        left_box = EnigmaFrame(bg=C_PANEL, border=C_BORDER, radius=10, orientation="vertical",
                               padding=(dp(12), dp(8)), spacing=dp(5))

        self.bouquet_lbl = make_label("Enigma2 TV", 20, C_CYAN, halign="center", size_hint_y=None, height=dp(24))
        self.sel_ch_lbl = make_label("Łączenie z dekoderem...", 19, C_WHITE, halign="center", bold=True, size_hint_y=None, height=dp(24))
        left_box.add_widget(self.bouquet_lbl)
        left_box.add_widget(self.sel_ch_lbl)

        self.pig_frame = EnigmaFrame(bg=(0.01, 0.015, 0.025, 1), border=C_BORDER, radius=6,
                                     padding=dp(3), size_hint_y=0.40)
        self.pig_image = Image(allow_stretch=True, keep_ratio=True, opacity=0)
        self.pig_frame.add_widget(self.pig_image)
        self.pig_frame.bind(pos=self._sync_pig, size=self._sync_pig, on_touch_down=self._on_pig_touch)
        left_box.add_widget(self.pig_frame)

        self.epg_title_lbl = make_label("", 17, C_CYAN, halign="center", size_hint_y=None, height=dp(24))
        self.epg_desc_lbl = make_label("", 15, C_WHITE, valign="top", shorten=False, size_hint_y=0.26)
        left_box.add_widget(self.epg_title_lbl)
        left_box.add_widget(self.epg_desc_lbl)

        time_row = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(20), spacing=dp(8))
        self.epg_start_lbl = make_label("", 15, C_WHITE, bold=True, size_hint_x=None, width=dp(48), shorten=False)
        bar_holder = BoxLayout(padding=(0, dp(6)))
        self.main_progress = GradientProgressBar(framed=False)
        bar_holder.add_widget(self.main_progress)
        self.epg_end_lbl = make_label("", 15, C_WHITE, halign="right", bold=True, size_hint_x=None, width=dp(48), shorten=False)
        time_row.add_widget(self.epg_start_lbl)
        time_row.add_widget(bar_holder)
        time_row.add_widget(self.epg_end_lbl)
        left_box.add_widget(time_row)

        up_box = BoxLayout(orientation="vertical", size_hint_y=0.34, spacing=dp(1))
        self.upcoming_lbls = [make_label("", 15, markup=True) for _ in range(6)]
        for lbl in self.upcoming_lbls:
            up_box.add_widget(lbl)
        left_box.add_widget(up_box)
        left_col.add_widget(left_box)

        lbtns = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(10), padding=(dp(10), 0))
        self._lbtn_actions = [
            lambda: App.get_running_app().open_epg_from("main"),
            self.play_active_fullscreen,
            lambda: App.get_running_app().exit_application(),
        ]
        self._lbtn_widgets = []
        for txt, fn in (
            ("EPG", self._lbtn_actions[0]),
            ("PEŁNY EKRAN", self._lbtn_actions[1]),
            ("WYJDŹ", self._lbtn_actions[2]),
        ):
            b = PillButton(
                text=txt,
                accent=C_ERROR if txt == "WYJDŹ" else C_CYAN,
                font_size=15
            )
            b.bind(on_release=lambda *a, f=fn: f())
            lbtns.add_widget(b)
            self._lbtn_widgets.append(b)
        left_col.add_widget(lbtns)
        root.add_widget(left_col)

        right_col = BoxLayout(orientation="vertical", size_hint_x=0.65, spacing=dp(5))
        top_bar = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(58), spacing=dp(6))

        badge1 = EnigmaFrame(bg=(0.03, 0.035, 0.05, 1), border=C_BORDER, radius=9,
                             padding=(dp(6), dp(4)), size_hint_x=None, width=dp(128))
        self.badge_lbl = make_label("TV HD\nStreaming", 12.5, C_WHITE, halign="center", bold=True, shorten=False)
        badge1.add_widget(self.badge_lbl)
        top_bar.add_widget(badge1)

        badge2 = EnigmaFrame(bg=(0.03, 0.035, 0.05, 1), border=C_BORDER, radius=9, padding=dp(4), size_hint_x=None, width=dp(100))
        badge2.add_widget(make_label("TABLET\nEDITION", 12, C_CYAN, halign="center", bold=True, shorten=False))
        top_bar.add_widget(badge2)

        picon_box = EnigmaFrame(bg=(0.02, 0.025, 0.035, 1), border=C_BORDER, radius=9,
                                padding=dp(5), size_hint_x=None, width=dp(110))
        self.header_picon = Image(allow_stretch=True, keep_ratio=True, opacity=0)
        picon_box.add_widget(self.header_picon)
        top_bar.add_widget(picon_box)
        brand_box = BoxLayout(
            orientation="vertical",
            spacing=0,
            padding=(dp(4), dp(6), dp(4), dp(6)),
        )

        brand_title = Label(
            text="SIECIOR DNS",
            font_size=sp(24),
            bold=True,
            color=C_CYAN,
            halign="center",
            valign="middle",
        )

        brand_signature = Label(
            text="by LoTeK71",
            font_size=sp(12),
            color=C_MUTED,
            halign="center",
            valign="middle",
            size_hint_y=None,
            height=dp(16),
        )

        def sync_brand_geometry(widget, size):
            widget.text_size = size

        def fit_brand_title(widget, width):
            widget.font_size = sp(24) * min(
                1.0, max(0.1, width / dp(210))
            )

        brand_title.bind(
            size=sync_brand_geometry,
            width=fit_brand_title,
        )

        brand_signature.bind(size=sync_brand_geometry)

        brand_box.bind(
            width=lambda widget, width:
                setattr(
                    brand_signature,
                    "opacity",
                    1 if width >= dp(100) else 0
                )
        )

        brand_box.add_widget(brand_title)
        brand_box.add_widget(brand_signature)

        top_bar.add_widget(brand_box)

        clk_box = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(210), padding=(0, dp(2), dp(12), dp(2)), spacing=dp(2))
        self.clock_lbl = make_label("00:00:00", 18, C_CYAN, halign="right", valign="middle", shorten=False, size_hint_y=None, height=dp(24))
        self.day_lbl = make_label("", 11, C_CYAN, halign="right", valign="middle", shorten=False, size_hint_y=None, height=dp(13))
        self.date_lbl = make_label("", 11, C_CYAN, halign="right", valign="middle", shorten=False, size_hint_y=None, height=dp(13))
        clk_box.add_widget(self.clock_lbl)
        clk_box.add_widget(self.day_lbl)
        clk_box.add_widget(self.date_lbl)
        top_bar.add_widget(clk_box)
        right_col.add_widget(top_bar)

        self.subinfo_lbl = make_label("", 14, C_MUTED, halign="center", size_hint_y=None, height=dp(24))
        right_col.add_widget(self.subinfo_lbl)

        self.list_wrap = EnigmaFrame(bg=(0.018, 0.022, 0.032, 1), border=C_BORDER_SUB, radius=8,
                                     orientation="horizontal", padding=(dp(4), dp(4)), spacing=dp(4))
        rows_box = BoxLayout(orientation="vertical", spacing=dp(1))
        self.row_widgets = [ChannelRowWidget(i, self._on_slot_clicked) for i in range(self.VISIBLE_ROWS)]
        for rw in self.row_widgets:
            rows_box.add_widget(rw)
        self.list_wrap.add_widget(rows_box)

        self.scrollbar = Widget(size_hint_x=None, width=dp(8))
        with self.scrollbar.canvas:
            Color(0.14, 0.17, 0.22, 0.7)
            self._sb_track = Rectangle(pos=self.scrollbar.pos, size=self.scrollbar.size)
            Color(0.50, 0.56, 0.64, 0.9)
            self._sb_thumb = RoundedRectangle(pos=self.scrollbar.pos, size=(dp(8), dp(40)), radius=[dp(4)])
        self.scrollbar.bind(pos=self._update_scrollbar, size=self._update_scrollbar)
        self.list_wrap.add_widget(self.scrollbar)
        self._swipe_touch = None
        self._swipe_start = 0.0
        self._swipe_last = 0.0
        self._swipe_active = False
        self._swipe_scrollbar = False
        right_col.add_widget(self.list_wrap)

        bbar = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(12), padding=(dp(8), 0))
        self._bbar_btns = []
        self._bbar_actions = [
            self.open_bouquet_modal,
            self.load_bouquets,
            self.open_true_pip,
            self.open_settings,
        ]
        for idx, (txt, col) in enumerate((
            ("BUKIETY", (0.88, 0.24, 0.24, 1)),
            ("ODŚWIEŻ", (0.24, 0.78, 0.40, 1)),
            ("PIP", (0.92, 0.78, 0.22, 1)),
            ("USTAWIENIA", C_CYAN),
        )):
            btn = PillButton(text=txt, accent=col, underline=False, font_size=15)
            btn.bind(on_release=lambda *a, i=idx: self._on_bbar_click(i))
            bbar.add_widget(btn)
            self._bbar_btns.append(btn)
        right_col.add_widget(bbar)

        root.add_widget(right_col)
        self.add_widget(root)

        Clock.schedule_interval(self._update_clock, 1.0)
        Clock.schedule_interval(self._poll_vlc_status, 0.7)
        Clock.schedule_interval(self._refresh_epg_tick, self.EPG_REFRESH_SEC)
        Clock.schedule_interval(self._epg_local_progress_tick, 10.0)
        self._update_clock(0)

    def _get_pig_mode(self):
        app = App.get_running_app()
        return app.config_data.get("pig_mode", "follow") if app else "follow"

    def _refresh_lbtn_focus(self):
        for i, b in enumerate(self._lbtn_widgets):
            b.set_tv_focus(self._lbtn_focus and i == self._lbtn_idx, danger=(i == 2))

    def _enter_lbtn_focus(self, idx=0):
        self._lbtn_focus = True
        self._lbtn_idx = idx
        self._refresh_lbtn_focus()
        self._toast_until = time.monotonic() + 4.0
        self.subinfo_lbl.color = C_CYAN
        self.subinfo_lbl.text = "Pasek EPG / MENU / EXIT   •   ◄► wybór   •   OK zatwierdź   •   ▲▼ lista"

    def _exit_lbtn_focus(self):
        if self._lbtn_focus:
            self._lbtn_focus = False
            self._refresh_lbtn_focus()
            self._toast_until = 0.0
            self.subinfo_lbl.color = C_MUTED

    def _on_bbar_click(self, idx):
        if 0 <= idx < len(self._bbar_actions) and self._bbar_actions[idx]:
            self._bbar_actions[idx]()

    def _focus_channel_list_action(self):
        if self.active_modal:
            try:
                self.active_modal.dismiss()
            except Exception:
                pass
            self.active_modal = None
        self._exit_lbtn_focus()
        if self.playing_item:
            target_sref = self.playing_item.get("sref", "")
            for i, it in enumerate(self.items):
                if it.get("type") == "channel" and it.get("sref") == target_sref:
                    self.selected_idx = i
                    self._ensure_visible()
                    self._render_viewport()
                    self._on_selection_changed()
                    break
        self._toast_until = time.monotonic() + 2.0
        self.subinfo_lbl.color = C_CYAN
        bname = self.bouquet_lbl.text or "Lista kanałów"
        self.subinfo_lbl.text = f"Lista kanałów: {bname}"
        Clock.schedule_once(self._restore_subinfo_color, 2.05)

    def _cycle_bouquet(self, delta):
        if len(self.bouquets) > 1:
            self.select_bouquet((self.bouquet_idx + delta) % len(self.bouquets))
        else:
            self.move_selection(-self.VISIBLE_ROWS if delta < 0 else self.VISIBLE_ROWS)

    def _exec_list_action(self, action):
        if action == "list_channels":
            self._focus_channel_list_action()
            return True
        if action == "list_bouquets":
            self.open_bouquet_modal()
            return True
        if action == "list_settings":
            self.open_settings()
            return True
        if action == "list_refresh":
            self.load_bouquets()
            return True
        if action == "list_pip":
            self.open_true_pip()
            return True
        if action == "list_epg":
            App.get_running_app().open_epg_from("main")
            return True
        if action == "list_audio":
            self.open_e2i_audio_selector_for_selected()
            return True
        if action == "list_page_up":
            self.move_selection(-self.VISIBLE_ROWS)
            return True
        if action == "list_page_down":
            self.move_selection(self.VISIBLE_ROWS)
            return True
        if action == "list_bouquet_next":
            self._cycle_bouquet(1)
            return True
        if action == "list_bouquet_prev":
            self._cycle_bouquet(-1)
            return True
        return False

    def _list_hint_tail(self):
        app = App.get_running_app()
        rmode = app.get_remote_mode() if app else "android"
        if rmode == "enigma2":
            return "[OK] Pełny ekran  |  [ZIEL] Bukiety  |  [ŻÓŁT] Menu  |  [NIEB] Odśwież"
        if rmode == "custom" and app:
            km = app.get_custom_keymap()
            k_b = key_id_to_label(km.get("list_bouquets", ""))
            k_m = key_id_to_label(km.get("list_settings", ""))
            return f"[OK] Pełny ekran  |  [{k_b}] Bukiety  |  [{k_m}] Menu"
        return "Dotknij kanału lub podglądu"

    def refresh_remote_ui(self):
        app = App.get_running_app()
        rmode = app.get_remote_mode() if app else "android"
        if rmode == "enigma2":
            specs = [
                ("Lista kanałów", self._focus_channel_list_action),
                ("Bukiety/Ustawienia", self.open_bouquet_modal),
                ("Menu", self.open_settings),
                ("Odśwież listę", self.load_bouquets),
            ]
        elif rmode == "custom" and app:
            specs = []
            for color_kid in ("RED", "GREEN", "YELLOW", "BLUE"):
                act = app.resolve_custom_action("list", color_kid)
                if act and act in CUSTOM_ACTION_META:
                    specs.append((CUSTOM_ACTION_META[act]["short"], lambda a=act: self._exec_list_action(a)))
                else:
                    specs.append(("---", None))
        else:
            specs = [
                ("BUKIETY", self.open_bouquet_modal),
                ("ODŚWIEŻ", self.load_bouquets),
                ("PIP", self.open_true_pip),
                ("USTAWIENIA", self.open_settings),
            ]
        for i, (txt, fn) in enumerate(specs):
            if i < len(self._bbar_btns):
                self._bbar_btns[i].lbl.text = txt
                self._bbar_actions[i] = fn

    def on_enter(self):
        self._exit_lbtn_focus()
        self.refresh_remote_ui()
        Clock.schedule_once(self._on_enter_resume_pig, 0.06)

    def on_leave(self):
        self._exit_lbtn_focus()
        if self._left_timer:
            self._left_timer.cancel()
            self._left_timer = None

    def _disable_pig_preview(self):
        if self._pig_auto_ev is not None:
            self._pig_auto_ev.cancel()
            self._pig_auto_ev = None

        self._play_attempt_id += 1
        self._cancel_failover_monitor()
        self._stop_e2i_proxy_if_active()

        if self.video_backend.is_playing:
            self.video_backend.hide()

        self.subinfo_lbl.color = C_MUTED
        self.subinfo_lbl.text = (
            "PODGLĄD: OFF"
        )
        print("[SIECIOR_PIP] OFF: PREVIEW DISABLED")

    def _on_enter_resume_pig(self, dt):
        app = App.get_running_app()
        if not app or not app.root or app.root.current != "main":
            return
        if self._get_pig_mode() == "off":
            self._disable_pig_preview()
            return

        if self.video_backend.is_playing:
            self._sync_pig()
        elif platform == "android" and self.items:
            if self._get_pig_mode() == "enigma2":
                target = self.playing_item or self._find_last_or_first_channel()
                if target:
                    self._start_pig_for_item(target, save_last=False)
            else:
                it = self.get_selected_channel()
                if it:
                    self._start_pig_for_item(it, save_last=False)

    def _sync_pig(self, *args):
        app = App.get_running_app()
        if (
            app and app.root and app.root.current == "main"
            and self._get_pig_mode() != "off"
        ):
            self.video_backend.sync_pig_widget(self.pig_frame)

    def _update_clock(self, dt):
        now = datetime.datetime.now()
        self.clock_lbl.text = now.strftime("%H:%M:%S")
        self.day_lbl.text = PL_DAYS[now.weekday()]
        self.date_lbl.text = f"{now.day} {PL_MONTHS[now.month]} {now.year}"

    def open_settings(self):
        self._exit_lbtn_focus()
        App.get_running_app().root.current = "settings"


    def toggle_pig_mode_quick(self):
        app = App.get_running_app()
        cur = self._get_pig_mode()
        nxt = {
            "follow": "enigma2",
            "enigma2": "off",
            "off": "follow",
        }.get(cur, "follow")

        app.update_config_fields(pig_mode=nxt)

        if self._pig_auto_ev is not None:
            self._pig_auto_ev.cancel()
            self._pig_auto_ev = None

        if nxt == "off":
            self._disable_pig_preview()
            return

        self.subinfo_lbl.text = (
            f"Tryb podglądu: {pig_mode_label(nxt)}"
        )

        if platform != "android":
            return

        if nxt == "enigma2":
            if not self.video_backend.is_playing:
                target = self.playing_item or self._find_last_or_first_channel()
                if target:
                    self._start_pig_for_item(target, save_last=False)
        else:
            item = self.get_selected_channel()
            if item:
                self._start_pig_for_item(item, save_last=False)

    def _invalidate_bouquet_cache(self):
        cached = getattr(self, "_bouquet_modal_cache", None)
        self._bouquet_modal_cache = None

        if cached is not None:
            cached._cache_valid = False
            cached._cache_open = False

            if self.active_modal is cached:
                cached.dismiss(force=True, animation=False)

            print("[SIECIOR_BOUQUET_CACHE] INVALIDATE")

    def _on_cached_bouquet_dismiss(self, modal, *args):
        modal._cache_open = False

        if self.active_modal is modal:
            self.active_modal = None

    @_siecior_perf("BOUQUET_POPUP")
    def open_bouquet_modal(self):
        if self.active_modal:
            return

        self._exit_lbtn_focus()
        mode = self._get_pig_mode()
        m = getattr(self, "_bouquet_modal_cache", None)

        if (
            m is not None
            and m._cache_valid
            and m.bouquets is self.bouquets
        ):
            print("[SIECIOR_BOUQUET_CACHE] HIT")
        else:
            self._invalidate_bouquet_cache()

            m = BouquetModal(
                bouquets=self.bouquets,
                current_idx=self.bouquet_idx,
                current_pig_mode=mode,
                on_select=self.select_bouquet,
                on_pig=self.preview_selected_in_pig,
                on_toggle_pig_mode=self.toggle_pig_mode_quick,
                on_epg=lambda: App.get_running_app().open_epg_from("main"),
                on_refresh=self.load_bouquets,
                on_settings=self.open_settings,
                on_exit=lambda: App.get_running_app().exit_application(),
            )

            m.bind(on_dismiss=self._on_cached_bouquet_dismiss)
            self._bouquet_modal_cache = m

            print("[SIECIOR_BOUQUET_CACHE] MISS")

        m.prepare_cached_open(self.bouquet_idx, mode)
        self.active_modal = m

        try:
            m.open()
        except Exception:
            m._cache_open = False
            self.active_modal = None
            self._invalidate_bouquet_cache()
            raise

    def load_bouquets(self, reset_selection=False):
        if getattr(self, "_siecior_refresh_busy", False):
            print("[SIECIOR_REFRESH] REQUEST ALREADY ACTIVE")
            return

        self._invalidate_bouquet_cache()
        self._siecior_refresh_busy = True
        self._siecior_reset_selection = reset_selection

        cfg = dict(App.get_running_app().config_data)
        prof = get_decoder_profile(cfg, use_backup=False)
        pdir = cfg.get("picon_dir", DEFAULT_PICON_DIR)
        self._webif_active_is_backup = False
        self.picon_manager.configure(prof["ip"], prof["web_port"], pdir, username=prof["username"], password=prof["password"])
        self.sel_ch_lbl.text = f"Łączenie z {prof['ip']}..."
        self.subinfo_lbl.text = f"OpenWebif: {prof['ip']}:{prof['web_port']}  |  Pikony: {pdir}"
        self.probe_e2i_proxy(force=True)
        self._primary_down_until = 0.0
        threading.Thread(target=self._fetch_bouquets_worker, args=(cfg,), daemon=True).start()

    def _fetch_bouquets_worker(self, cfg):
        profiles = get_ordered_webif_profiles(cfg, prefer_backup=False)
        if not profiles:
            Clock.schedule_once(lambda dt: self._on_bouquets_error("Brak skonfigurowanego adresu IP dekodera."))
            return

        def _try_profile(prof):
            url = f"http://{prof['ip']}:{prof['web_port']}/api/getallservices"
            req = make_webif_request(url, profile=prof)
            with urllib.request.urlopen(req, timeout=8) as r:
                return clean_services(json.loads(r.read().decode("utf-8")).get("services", []))

        first_err = ""
        for idx, prof in enumerate(profiles):
            try:
                services = _try_profile(prof)
                Clock.schedule_once(
                    lambda dt, s=services, p=prof: self._on_bouquets_loaded(s, p["ip"], used_backup=p["is_backup"])
                )
                return
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    err = f"Błąd 401 ({prof['ip']}:{prof['web_port']}): OpenWebif wymaga loginu i hasła — wpisz je w Ustawieniach (MENU)."
                else:
                    err = f"Błąd HTTP {e.code} połączenia z {prof['ip']}:{prof['web_port']}"
            except Exception as e:
                err = f"Błąd połączenia z {prof['ip']}:{prof['web_port']}: {e}"
            if idx == 0:
                first_err = err
            else:
                first_err = f"{first_err}\nDekoder zapasowy ({prof['ip']}:{prof['web_port']}): {err}"

        Clock.schedule_once(lambda dt, m=first_err: self._on_bouquets_error(m))

    def _on_bouquets_error(self, msg):
        self._invalidate_bouquet_cache()
        self._siecior_refresh_busy = False
        self.sel_ch_lbl.text = "Brak połączenia"
        self.epg_title_lbl.text = "Wciśnij LEWO / 2×LEWO -> MENU (Ustawienia)"
        self.epg_desc_lbl.text = msg
        self.items = []
        self._render_viewport()

    @_siecior_perf("BOUQUETS_LOADED")
    def _on_bouquets_loaded(self, services, ip, used_backup=False):
        self._invalidate_bouquet_cache()
        self._siecior_refresh_busy = False
        restore = None
        if (
            not getattr(self, "_siecior_reset_selection", False)
            and self.bouquets
            and 0 <= self.bouquet_idx < len(self.bouquets)
        ):
            item = self.get_selected_channel()
            restore = (
                self.bouquets[self.bouquet_idx].get("servicereference", ""),
                item.get("sref", "") if item else "",
                self.top_idx,
            )
        cfg = App.get_running_app().config_data
        prof = get_decoder_profile(cfg, use_backup=bool(used_backup))
        self._webif_active_ip = ip or prof["ip"]
        self._webif_active_is_backup = bool(used_backup)
        if used_backup:
            self._primary_down_until = time.monotonic() + self.PRIMARY_RETRY_SEC
            self.picon_manager.configure(
                prof["ip"], prof["web_port"], cfg.get("picon_dir", DEFAULT_PICON_DIR),
                username=prof["username"], password=prof["password"],
            )
        self.epg_service_cache.clear()
        self._epg_s_req += 1
        self.bouquets = services
        self.badge_lbl.text = f"TV HD{' [Z]' if used_backup else ''}\n{ip}"
        if self.bouquets:
            cfg = App.get_running_app().config_data
            saved_bidx = cfg.get("last_bouquet_idx", self.bouquet_idx)
            try:
                saved_bidx = int(saved_bidx)
            except Exception:
                saved_bidx = 0
            if not (0 <= saved_bidx < len(self.bouquets)):
                saved_bidx = 0
            restore_idx = None
            if restore and restore[0]:
                restore_idx = next(
                    (
                        i for i, bouquet in enumerate(self.bouquets)
                        if bouquet.get("servicereference", "") == restore[0]
                    ),
                    None,
                )

            if restore_idx is not None:
                self.select_bouquet(
                    restore_idx,
                    is_initial=False,
                    restore_view=(restore[1], restore[2]),
                )
                print("[SIECIOR_REFRESH] VIEW RESTORED")
            elif restore is not None:
                self.select_bouquet(saved_bidx, is_initial=False)
                print("[SIECIOR_REFRESH] BOUQUET FALLBACK")
            else:
                self.select_bouquet(saved_bidx, is_initial=True)
                print("[SIECIOR_REFRESH] INITIAL LOAD")
            if used_backup:
                primary_ip = (cfg.get("ip") or "").strip()
                self._toast_until = time.monotonic() + 6.0
                self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1)
                self.subinfo_lbl.text = f"Dekoder podstawowy ({primary_ip}) niedostępny — pobrano listę z zapasowego ({ip})"
                Clock.schedule_once(self._restore_subinfo_color, 6.05)
        else:
            self.sel_ch_lbl.text = "Brak bukietów"

    def _find_last_or_first_channel(self):
        cfg = App.get_running_app().config_data
        last_sref = cfg.get("last_sref", "")
        if last_sref:
            for it in self.items:
                if it["type"] == "channel" and it["sref"] == last_sref:
                    return it
        for it in self.items:
            if it["type"] == "channel":
                return it
        return None

    @_siecior_perf("BOUQUET_SWITCH")
    def select_bouquet(self, idx, is_initial=False, restore_view=None):
        if not self.bouquets or not (0 <= idx < len(self.bouquets)):
            return
        self.bouquet_idx = idx
        b = self.bouquets[idx]
        b_name = clean_epg_text(b.get("servicename", "Bukiet"), single_line=True)
        b_ref = b.get("servicereference", "")
        self.bouquet_lbl.text = b_name

        built, ch_num = [], 1
        for sub in b.get("subservices", []):
            sref = sub.get("servicereference", "")
            sname = clean_epg_text(sub.get("servicename", ""), single_line=True)
            if sref.startswith("1:64:"):
                built.append({"type": "marker", "name": sname})
            else:
                is_e2i = is_e2iplayer_sref(sref)
                built.append({
                    "type": "channel",
                    "num": ch_num,
                    "name": sname,
                    "sref": sref,
                    "e2i": is_e2i,
                    "encrypted": is_e2i,
                })
                ch_num += 1

        self.items, self.epg_now, self.epg_next, self.top_idx = built, {}, {}, 0
        self.selected_idx = self._find_next_channel(0, 1)

        if restore_view is not None:
            selected_sref, previous_top = restore_view
            for i, item in enumerate(self.items):
                if (
                    item.get("type") == "channel"
                    and item.get("sref") == selected_sref
                ):
                    self.selected_idx = i
                    break
            self.top_idx = max(
                0,
                min(previous_top, max(0, len(self.items) - self.VISIBLE_ROWS)),
            )

        if is_initial:
            last_sref = App.get_running_app().config_data.get("last_sref", "")
            if last_sref:
                for i, it in enumerate(self.items):
                    if it["type"] == "channel" and it["sref"] == last_sref:
                        self.selected_idx = i
                        break

        mode_tag = {
            "enigma2": "PODGLĄD: ENIGMA2",
            "off": "PODGLĄD: OFF",
        }.get(self._get_pig_mode(), "PODGLĄD: AUTO")
        self.subinfo_lbl.text = f"{b_name}  •  {mode_tag}"
        self._ensure_visible()
        self._render_viewport()
        self._on_selection_changed(autoplay=is_initial)
        self._fetch_epg_bouquet(b_ref)
        Clock.schedule_once(lambda dt: self._epg_request_background_sync(), 1.0)
        if any(it.get("e2i") for it in built):
            self.probe_e2i_proxy(force=True)

        if is_initial and platform == "android" and self._get_pig_mode() == "enigma2" and not self.video_backend.is_playing:
            target = self._find_last_or_first_channel()
            if target and not self._is_e2i_blocked(target):
                Clock.schedule_once(lambda dt, t=target: self._start_pig_for_item(t, save_last=False), 0.35)

    def _find_next_channel(self, start, direction=1):
        if not self.items:
            return 0
        for d in (direction, -direction):
            i = max(0, min(start, len(self.items) - 1))
            while 0 <= i < len(self.items):
                if self.items[i]["type"] == "channel":
                    return i
                i += d
        return 0

    def _ensure_visible(self):
        if not self.items:
            self.top_idx = 0
            return
        if self.selected_idx < self.top_idx:
            self.top_idx = self.selected_idx
        elif self.selected_idx >= self.top_idx + self.VISIBLE_ROWS:
            self.top_idx = self.selected_idx - self.VISIBLE_ROWS + 1
        self.top_idx = max(0, min(self.top_idx, max(0, len(self.items) - self.VISIBLE_ROWS)))

    def _e2i_proxy_port(self):
        app = App.get_running_app()
        return get_e2i_proxy_port(app.config_data if app else {})

    def _is_e2i_proxy_ready(self):
        return bool(self._e2i_proxy_port()) and (bool(self.e2i_proxy_active) or bool(self.e2i_proxy_active_backup))

    def _is_e2i_blocked(self, item):
        if not item:
            return False
        is_e2i = bool(item.get("e2i", item.get("encrypted", False)))
        return is_e2i and not self._is_e2i_proxy_ready()

    def _key_mode_for_item(self, item):
        if not item or not bool(item.get("e2i", item.get("encrypted", False))):
            return "none"
        return "green" if self._is_e2i_proxy_ready() else "red"

    def probe_e2i_proxy(self, force=False):
        app = App.get_running_app()
        cfg = dict(app.config_data) if app else {}
        ip = (cfg.get("ip") or "").strip()
        backup_ip = (cfg.get("backup_ip") or "").strip()
        port = get_e2i_proxy_port(cfg)
        if not ip or not port:
            self._e2i_probe_req += 1
            self._e2i_probe_ts = time.monotonic()
            if self.e2i_proxy_active or self.e2i_proxy_active_backup:
                self.e2i_proxy_active = False
                self.e2i_proxy_active_backup = False
                self._render_viewport()
                self._on_selection_changed()
            return
        if not force and (time.monotonic() - self._e2i_probe_ts) < 4.0:
            return
        self._e2i_probe_req += 1
        rid = self._e2i_probe_req

        def _worker():
            active_primary = probe_e2i_proxy_status(cfg, timeout=2.5, ip_override=ip)
            active_backup = (
                probe_e2i_proxy_status(cfg, timeout=2.5, ip_override=backup_ip)
                if (backup_ip and backup_ip != ip)
                else False
            )
            Clock.schedule_once(
                lambda dt, r=rid, ap=active_primary, ab=active_backup: self._on_e2i_proxy_probed(r, ap, ab)
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_e2i_proxy_probed(self, rid, is_active, is_active_backup=False):
        if rid != self._e2i_probe_req:
            return
        self._e2i_probe_ts = time.monotonic()
        prev_ready = self._is_e2i_proxy_ready()
        self.e2i_proxy_active = bool(is_active)
        self.e2i_proxy_active_backup = bool(is_active_backup)
        now_ready = self._is_e2i_proxy_ready()
        if prev_ready != now_ready:
            self._render_viewport()
            sel = self.get_selected_channel()
            if sel and sel.get("e2i"):
                self._on_selection_changed()
            if (
                now_ready
                and platform == "android"
                and self._get_pig_mode() == "enigma2"
                and not self.video_backend.is_playing
                and App.get_running_app().root.current == "main"
            ):
                target = self._find_last_or_first_channel()
                if target and target.get("e2i"):
                    self._start_pig_for_item(target, save_last=False)

    @staticmethod
    def _epg_lookup(mapping, sref):
        if not sref:
            return None
        ev = mapping.get(sref)
        if ev is not None:
            return ev
        sh = short_sref(sref)
        return mapping.get(sh) if sh and sh != sref else None

    def _stop_e2i_proxy_if_active(self, next_is_e2i=False):
        if next_is_e2i:
            return
        cur_sref = getattr(self.video_backend, "current_sref", "")
        if is_e2iplayer_sref(cur_sref):
            app = App.get_running_app()
            if app:
                stop_ip = self._active_stream_ip or app.config_data.get("ip", "")
                notify_e2i_proxy_stop(app.config_data, ip_override=stop_ip)

    @_siecior_perf("VIEWPORT_RENDER")
    def _render_viewport(self):
        live_sref = self.video_backend.current_sref if self.video_backend.is_playing else ""
        for slot in range(self.VISIBLE_ROWS):
            idx = self.top_idx + slot
            rw = self.row_widgets[slot]
            if idx < len(self.items):
                it = self.items[idx]
                if it["type"] == "marker":
                    rw.bind_marker(it["name"])
                else:
                    rw.bind_channel(
                        it,
                        idx == self.selected_idx,
                        self._epg_lookup(self.epg_now, it["sref"]),
                        self.picon_manager,
                        is_live=(it["sref"] == live_sref),
                        key_mode=self._key_mode_for_item(it),
                    )
            else:
                rw.bind_empty()
        self._update_scrollbar()

    def _update_scrollbar(self, *args):
        self._sb_track.pos, self._sb_track.size = self.scrollbar.pos, self.scrollbar.size
        total = len(self.items)
        if total <= self.VISIBLE_ROWS:
            self._sb_thumb.pos, self._sb_thumb.size = self.scrollbar.pos, self.scrollbar.size
            return
        th = max(dp(24), self.scrollbar.height * (self.VISIBLE_ROWS / total))
        frac = self.top_idx / max(1, total - self.VISIBLE_ROWS)
        ty = self.scrollbar.top - th - frac * (self.scrollbar.height - th)
        self._sb_thumb.pos, self._sb_thumb.size = (self.scrollbar.x, ty), (self.scrollbar.width, th)

    def on_touch_down(self, touch):
        if not self.list_wrap.collide_point(*touch.pos):
            return super().on_touch_down(touch)

        if getattr(touch, "is_mouse_scrolling", False):
            return self._on_list_scroll(self.list_wrap, touch)

        if not self.items or self.active_modal or self._swipe_touch is not None:
            return super().on_touch_down(touch)

        self._swipe_touch = touch
        self._swipe_start = touch.y
        self._swipe_last = touch.y
        self._swipe_active = False
        self._swipe_scrollbar = (
            touch.x >= self.list_wrap.right - dp(18)
        )

        touch.grab(self)

        if self._swipe_scrollbar:
            self._swipe_active = True
            self._touch_scrollbar_to(touch.y)

        return True

    def _touch_scrollbar_to(self, y):
        limit = max(0, len(self.items) - self.VISIBLE_ROWS)
        ratio = (self.list_wrap.top - y) / max(1, self.list_wrap.height)
        target = int(round(max(0.0, min(1.0, ratio)) * limit))

        if target != self.top_idx:
            self.top_idx = target
            self._render_viewport()

    def on_touch_move(self, touch):
        if touch is not self._swipe_touch:
            return super().on_touch_move(touch)

        if touch.grab_current is not self:
            return True

        if self._swipe_scrollbar:
            self._touch_scrollbar_to(touch.y)
            return True

        if abs(touch.y - self._swipe_start) >= dp(12):
            self._swipe_active = True

        if self._swipe_active:
            row_height = max(dp(24), max(1, self.list_wrap.height - dp(8) - dp(self.VISIBLE_ROWS - 1)) / self.VISIBLE_ROWS + dp(1))
            delta = touch.y - self._swipe_last
            steps = int(delta / row_height)

            if steps:
                limit = max(0, len(self.items) - self.VISIBLE_ROWS)
                target = max(0, min(self.top_idx + steps, limit))
                self._swipe_last += steps * row_height

                if target != self.top_idx:
                    self.top_idx = target
                    self._render_viewport()

        return True

    def on_touch_up(self, touch):
        if touch is not self._swipe_touch:
            return super().on_touch_up(touch)

        if touch.grab_current is not self:
            return True

        was_swipe = (
            self._swipe_active
            or abs(touch.y - self._swipe_start) >= dp(12)
        )

        touch.ungrab(self)
        self._swipe_touch = None
        self._swipe_active = False
        self._swipe_scrollbar = False

        if not was_swipe:
            for i, row in enumerate(self.row_widgets):
                if row.collide_point(*touch.pos):
                    self._on_slot_clicked(i)
                    break

        return True

    def _on_list_scroll(self, widget, touch):
        if not self.list_wrap.collide_point(*touch.pos) or not self.items or not touch.is_mouse_scrolling:
            return False
        step = -3 if touch.button == "scrollup" else 3 if touch.button == "scrolldown" else 0
        if step:
            self.top_idx = max(0, min(self.top_idx + step, max(0, len(self.items) - self.VISIBLE_ROWS)))
            self._render_viewport()
            return True
        return False

    def _on_slot_clicked(self, slot):
        self._exit_lbtn_focus()
        idx = self.top_idx + slot
        if idx >= len(self.items) or self.items[idx]["type"] != "channel":
            return
        if idx == self.selected_idx:
            self.play_selected_fullscreen()
        else:
            self.selected_idx = idx
            self._render_viewport()
            self._on_selection_changed()

    def _on_pig_touch(self, widget, touch):
        if widget.collide_point(*touch.pos) and touch.button == "left":
            self.play_active_fullscreen()
            return True
        return False

    def move_selection(self, delta):
        if not self.items:
            return
        direction = 1 if delta > 0 else -1
        target = self.selected_idx + delta
        if target < 0:
            target, direction = len(self.items) - 1, -1
        elif target >= len(self.items):
            target, direction = 0, 1
        ni = self._find_next_channel(target, direction)
        if ni != self.selected_idx:
            self.selected_idx = ni
            self._ensure_visible()
            self._render_viewport()
            self._on_selection_changed()

    def get_selected_channel(self):
        if not self.items or self.selected_idx >= len(self.items):
            return None
        it = self.items[self.selected_idx]
        return it if it["type"] == "channel" else None

    @_siecior_perf("CHANNEL_SELECTION")
    def _on_selection_changed(self, autoplay=True):
        if not autoplay and self._pig_auto_ev:
            self._pig_auto_ev.cancel()
            self._pig_auto_ev = None

        it = self.get_selected_channel()
        if not it:
            return
        sref, name = it["sref"], it["name"]
        is_blocked = self._is_e2i_blocked(it)
        self.sel_ch_lbl.text = name
        self.header_picon.opacity = 0
        self.picon_manager.get_picon(sref, name, self._on_header_picon)

        if is_blocked:
            port = self._e2i_proxy_port()
            self.epg_title_lbl.text = "Streaming szyfrowany (E2iPlayer)"
            self.epg_title_lbl.color = C_KEY_RED
            if port:
                self.epg_desc_lbl.text = f"Brak aktywnego E2iStreamProxy na porcie {port}. Uruchom plugin na dekoderze."
            else:
                self.epg_desc_lbl.text = "Port E2iStreamProxy jest wyłączony (0). Włącz go w Ustawieniach (8099)."
            self.epg_start_lbl.text = self.epg_end_lbl.text = ""
            self.main_progress.set_progress(0.0, visible=False)
            for lbl in self.upcoming_lbls:
                lbl.text = ""
        else:
            self.epg_title_lbl.color = C_CYAN
            self._render_left_epg(self._epg_lookup(self.epg_now, sref), self.epg_service_cache.get(sref, []))

        if self._detail_ev:
            self._detail_ev.cancel()
        if not is_blocked:
            self._detail_ev = Clock.schedule_once(lambda dt: self._fetch_epg_service(sref), 0.22)

        if is_blocked:
            if self._pig_auto_ev:
                self._pig_auto_ev.cancel()
            return

        if platform == "android":
            if self._pig_auto_ev:
                self._pig_auto_ev.cancel()
            if autoplay and self._get_pig_mode() == "follow":
                delay = 1.4 if it.get("e2i") else 1.0
                self._pig_auto_ev = Clock.schedule_once(lambda dt, sr=sref: self._auto_start_pig(sr), delay)

    def _on_header_picon(self, sref, tex):
        it = self.get_selected_channel()
        if not it or it.get("sref") != sref:
            return
        if tex:
            self.header_picon.texture, self.header_picon.opacity = tex, 1
            if not (self.video_backend.is_embedded and self.video_backend.is_playing):
                self.pig_image.texture, self.pig_image.opacity = tex, 0.85

    def _auto_start_pig(self, expected_sref):
        app = App.get_running_app()
        if not app or not app.root or app.root.current != "main":
            return
        if self._get_pig_mode() != "follow":
            return
        it = self.get_selected_channel()
        if it and it.get("sref") == expected_sref:
            self._start_pig_for_item(it, save_last=False)

    def show_exit_hint(self):
        self._toast_until = time.monotonic() + 2.0
        self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1)
        self.subinfo_lbl.text = "Naciśnij WSTECZ ponownie, aby zamknąć aplikację"
        Clock.schedule_once(self._restore_subinfo_color, 2.05)

    def _restore_subinfo_color(self, dt):
        if time.monotonic() >= self._toast_until - 0.05 and not self._lbtn_focus:
            self.subinfo_lbl.color = C_MUTED

    def _poll_vlc_status(self, dt):
        if time.monotonic() < self._toast_until or self._lbtn_focus:
            return
        st = self.video_backend.get_status()
        if not st:
            return
        app = App.get_running_app()
        if app and app.root and app.root.current == "main" and self.video_backend.is_playing:
            ch_name = self.playing_item.get("name", "") if self.playing_item else ""
            if not ch_name:
                it = self.get_selected_channel()
                ch_name = it.get("name", "") if it else ""
            mode_tag = "PODGLĄD: E2" if self._get_pig_mode() == "enigma2" else "PODGLĄD: AUTO"
            bk_tag = " [ZAPAS]" if self._using_backup_decoder else ""
            self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1) if self._using_backup_decoder else C_MUTED
            self.subinfo_lbl.text = f"{st} • {ch_name}{bk_tag} ({mode_tag})"

    def _selected_variant_idx(self, sref):
        try:
            return int(self._e2i_selected_idx.get(sref, 0))
        except Exception:
            return 0

    def _stream_url_for(self, sref, ip_override=None, use_backup=False):
        cfg = App.get_running_app().config_data
        prof = get_decoder_profile(cfg, use_backup=use_backup)
        ip = (ip_override if ip_override is not None else prof["ip"]).strip()
        if is_e2iplayer_sref(sref):
            e2i_port = self._e2i_proxy_port()
            if ip and e2i_port:
                idx = self._selected_variant_idx(sref)
                idx_q = f"&idx={idx}" if idx > 0 else ""
                return f"http://{ip}:{e2i_port}/stream?ref={urllib.parse.quote(sref, safe='')}{idx_q}"
        parts = sref.split(":", 10)
        if len(parts) >= 11:
            embedded = parts[10].split(":")[0]
            dec = urllib.parse.unquote(embedded)
            if dec.startswith(("http://", "https://", "rtsp://", "rtmp://")):
                return dec
        fields = sref.split(":", 10)
        if len(fields) == 11 and fields[0] == "1" and fields[1] == "0":
            sref = ":".join(fields[:10]) + ":"
        sport = prof["stream_port"]
        if prof["stream_auth"]:
            u = prof["username"]
            p = prof["password"]
            if u or p:
                u_q = urllib.parse.quote(u, safe="")
                p_q = urllib.parse.quote(p, safe="")
                return f"http://{u_q}:{p_q}@{ip}:{sport}/{sref}"
        return f"http://{ip}:{sport}/{sref}"

    def _is_iptv_sref(self, sref):
        parts = sref.split(":", 10)
        if len(parts) >= 11:
            dec = urllib.parse.unquote(parts[10].split(":")[0])
            return dec.startswith(("http://", "https://", "rtsp://", "rtmp://"))
        return False

    def _is_decoder_served_sref(self, sref):
        """True dla kanałów DVB (8001) oraz E2iStreamProxy (8099), False dla zewnętrznych URL IPTV."""
        if not sref:
            return False
        if is_e2iplayer_sref(sref):
            return True
        return not self._is_iptv_sref(sref)

    def _cancel_failover_monitor(self):
        if self._failover_ev is not None:
            self._failover_ev.cancel()
            self._failover_ev = None
        if self._backup_err_ev is not None:
            self._backup_err_ev.cancel()
            self._backup_err_ev = None
        self._failover_ctx = None

    def _start_failover_monitor(self, item, mode, primary_ip, backup_ip):
        self._cancel_failover_monitor()
        if not backup_ip or backup_ip == primary_ip:
            return
        if not self._is_decoder_served_sref(item.get("sref", "")):
            return
        self._failover_ctx = {
            "attempt_id": self._play_attempt_id,
            "item": item,
            "mode": mode,
            "started_at": time.monotonic(),
            "is_e2i": is_e2iplayer_sref(item.get("sref", "")),
            "primary_ip": primary_ip,
            "backup_ip": backup_ip,
        }
        self._failover_ev = Clock.schedule_interval(self._check_stream_failover, 0.4)

    def _check_stream_failover(self, dt):
        ctx = self._failover_ctx
        if not ctx or ctx["attempt_id"] != self._play_attempt_id or not self.video_backend.is_playing:
            self._cancel_failover_monitor()
            return
        pstate = self.video_backend.get_playback_state()
        st_txt = (self.video_backend.get_status() or "").upper()
        if pstate == 2:
            # Strumień podstawowy wystartował poprawnie — obserwuj dalej, na wypadek zerwania w trakcie
            ctx["live"] = True
            return
        if ctx.get("live"):
            if pstate == -1:
                self._trigger_backup_failover(ctx, reason="zerwany strumień")
            return
        if pstate == -1 or "BŁĄD" in st_txt or "WYJĄTEK" in st_txt:
            self._trigger_backup_failover(ctx, reason="błąd odtwarzania")
            return
        timeout_sec = 14.0 if ctx["is_e2i"] else 7.0
        if (time.monotonic() - ctx["started_at"]) >= timeout_sec:
            self._trigger_backup_failover(ctx, reason="brak odpowiedzi")

    def _trigger_backup_failover(self, ctx, reason="błąd odtwarzania"):
        self._cancel_failover_monitor()
        app = App.get_running_app()
        if (
            self._get_pig_mode() == "off"
            and app and app.root
            and app.root.current != "player"
        ):
            return
        if ctx["attempt_id"] != self._play_attempt_id or self._failover_tried:
            return
        item = ctx["item"]
        primary_ip = ctx["primary_ip"]
        backup_ip = ctx["backup_ip"]
        ch_name = clean_epg_text(item.get("name", ""), single_line=True)

        if ctx["is_e2i"]:
            app = App.get_running_app()
            if app:
                notify_e2i_proxy_stop(app.config_data, ip_override=primary_ip)

        self._toast_until = time.monotonic() + 5.0
        self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1)
        self.subinfo_lbl.text = (
            f"Dekoder podstawowy ({primary_ip}): {reason} — przełączam na zapasowy ({backup_ip})..."
        )
        Clock.schedule_once(self._restore_subinfo_color, 5.05)
        self._primary_down_until = time.monotonic() + self.PRIMARY_RETRY_SEC

        # Tryb wynika z ekranu, na którym użytkownik jest teraz (mógł przejść z odtwarzacza do EPG)
        app = App.get_running_app()
        cur_screen = app.root.current if (app and app.root) else "main"
        if cur_screen == "player":
            self.play_channel_fullscreen(item, use_backup=True, failover_reason=reason)
        else:
            self._start_pig_for_item(item, save_last=False, use_backup=True, failover_reason=reason)
            if cur_screen == "epg":
                Clock.schedule_once(lambda dt: app.epg_screen._sync_pig(), 0.3)

    def _route_to_backup(self, sref, is_e2i, use_backup, failover_reason, primary_ip, backup_ip):
        """Decyduje, czy nowy start ma iść od razu na dekoder zapasowy.

        Zwraca (use_backup, failover_reason, direct, quiet): direct = nowa próba odtwarzania (nie kontynuacja
        failoveru), quiet = bez komunikatu o błędzie (podstawowy jest już znany jako niedostępny).
        """
        if use_backup or not backup_ip or backup_ip == primary_ip:
            return use_backup, failover_reason, False, False
        if is_e2i and (not self.e2i_proxy_active) and self.e2i_proxy_active_backup:
            return True, "brak E2iStreamProxy na podstawowym", True, False
        if (
            time.monotonic() < self._primary_down_until
            and self._is_decoder_served_sref(sref)
            and (not is_e2i or self.e2i_proxy_active_backup)
        ):
            return True, "podstawowy niedostępny", True, True
        return False, failover_reason, False, False

    def _begin_play_attempt(self, use_backup, direct):
        if not use_backup or direct:
            self._play_attempt_id += 1
            self._cancel_failover_monitor()
        self._using_backup_decoder = bool(use_backup)
        self._failover_tried = bool(use_backup)

    def _start_backup_error_watch(self, attempt_id, primary_ip, backup_ip):
        if self._backup_err_ev is not None:
            self._backup_err_ev.cancel()
        self._backup_err_notified = False
        started_at = time.monotonic()

        def _watch(dt):
            if attempt_id != self._play_attempt_id or not self.video_backend.is_playing:
                if self._backup_err_ev is not None:
                    self._backup_err_ev.cancel()
                    self._backup_err_ev = None
                return
            pstate = self.video_backend.get_playback_state()
            if pstate == 2:
                if self._backup_err_ev is not None:
                    self._backup_err_ev.cancel()
                    self._backup_err_ev = None
                return
            if pstate == -1 or (time.monotonic() - started_at) >= 16.0:
                if self._backup_err_ev is not None:
                    self._backup_err_ev.cancel()
                    self._backup_err_ev = None
                if not self._backup_err_notified:
                    self._backup_err_notified = True
                    msg = f"Błąd odtwarzania na dekoderze podstawowym ({primary_ip}) i zapasowym ({backup_ip})"
                    self._toast_until = time.monotonic() + 5.5
                    self.subinfo_lbl.color = C_ERROR
                    self.subinfo_lbl.text = msg
                    Clock.schedule_once(self._restore_subinfo_color, 5.55)
                    self.video_backend.show_toast("Błąd odtwarzania", f"Niedostępny na {primary_ip} oraz {backup_ip}", 4.5)

        self._backup_err_ev = Clock.schedule_interval(_watch, 0.6)

    def _start_pig_for_item(self, item, save_last=True, use_backup=False, failover_reason=""):
        if self._get_pig_mode() == "off":
            return
        app = App.get_running_app()
        if not app or not app.root or app.root.current not in ("main", "epg"):
            return
        if not item:
            return
        if self._is_e2i_blocked(item):
            self._show_encrypted_modal(item)
            return
        cfg = App.get_running_app().config_data
        primary_ip = (cfg.get("ip") or "").strip()
        backup_ip = (cfg.get("backup_ip") or "").strip()
        is_e2i = is_e2iplayer_sref(item["sref"])

        # Od razu na zapasowy, gdy E2iStreamProxy działa tylko tam albo podstawowy właśnie zawiódł
        use_backup, failover_reason, direct_backup, _quiet = self._route_to_backup(
            item["sref"], is_e2i, use_backup, failover_reason, primary_ip, backup_ip
        )

        self._stop_e2i_proxy_if_active(next_is_e2i=is_e2i and not use_backup)
        self._begin_play_attempt(use_backup, direct_backup)

        target_ip = backup_ip if (use_backup and backup_ip) else primary_ip
        self._active_stream_ip = target_ip
        self.playing_item = item
        if save_last:
            App.get_running_app().update_config_fields(last_sref=item["sref"], last_bouquet_idx=self.bouquet_idx)

        ok, msg = self.video_backend.play_pig(
            self._stream_url_for(item["sref"], ip_override=target_ip, use_backup=use_backup),
            item["sref"],
            item["name"],
            self.pig_frame,
        )
        if use_backup:
            self._toast_until = time.monotonic() + 4.5
            self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1)
            why = f" ({failover_reason})" if failover_reason else ""
            self.subinfo_lbl.text = f"Dekoder zapasowy ({backup_ip}){why}: {item['name']}"
            Clock.schedule_once(self._restore_subinfo_color, 4.55)
            self._start_backup_error_watch(self._play_attempt_id, primary_ip, backup_ip)
        else:
            self.subinfo_lbl.text = msg
            if ok and backup_ip and backup_ip != primary_ip:
                self._start_failover_monitor(item, "pig", primary_ip, backup_ip)
            else:
                self._cancel_failover_monitor()
        self._render_viewport()


    def open_true_pip(self):
        self._toast_until = time.monotonic() + 3.5
        self.subinfo_lbl.color = C_MUTED
        self.subinfo_lbl.text = (
            "PIP: drugi strumien - funkcja jeszcze niedostepna"
        )
        print("[SIECIOR_TRUE_PIP] NOT IMPLEMENTED")

    def preview_selected_in_pig(self):
        if self._get_pig_mode() == "off":
            self._disable_pig_preview()
            return

        it = self.get_selected_channel()
        if it:
            self._start_pig_for_item(it, save_last=True)

    def _show_encrypted_modal(self, item):
        if self.active_modal:
            try:
                self.active_modal.dismiss()
            except Exception:
                pass
            self.active_modal = None
        self._stop_e2i_proxy_if_active(next_is_e2i=False)
        self.video_backend.hide()
        self.playing_item = None
        self._render_viewport()
        ch_name = item.get("name", "") if item else ""
        port = self._e2i_proxy_port()
        if port:
            detail = f"Nie wykryto aktywnego serwisu E2iStreamProxy na porcie {port}.\nSprawdź plugin E2iStreamProxy na dekoderze."
        else:
            detail = "Port E2iStreamProxy jest wyłączony (0).\nUstaw port 8099 w Ustawieniach, aby odtwarzać kanały E2iPlayer."
        modal = EncryptedStreamModal(channel_name=ch_name, detail_text=detail)
        modal.bind(on_dismiss=lambda *a: setattr(self, "active_modal", None))
        self.active_modal = modal
        modal.open()

    def _build_infobar_data(self, item, use_backup=False):
        sref = item["sref"]
        name = clean_epg_text(item["name"], single_line=True)
        num = item.get("num", "")
        ch_title = f"{num}. {name}" if num else name

        now_ev = self._epg_lookup(self.epg_now, sref)
        next_ev = self._epg_lookup(self.epg_next, sref)
        svc_evs = self.epg_service_cache.get(sref, [])

        if not now_ev and svc_evs:
            now_ev = svc_evs[0]
        if not next_ev and svc_evs:
            cb = (now_ev.get("begin_timestamp") or 0) if now_ev else 0
            for e in svc_evs:
                if (e.get("begin_timestamp") or 0) > cb:
                    next_ev = e
                    break

        now_time = now_title = ""
        now_begin = now_dur = 0
        if now_ev and now_ev.get("title"):
            now_title = clean_epg_text(now_ev.get("title", ""), single_line=True)
            now_begin = int(now_ev.get("begin_timestamp") or 0)
            now_dur = int(now_ev.get("duration_sec") or 0)
            if now_begin > 0 and now_dur > 0:
                now_time = f"{fmt_epg_time(now_begin)} - {fmt_epg_time(now_begin + now_dur)}"

        next_time = next_title = next_dur_text = ""
        if next_ev and next_ev.get("title"):
            next_title = clean_epg_text(next_ev.get("title", ""), single_line=True)
            nb = int(next_ev.get("begin_timestamp") or 0)
            nd = int(next_ev.get("duration_sec") or 0)
            if nb > 0 and nd > 0:
                next_time = f"{fmt_epg_time(nb)} - {fmt_epg_time(nb + nd)}"
                next_dur_text = f"{int(nd // 60)} min"
            elif nb > 0:
                next_time = fmt_epg_time(nb)

        picon_path = self.picon_manager.get_cached_path(sref, name)
        if not picon_path:
            self.picon_manager.get_picon(sref, name, self._on_fullscreen_picon_ready)

        return {
            "ch_title": ch_title,
            "now_time": now_time,
            "now_title": now_title,
            "now_begin": now_begin,
            "now_dur": now_dur,
            "next_time": next_time,
            "next_title": next_title,
            "next_dur_text": next_dur_text,
            "picon_path": picon_path,
            "source_tag": (
                (
                    format_e2i_source_tag(sref)
                    if is_e2iplayer_sref(sref)
                    else ("IPTV" if self._is_iptv_sref(sref) else "ENIGMA2")
                )
                + (" (ZAPAS)" if use_backup else "")
            ),
        }

    def _on_fullscreen_picon_ready(self, sref, tex):
        app = App.get_running_app()
        if app and app.root and app.root.current == "player" and self.video_backend.current_sref == sref:
            path = self.picon_manager.get_cached_path(sref)
            if path:
                self.video_backend.update_infobar_picon(path)

    def play_active_fullscreen(self):
        """Expand the active preview independently of the bouquet."""

        if self._pig_auto_ev is not None:
            self._pig_auto_ev.cancel()
            self._pig_auto_ev = None

        item = self.playing_item
        backend = self.video_backend

        if (
            backend.is_playing
            and item
            and backend.current_sref
            and item.get("sref") == backend.current_sref
        ):
            self.play_channel_fullscreen(
                item,
                use_backup=self._using_backup_decoder,
            )
            return

        self.play_selected_fullscreen()

    def play_selected_fullscreen(self):
        it = self.get_selected_channel()
        if it:
            self.play_channel_fullscreen(it)

    def _fetch_resolve_links_worker(self, sref, callback):
        cfg = dict(App.get_running_app().config_data)
        primary_ip = (cfg.get("ip") or "").strip()
        backup_ip = (cfg.get("backup_ip") or "").strip()
        ip = (
            self._active_stream_ip
            if self._active_stream_ip
            else (backup_ip if (not self.e2i_proxy_active and self.e2i_proxy_active_backup and backup_ip) else primary_ip)
        )
        port = get_e2i_proxy_port(cfg)
        if not ip or not port:
            Clock.schedule_once(lambda dt: callback(None, "Port E2iStreamProxy nie jest skonfigurowany."))
            return

        def _worker():
            variants = None
            err = ""
            try:
                url = f"http://{ip}:{port}/resolve?ref={urllib.parse.quote(sref, safe='')}"
                req = urllib.request.Request(url, headers={"User-Agent": "SIECIOR-TV-PRO"})
                with urllib.request.urlopen(req, timeout=18) as resp:
                    payload = json.loads(resp.read().decode("utf-8", "replace"))
                if not payload.get("ok"):
                    err = payload.get("error") or "Błąd pobierania listy wariantów."
                else:
                    variants = extract_top_res_audio_variants(payload.get("links") or [])
            except Exception as e:
                err = f"Błąd odczytu wariantów: {e}"
            Clock.schedule_once(lambda dt, v=variants, m=err: callback(v, m))

        threading.Thread(target=_worker, daemon=True).start()

    def apply_e2i_audio_variant_idx(self, new_idx, return_to_player=True):
        it = self.playing_item or self.get_selected_channel()
        if not it or not it.get("e2i"):
            return
        sref = it["sref"]
        new_idx = int(new_idx)
        old_idx = self._selected_variant_idx(sref)
        self._e2i_selected_idx[sref] = new_idx

        chosen_label = f"Wariant #{new_idx}"
        res_txt = ""
        for v in (self._e2i_variants_cache.get(sref) or []):
            if int(v.get("idx", -1)) == new_idx:
                chosen_label = v.get("label", chosen_label)
                res_txt = v.get("res_text", "")
                break

        self._toast_until = time.monotonic() + 3.5
        self.subinfo_lbl.color = C_MINT
        self.subinfo_lbl.text = f"Audio [{res_txt}]: {chosen_label}" if res_txt else f"Audio: {chosen_label}"
        Clock.schedule_once(self._restore_subinfo_color, 3.55)

        if new_idx == old_idx and self.video_backend.is_playing and self.video_backend.current_sref == sref:
            return
        if return_to_player:
            self.play_channel_fullscreen(it)
        elif self.video_backend.is_playing and self.video_backend.current_sref == sref:
            self._start_pig_for_item(it, save_last=False)

    def _show_variant_modal(self, item, variants, return_to_player=False):
        sref = item["sref"]
        cur_idx = self._selected_variant_idx(sref)
        ch_name = item.get("name", "")
        res_tag = variants[0].get("res_text", "") if variants else ""

        # Na Android TV w trybie pełnoekranowym używamy natywnej nakładki Androida (nad TextureView)
        if return_to_player and self.video_backend.is_embedded:
            title_txt = f"AUDIO I NAPISY  •  {res_tag}" if res_tag else "AUDIO I NAPISY"
            app = App.get_running_app()
            if self.video_backend.open_custom_audio_menu(title_txt, variants, cur_idx):
                if app:
                    app._awaiting_e2i_audio_pick = True
                return

        if self.active_modal:
            try:
                self.active_modal.dismiss()
            except Exception:
                pass
            self.active_modal = None

        def _on_picked(chosen):
            self.apply_e2i_audio_variant_idx(int(chosen.get("idx", 0)), return_to_player=return_to_player)

        modal = E2iAudioVariantModal(
            channel_name=ch_name,
            variants=variants,
            current_idx=cur_idx,
            on_select=_on_picked,
        )
        modal.bind(on_dismiss=lambda *a: setattr(self, "active_modal", None))
        self.active_modal = modal
        modal.open()

    def open_e2i_audio_selector_for_selected(self):
        it = self.get_selected_channel()
        if not it or not it.get("e2i"):
            return False
        if self._is_e2i_blocked(it):
            self._show_encrypted_modal(it)
            return True
        sref = it["sref"]
        if sref in self._e2i_variants_cache:
            vars_list = self._e2i_variants_cache[sref]
            if vars_list:
                self._show_variant_modal(it, vars_list, return_to_player=False)
            else:
                self._toast_until = time.monotonic() + 2.5
                self.subinfo_lbl.color = C_GRAY
                self.subinfo_lbl.text = "Ten kanał ma tylko jeden strumień w najwyższej rozdzielczości."
                Clock.schedule_once(self._restore_subinfo_color, 2.55)
            return True

        self._e2i_var_req += 1
        req_id = self._e2i_var_req
        self._toast_until = time.monotonic() + 8.0
        self.subinfo_lbl.color = C_CYAN
        self.subinfo_lbl.text = f"Pobieram warianty audio dla {it.get('name', '')}..."

        def _cb(vars_list, err_msg):
            if req_id != self._e2i_var_req:
                return
            if err_msg:
                self._toast_until = time.monotonic() + 4.0
                self.subinfo_lbl.color = C_ERROR
                self.subinfo_lbl.text = err_msg
                Clock.schedule_once(self._restore_subinfo_color, 4.05)
                return
            self._e2i_variants_cache[sref] = vars_list
            if vars_list:
                self._toast_until = 0.0
                self.subinfo_lbl.color = C_MUTED
                self._show_variant_modal(it, vars_list, return_to_player=False)
            else:
                self._toast_until = time.monotonic() + 2.5
                self.subinfo_lbl.color = C_GRAY
                self.subinfo_lbl.text = "Ten kanał ma tylko jeden strumień w najwyższej rozdzielczości."
                Clock.schedule_once(self._restore_subinfo_color, 2.55)

        self._fetch_resolve_links_worker(sref, _cb)
        return True

    def try_open_e2i_audio_selector(self, return_to_player=True):
        it = self.playing_item or self.get_selected_channel()
        if not it or not it.get("e2i") or self._is_e2i_blocked(it):
            return False
        sref = it["sref"]
        if sref in self._e2i_variants_cache:
            vars_list = self._e2i_variants_cache[sref]
            if vars_list:
                self._show_variant_modal(it, vars_list, return_to_player=return_to_player)
                return True
            return False

        self._e2i_var_req += 1
        req_id = self._e2i_var_req
        self.video_backend.show_toast("Audio", "Sprawdzam warianty strumienia...", 2.5)

        def _cb(vars_list, err_msg):
            if req_id != self._e2i_var_req:
                return
            app = App.get_running_app()
            same_chan = bool(self.playing_item and self.playing_item.get("sref") == sref)
            if not (app and app.root and app.root.current == "player" and same_chan):
                return
            if vars_list:
                self._e2i_variants_cache[sref] = vars_list
                self._show_variant_modal(it, vars_list, return_to_player=return_to_player)
            else:
                self._e2i_variants_cache[sref] = None
                self.video_backend.open_track_menu(0)

        self._fetch_resolve_links_worker(sref, _cb)
        return True

    def play_channel_fullscreen(self, item, use_backup=False, failover_reason=""):
        sref, name = item["sref"], item["name"]

        for i, x in enumerate(self.items):
            if x.get("sref") == sref:
                self.selected_idx = i
                self._ensure_visible()
                break

        if self._is_e2i_blocked(item):
            app = App.get_running_app()
            if app and app.root and app.root.current != "main":
                app.root.current = "main"
            self._show_encrypted_modal(item)
            return

        app = App.get_running_app()
        cfg = app.config_data
        primary_ip = (cfg.get("ip") or "").strip()
        backup_ip = (cfg.get("backup_ip") or "").strip()
        is_e2i = is_e2iplayer_sref(sref)

        use_backup, failover_reason, direct_backup, quiet_backup = self._route_to_backup(
            sref, is_e2i, use_backup, failover_reason, primary_ip, backup_ip
        )

        self._stop_e2i_proxy_if_active(next_is_e2i=is_e2i and not use_backup)
        self._begin_play_attempt(use_backup, direct_backup)

        target_ip = backup_ip if (use_backup and backup_ip) else primary_ip
        self._active_stream_ip = target_ip
        self.playing_item = item
        app.update_config_fields(last_sref=sref, last_bouquet_idx=self.bouquet_idx)

        ib_data = self._build_infobar_data(item, use_backup=use_backup)
        embedded_fs, msg = self.video_backend.play_fullscreen(
            self._stream_url_for(sref, ip_override=target_ip, use_backup=use_backup), sref, name, infobar_data=ib_data
        )
        if use_backup:
            why = f" ({failover_reason})" if failover_reason else ""
            if not quiet_backup:
                self.video_backend.show_toast(
                    "Dekoder zapasowy",
                    f"Błąd na {primary_ip}{why} — łączę z {backup_ip}",
                    4.5,
                )
            self._toast_until = time.monotonic() + 5.0
            self.subinfo_lbl.color = (1.0, 0.80, 0.30, 1)
            self.subinfo_lbl.text = f"Dekoder zapasowy ({backup_ip}){why}: {name}"
            Clock.schedule_once(self._restore_subinfo_color, 5.05)
            self._start_backup_error_watch(self._play_attempt_id, primary_ip, backup_ip)
        else:
            self.subinfo_lbl.text = msg
            if backup_ip and backup_ip != primary_ip:
                self._start_failover_monitor(item, "fullscreen", primary_ip, backup_ip)
            else:
                self._cancel_failover_monitor()

        self._render_viewport()
        if embedded_fs and self.video_backend.is_embedded:
            app.root.current = "player"

    def zap_in_fullscreen(self, delta):
        self.move_selection(delta)
        it = self.get_selected_channel()
        if it:
            self.play_channel_fullscreen(it)

    @_siecior_perf("EPG_DISPATCH")
    def _fetch_epg_bouquet(self, b_ref):
        if not b_ref:
            return

        self._epg_b_req += 1
        rid = self._epg_b_req
        started = time.perf_counter()

        app = App.get_running_app()
        data_dir = app.user_data_dir
        cfg = dict(app.config_data)

        refs = [
            item["sref"]
            for item in self.items
            if item.get("type") == "channel"
            and item.get("sref")
            and not self._is_e2i_blocked(item)
        ]

        profiles = get_ordered_webif_profiles(
            cfg,
            prefer_backup=self._webif_active_is_backup,
        )

        def fetch_one(prof, bref, kind):
            base = f"http://{prof['ip']}:{prof['web_port']}"
            ref = urllib.parse.quote(bref, safe="")
            url = f"{base}/api/epg{kind}?bRef={ref}"

            req = make_webif_request(url, profile=prof)

            with urllib.request.urlopen(req, timeout=6) as r:
                return clean_epg_events(
                    json.loads(r.read().decode("utf-8")).get("events", [])
                )

        def worker():
            from epg_runtime_pro import fetch_bouquet_pro

            evs_now, evs_next = [], []
            published = None

            def apply_result(now_events, next_events, phase):
                if rid != self._epg_b_req:
                    return

                elapsed = (
                    time.perf_counter() - started
                ) * 1000

                self._apply_epg_bouquet(
                    rid, now_events, next_events
                )

                print(
                    "[SIECIOR_EPG_PRO]",
                    "BOUQUET_" + phase + "_APPLY",
                    "now=" + str(len(now_events)),
                    "next=" + str(len(next_events)),
                    "elapsed_ms=%.2f" % elapsed,
                )

            def publish_local(now_events, next_events):
                nonlocal published

                published = (
                    [dict(e) for e in now_events],
                    [dict(e) for e in next_events],
                )

                Clock.schedule_once(
                    lambda dt, n=now_events, x=next_events:
                        apply_result(n, x, "LOCAL"),
                    0
                )

            for prof in profiles:
                try:
                    evs_now, evs_next = fetch_bouquet_pro(
                        data_dir, prof, b_ref, refs, fetch_one,
                        on_local=publish_local,
                    )

                    if evs_now or evs_next:
                        break
                except Exception:
                    continue

            # Do not repaint an identical offline result.
            if published == (evs_now, evs_next):
                print(
                    "[SIECIOR_EPG_PRO] BOUQUET_DUPLICATE_SKIP"
                )
                return

            Clock.schedule_once(
                lambda dt, n=evs_now, x=evs_next:
                    apply_result(n, x, "FINAL"),
                0
            )

        threading.Thread(
            target=worker,
            daemon=True,
        ).start()

    @_siecior_perf("EPG_APPLY")
    def _apply_epg_bouquet(self, rid, events_now, events_next):
        if rid != self._epg_b_req:
            return
        now_ts = time.time()
        # Udane pobranie zastępuje poprzednie dane w całości (przy błędzie sieci zostają stare)
        if events_now:
            self.epg_now = {}
        if events_next:
            self.epg_next = {}
        for ev in events_now:
            sref = ev.get("sref", "")
            if not sref:
                continue
            b, d = ev.get("begin_timestamp") or 0, ev.get("duration_sec") or 0
            ev["_progress"] = max(0.0, min(1.0, (now_ts - b) / d)) if b > 0 and d > 0 else 0.0
            self.epg_now[sref] = ev
            sh = short_sref(sref)
            if sh and sh != sref:
                self.epg_now.setdefault(sh, ev)
        for ev in events_next:
            sref = ev.get("sref", "")
            if sref:
                self.epg_next[sref] = ev
                sh = short_sref(sref)
                if sh and sh != sref:
                    self.epg_next.setdefault(sh, ev)
        self._render_viewport()
        it = self.get_selected_channel()
        if it and not self._is_e2i_blocked(it):
            self._render_left_epg(self._epg_lookup(self.epg_now, it["sref"]), self.epg_service_cache.get(it["sref"], []))

    def _epg_local_progress_tick(self, dt):
        app = App.get_running_app()

        if not app or not app.root:
            return

        if app.root.current != "main":
            return

        if not self.items:
            return

        now = time.time()

        def bounds(event):
            if not event:
                return 0, 0

            try:
                b = int(event.get("begin_timestamp") or 0)
                d = int(event.get("duration_sec") or 0)
                return b, d
            except (TypeError, ValueError, OverflowError):
                return 0, 0

        def current(event):
            b, d = bounds(event)
            return b > 0 and d > 0 and b <= now < b + d

        # Update each unique event once, even with short-ref aliases.
        seen = set()

        for ref, event in list(self.epg_now.items()):
            if not current(event):
                self.epg_now.pop(ref, None)
                continue

            marker = id(event)

            if marker in seen:
                continue

            seen.add(marker)

            b, d = bounds(event)
            event["_progress"] = max(
                0.0, min(1.0, (now - b) / d)
            )

        # Promote NEXT when its broadcast begins.
        for ref, event in list(self.epg_next.items()):
            b, d = bounds(event)

            if current(event):
                self.epg_now[ref] = event
                event["_progress"] = max(
                    0.0, min(1.0, (now - b) / d)
                )
                self.epg_next.pop(ref, None)

            elif b <= 0 or d <= 0 or b + d <= now:
                self.epg_next.pop(ref, None)

        # Full local schedule of selected channel.
        item = self.get_selected_channel()

        if item and not self._is_e2i_blocked(item):
            ref = item["sref"]
            events = self.epg_service_cache.get(ref, [])

            current_event = next(
                (e for e in events if current(e)),
                None,
            )

            if current_event is None:
                current_event = self._epg_lookup(
                    self.epg_now, ref
                )

            self._render_left_epg(current_event, events)

        self._render_viewport()

    def _epg_request_background_sync(self):
        app = App.get_running_app()

        if not app or not app.root:
            return

        if app.root.current != "main":
            return

        try:
            from epg_sync_pro import EPGSyncPRO

            cfg = dict(app.config_data)

            profiles = get_ordered_webif_profiles(
                cfg,
                prefer_backup=self._webif_active_is_backup,
            )

            refs = [
                item["sref"]
                for item in self.items
                if item.get("type") == "channel"
                and item.get("sref")
                and not self._is_e2i_blocked(item)
            ]

            sync = getattr(self, "_epg_sync_pro", None)

            if not refs or not profiles:
                if sync:
                    sync.cancel()
                return

            if sync is None:
                sync = EPGSyncPRO()
                self._epg_sync_pro = sync

            def fetch(prof, ref):
                base = f"http://{prof['ip']}:{prof['web_port']}"
                url = f"{base}/api/epgservice?sRef={urllib.parse.quote(ref, safe='')}"

                req = make_webif_request(url, profile=prof)

                with urllib.request.urlopen(req, timeout=5) as r:
                    evs = clean_epg_events(
                        json.loads(r.read().decode("utf-8")).get("events", [])
                    )

                if not evs and is_e2iplayer_sref(ref):
                    alt = short_sref(ref)

                    if alt and alt != ref:
                        url = f"{base}/api/epgservice?sRef={urllib.parse.quote(alt, safe='')}"
                        req = make_webif_request(url, profile=prof)

                        with urllib.request.urlopen(req, timeout=5) as r:
                            evs = clean_epg_events(
                                json.loads(r.read().decode("utf-8")).get("events", [])
                            )

                return evs

            sync.submit(
                app.user_data_dir,
                profiles,
                refs,
                fetch,
            )

        except Exception as exc:
            print(
                "[SIECIOR_EPG_SYNC] DISPATCH_ERROR",
                type(exc).__name__
            )

    def _refresh_epg_tick(self, dt):
        """Okresowo odświeża EPG bieżącego bukietu, żeby lista i infobar nie pokazywały zakończonych audycji."""
        app = App.get_running_app()
        if app and app.root and app.root.current == "settings":
            return
        if not self.bouquets or not (0 <= self.bouquet_idx < len(self.bouquets)):
            return
        now_ts = time.time()
        for sref in list(self.epg_service_cache):
            pending = [
                e for e in self.epg_service_cache[sref]
                if (e.get("begin_timestamp") or 0) + (e.get("duration_sec") or 0) > now_ts
            ]
            if len(pending) >= 3:
                self.epg_service_cache[sref] = pending
            else:
                del self.epg_service_cache[sref]
        self._fetch_epg_bouquet(self.bouquets[self.bouquet_idx].get("servicereference", ""))
        it = self.get_selected_channel()
        if it and it["sref"] not in self.epg_service_cache and not self._is_e2i_blocked(it):
            self._fetch_epg_service(it["sref"])
        self._epg_request_background_sync()

    def _fetch_epg_service(self, sref):
        if not sref:
            return

        if sref in self.epg_service_cache:
            return self._render_left_epg(
                self._epg_lookup(self.epg_now, sref),
                self.epg_service_cache[sref]
            )

        self._epg_s_req += 1
        rid = self._epg_s_req

        app = App.get_running_app()
        data_dir = app.user_data_dir

        cfg = dict(app.config_data)
        profiles = get_ordered_webif_profiles(
            cfg, prefer_backup=self._webif_active_is_backup
        )

        def fetch(prof, ref):
            base = f"http://{prof['ip']}:{prof['web_port']}"
            url = f"{base}/api/epgservice?sRef={urllib.parse.quote(ref, safe='')}"

            req = make_webif_request(url, profile=prof)

            with urllib.request.urlopen(req, timeout=5) as r:
                evs = clean_epg_events(
                    json.loads(r.read().decode("utf-8")).get("events", [])
                )

            if not evs and is_e2iplayer_sref(ref):
                alt = short_sref(ref)

                if alt and alt != ref:
                    url = f"{base}/api/epgservice?sRef={urllib.parse.quote(alt, safe='')}"
                    req = make_webif_request(url, profile=prof)

                    with urllib.request.urlopen(req, timeout=5) as r:
                        evs = clean_epg_events(
                            json.loads(r.read().decode("utf-8")).get("events", [])
                        )

            return evs

        def worker():
            from epg_runtime_pro import fetch_service

            evs, prof, status = fetch_service(
                data_dir, profiles, sref, fetch,
                priority=0,
            )

            if evs:
                Clock.schedule_once(
                    lambda dt: self._apply_epg_service(
                        rid, sref, evs
                    )
                )

        threading.Thread(
            target=worker, daemon=True
        ).start()

    def _apply_epg_service(self, rid, sref, events):
        if rid != self._epg_s_req:
            return

        it = self.get_selected_channel()

        if not it or it["sref"] != sref:
            return

        self.epg_service_cache[sref] = events[:10]

        self._render_left_epg(
            self._epg_lookup(self.epg_now, sref),
            events[:10]
        )

    def _render_left_epg(self, now_ev, service_events):
        now_ts = time.time()
        def is_current(event):
            if not event:
                return False

            try:
                b = int(event.get("begin_timestamp") or 0)
                d = int(event.get("duration_sec") or 0)
                return b > 0 and d > 0 and b <= now_ts < b + d
            except (TypeError, ValueError, OverflowError):
                return False

        cur = now_ev if is_current(now_ev) else next(
            (e for e in service_events if is_current(e)),
            None,
        )
        upcoming = []
        if cur and service_events:
            cb = cur.get("begin_timestamp") or 0
            upcoming = [e for e in service_events if (e.get("begin_timestamp") or 0) > cb][:len(self.upcoming_lbls)]

        if cur and cur.get("title"):
            self.epg_title_lbl.text = clean_epg_text(cur.get("title", ""), single_line=True)
            desc = clean_epg_text(cur.get("longdesc") or cur.get("shortdesc") or "", single_line=True)
            self.epg_desc_lbl.text = desc or "Brak szczegółowego opisu audycji."
            b, d = cur.get("begin_timestamp") or 0, cur.get("duration_sec") or 0
            if b > 0 and d > 0:
                self.epg_start_lbl.text, self.epg_end_lbl.text = fmt_epg_time(b), fmt_epg_time(b + d)
                self.main_progress.set_progress(max(0.0, min(1.0, (now_ts - b) / d)), visible=True)
            else:
                self.epg_start_lbl.text = self.epg_end_lbl.text = ""
                self.main_progress.set_progress(0.0, visible=False)
        else:
            app = App.get_running_app()
            rmode = app.get_remote_mode() if app else "android"
            self.epg_title_lbl.text = "Brak danych EPG"
            if rmode == "enigma2":
                self.epg_desc_lbl.text = "OK = pełny ekran  |  ZIELONY = Bukiety  |  ŻÓŁTY = Menu  |  NIEBIESKI = Odśwież"
            else:
                self.epg_desc_lbl.text = "OK = pełny ekran  |  ◄ = Menu & Bukiety  |  2×◄ = EPG / MENU / EXIT"
            self.epg_start_lbl.text = self.epg_end_lbl.text = ""
            self.main_progress.set_progress(0.0, visible=False)

        for i, lbl in enumerate(self.upcoming_lbls):
            if i < len(upcoming):
                ev = upcoming[i]
                up_t = clean_epg_text(ev.get("title", ""), single_line=True)
                lbl.text = f"[color=#D5DCE4]{fmt_epg_time(ev.get('begin_timestamp'))}[/color]  [color=#48BF84]{escape_markup(up_t)}[/color]"
            else:
                lbl.text = ""

    def _delayed_open_bouquet(self, dt):
        self._left_timer = None
        self.open_bouquet_modal()

    def handle_dpad(self, key, key_id=None):
        app = App.get_running_app()
        rmode = app.get_remote_mode() if app else "android"

        if self.active_modal:
            if isinstance(self.active_modal, BouquetModal):
                if rmode == "android" and key == 276 and (time.monotonic() - getattr(self.active_modal, "opened_at", 0.0)) <= 0.35:
                    self.active_modal.dismiss()
                    self._enter_lbtn_focus(0)
                    return True
                if key == ord("r") or (rmode == "enigma2" and key == ord("g")):
                    self.active_modal.dismiss()
                    return True
            if hasattr(self.active_modal, "handle_key"):
                return self.active_modal.handle_key(key)
            return True

        if self._lbtn_focus:
            if key == 276:
                self._lbtn_idx = (self._lbtn_idx - 1) % len(self._lbtn_widgets)
                self._refresh_lbtn_focus()
                return True
            if key == 275:
                self._lbtn_idx = (self._lbtn_idx + 1) % len(self._lbtn_widgets)
                self._refresh_lbtn_focus()
                return True
            if key in (13, 271, 23):
                fn = self._lbtn_actions[self._lbtn_idx]
                self._exit_lbtn_focus()
                fn()
                return True
            if key in (273, 274, 27):
                self._exit_lbtn_focus()
                return True
            if key in (ord("r"), ord("g"), ord("y"), ord("b")):
                self._exit_lbtn_focus()
            else:
                return True

        if rmode == "enigma2":
            if self._left_timer is not None:
                self._left_timer.cancel()
                self._left_timer = None
            if key == 273:
                self.move_selection(-1)
                return True
            if key == 274:
                self.move_selection(1)
                return True
            if key == 276:
                self.move_selection(-self.VISIBLE_ROWS)
                return True
            if key == 275:
                self.move_selection(self.VISIBLE_ROWS)
                return True
            if key == 280:
                self._cycle_bouquet(1)
                return True
            if key == 281:
                self._cycle_bouquet(-1)
                return True
            if key == 27:
                self.show_exit_hint()
                return True
            if key in (13, 271, 23):
                self.play_selected_fullscreen()
                return True
            if key == ord("r"):
                self._focus_channel_list_action()
                return True
            if key == ord("g"):
                self.open_bouquet_modal()
                return True
            if key == ord("y"):
                self.open_settings()
                return True
            if key == ord("b"):
                self.load_bouquets()
                return True
            if key == ord("a"):
                self.open_e2i_audio_selector_for_selected()
                return True
            if key in (ord("e"), ord("i")):
                app.open_epg_from("main")
                return True
            if key == ord("m"):
                self.open_settings()
                return True
            return False

        if rmode == "custom":
            if self._left_timer is not None:
                self._left_timer.cancel()
                self._left_timer = None
            kid = key_id or kivy_key_to_key_id(key)
            act = app.resolve_custom_action("list", kid) if app else None
            if act and self._exec_list_action(act):
                return True
            if key == 273:
                self.move_selection(-1)
                return True
            if key == 274:
                self.move_selection(1)
                return True
            if key == 276:
                self.move_selection(-self.VISIBLE_ROWS)
                return True
            if key == 275:
                self.move_selection(self.VISIBLE_ROWS)
                return True
            if key == 280:
                self.move_selection(-self.VISIBLE_ROWS)
                return True
            if key == 281:
                self.move_selection(self.VISIBLE_ROWS)
                return True
            if key == 27:
                self.show_exit_hint()
                return True
            if key in (13, 271, 23):
                self.play_selected_fullscreen()
                return True
            if key == ord("m"):
                # Awaryjne wejście do Ustawień klawiszem MENU, o ile nie przypisano go do innej akcji
                self.open_settings()
                return True
            return False

        # Domyślny tryb "android" (identyczny z v1.6)
        if key == 276:
            if self._left_timer is not None:
                self._left_timer.cancel()
                self._left_timer = None
                self._enter_lbtn_focus(0)
            else:
                self._left_timer = Clock.schedule_once(self._delayed_open_bouquet, 0.24)
            return True

        if self._left_timer is not None:
            self._left_timer.cancel()
            self._left_timer = None

        if key == 273:
            self.move_selection(-1)
            return True
        if key == 274:
            self.move_selection(1)
            return True
        if key in (275, 281):
            self.move_selection(self.VISIBLE_ROWS)
            return True
        if key == 280:
            self.move_selection(-self.VISIBLE_ROWS)
            return True
        if key == 27:
            self.show_exit_hint()
            return True
        if key in (13, 271, 23):
            self.play_selected_fullscreen()
            return True
        if key == ord("r"):
            self.open_bouquet_modal()
            return True
        if key == ord("g"):
            self.load_bouquets()
            return True
        if key == ord("y"):
            self.open_true_pip()
            return True
        if key == ord("a"):
            self.open_e2i_audio_selector_for_selected()
            return True
        if key == ord("b"):
            self.open_settings()
            return True
        if key == ord("e"):
            app.open_epg_from("main")
            return True
        if key == ord("m"):
            self.open_settings()
            return True
        return False


class EnigmaTVApp(App):
    def build(self):
        self.title = "Enigma2 TV"
        Window.clearcolor = C_BLACK
        self.config_path = os.path.join(self.user_data_dir, "enigma_config.json")
        self.config_data = self.load_enigma_config()
        self.picon_manager = PiconManager(os.path.join(self.user_data_dir, "picons_cache"))
        self.video_backend = AndroidLibVLCBackend() if platform == "android" else DesktopVLCBackend()

        # NoTransition eliminuje czarny ekran FBO przy przejściu Fullscreen TextureView <-> EPG
        sm = ScreenManager(transition=NoTransition())
        self.settings_screen = SettingsScreen(self.video_backend, name="settings")
        self.main_screen = EnigmaChannelSelectionScreen(self.video_backend, self.picon_manager, name="main")
        self.player_screen = FullscreenPlayerScreen(self.video_backend, name="player")
        self.epg_screen = EPGScreen(self.video_backend, self.picon_manager, name="epg")

        for sc in (self.settings_screen, self.main_screen, self.player_screen, self.epg_screen):
            sm.add_widget(sc)

        if self.config_data.get("ip"):
            sm.current = "main"
            Clock.schedule_once(lambda dt: self.main_screen.load_bouquets(), 0.15)
        else:
            sm.current = "settings"

        self._last_back_ts = 0.0
        self._awaiting_e2i_audio_pick = False
        Window.bind(on_keyboard=self.on_keyboard)
        self._android_activity_cls = None
        if platform == "android":
            try:
                from jnius import autoclass
                self._android_activity_cls = autoclass("org.kivy.android.PythonActivity")
                Clock.schedule_interval(self._poll_tv_keys, 1.0 / 30.0)
            except Exception:
                pass
        old_apk = self._get_update_apk_path()
        legacy_apk = os.path.join(os.path.dirname(os.path.dirname(old_apk)), "update.apk")
        for stale in (old_apk, legacy_apk):
            if os.path.exists(stale):
                try:
                    os.remove(stale)
                except Exception:
                    pass
        self.apply_remote_settings()
        return sm

    def get_remote_mode(self):
        rm = (self.config_data or {}).get("remote_mode", "android")
        return rm if any(k == rm for k, _ in REMOTE_MODES) else "android"

    def get_custom_keymap(self):
        return normalize_custom_keymap((self.config_data or {}).get("custom_keymap"))

    def resolve_custom_action(self, group, key_id):
        if not key_id:
            return None
        km = self.get_custom_keymap()
        for aid, kid in km.items():
            if kid == key_id and CUSTOM_ACTION_META.get(aid, {}).get("group") == group:
                return aid
        return None

    def set_android_key_capture(self, enabled):
        if platform == "android" and self._android_activity_cls:
            try:
                self._android_activity_cls.setTvKeyCaptureMode(bool(enabled))
            except Exception:
                pass

    def _is_custom_key_capture_active(self):
        return bool(
            self.root
            and self.root.current == "settings"
            and self.settings_screen.active_modal is not None
            and hasattr(self.settings_screen.active_modal, "is_capturing")
            and self.settings_screen.active_modal.is_capturing()
        )

    def _build_infobar_hint_text(self):
        rmode = self.get_remote_mode()
        if rmode == "enigma2":
            return "[▲ ▼ / CZERW] Lista   •   [◄ ► / CH±] Kanał   •   [AUDIO / ŻÓŁTY] Audio   •   [EPG] EPG   •   [OK] Pasek"
        if rmode == "custom":
            km = self.get_custom_keymap()
            k_aud = key_id_to_label(km.get("player_audio", ""))
            k_epg = key_id_to_label(km.get("player_epg", ""))
            k_prev = key_id_to_label(km.get("player_zap_prev", ""))
            k_next = key_id_to_label(km.get("player_zap_next", ""))
            k_ib = key_id_to_label(km.get("player_infobar", ""))
            k_list = key_id_to_label(km.get("player_list", ""))
            return f"[{k_aud}] Audio   •   [{k_epg}] EPG   •   [{k_prev}/{k_next}] Kanał   •   [{k_ib}] Pasek   •   [{k_list}] Lista"
        return "[◄ / MENU] Audio & Napisy   •   [►] EPG   •   [▲ ▼] Kanał   •   [OK] Pasek   •   [WSTECZ] Lista"

    def apply_remote_settings(self):
        if platform == "android" and self._android_activity_cls:
            try:
                csv = extract_custom_android_keycodes(self.get_custom_keymap()) if self.get_remote_mode() == "custom" else ""
                self._android_activity_cls.setCustomTvKeys(csv)
            except Exception:
                pass
        if hasattr(self, "main_screen") and self.main_screen:
            self.main_screen.refresh_remote_ui()
        if hasattr(self, "video_backend") and self.video_backend:
            self.video_backend.set_infobar_hint(self._build_infobar_hint_text())

    def open_epg_from(self, source_screen):
        ch = self.main_screen.playing_item if (source_screen == "player" and self.main_screen.playing_item) else self.main_screen.get_selected_channel()
        if not ch:
            return
        b_ref = ""
        if self.main_screen.bouquets:
            b_ref = self.main_screen.bouquets[self.main_screen.bouquet_idx].get("servicereference", "")
        initial_now = self.main_screen._epg_lookup(self.main_screen.epg_now, ch.get("sref", ""))
        self.epg_screen.open_for_channel(
            channel_item=ch,
            bouquet_items=self.main_screen.items,
            bouquet_ref=b_ref,
            return_screen=source_screen,
            start_mode="single",
            initial_now_ev=initial_now,
        )
        self.root.current = "epg"

    def check_for_updates(self):
        """Uruchamia sprawdzanie aktualizacji z GitHuba w tle."""
        if getattr(self, "_updating", False):
            self._show_update_info("Aktualizacja już w toku...")
            return
        self._updating = True
        self._show_update_info("Sprawdzanie aktualizacji na GitHub...")
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    def _check_updates_worker(self):
        url = "https://api.github.com/repos/LoTeK71/SIECIOR-TV-PRO-SOURCE/releases/latest"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SIECIOR-TV-PRO"})
            with _urlopen_https(req, timeout=12) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err_msg = f"Błąd sieci: {e}"
            Clock.schedule_once(lambda dt, m=err_msg: self._finish_update_error(m))
            return

        tag = (data.get("tag_name") or "").lstrip("vV").strip()
        if not tag:
            Clock.schedule_once(lambda dt: self._finish_update_error("Brak tagu wersji w odpowiedzi GitHuba."))
            return

        if version_key(tag) <= version_key(APP_VERSION):
            info_msg = f"Masz już najnowszą wersję (v{APP_VERSION})."
            Clock.schedule_once(lambda dt, m=info_msg: self._finish_update_info(m))
            return

        apk_url = None
        apk_sha256 = ""

        expected_name = (
            f"SIECIOR-TV-PRO-{tag}-armeabi-v7a.apk"
        )

        expected_url = (
            "https://github.com/LoTeK71/"
            "SIECIOR-TV-PRO-SOURCE/releases/download/"
            f"v{tag}/{expected_name}"
        )

        for asset in data.get("assets", []):
            if asset.get("name") != expected_name:
                continue

            candidate = asset.get("browser_download_url")
            digest = str(asset.get("digest") or "").lower()

            if candidate != expected_url:
                continue

            if not re.fullmatch(
                r"sha256:[0-9a-f]{64}", digest
            ):
                continue

            apk_url = candidate
            apk_sha256 = digest.split(":", 1)[1]
            break

        if not apk_url:
            Clock.schedule_once(lambda dt: self._finish_update_error("Wydanie nie zawiera pliku APK."))
            return
        if not _is_trusted_https_url(apk_url, UPDATE_DOWNLOAD_HOSTS):
            Clock.schedule_once(lambda dt: self._finish_update_error("Nieprawidłowy adres pliku APK w wydaniu."))
            return

        Clock.schedule_once(lambda dt, t=tag, u=apk_url, h=apk_sha256: self._show_update_confirm(t, u, h))

    def _finish_update_error(self, msg):
        self._updating = False
        self._show_update_error(msg)

    def _finish_update_info(self, msg):
        self._updating = False
        self._show_update_info(msg)

    def _show_update_error(self, msg):
        print(f"[UPDATE][ERR] {msg}", flush=True)
        self.main_screen._toast_until = time.monotonic() + 8.0
        self.main_screen.subinfo_lbl.color = C_ERROR
        self.main_screen.subinfo_lbl.text = msg
        Clock.schedule_once(self.main_screen._restore_subinfo_color, 8.05)

    def _show_update_info(self, msg, duration=4.0):
        print(f"[UPDATE][INFO] {msg}", flush=True)
        self.main_screen._toast_until = time.monotonic() + duration
        self.main_screen.subinfo_lbl.color = C_CYAN
        self.main_screen.subinfo_lbl.text = msg
        Clock.schedule_once(self.main_screen._restore_subinfo_color, duration + 0.05)

    def _show_update_confirm(self, new_version, apk_url, apk_sha256=""):
        self._updating = False
        if self.main_screen.active_modal:
            try:
                self.main_screen.active_modal.dismiss()
            except Exception:
                pass
        modal = UpdateConfirmModal(new_version, lambda: self._download_and_install_apk(apk_url, apk_sha256))
        modal.bind(on_dismiss=lambda *a: setattr(self.main_screen, "active_modal", None))
        self.main_screen.active_modal = modal
        modal.open()

    def _get_update_apk_path(self):
        if platform == "android":
            try:
                from jnius import autoclass
                activity = autoclass("org.kivy.android.PythonActivity").mActivity
                files_dir = activity.getFilesDir().getAbsolutePath()
                return os.path.join(files_dir, "updates", "update.apk")
            except Exception:
                pass
        return os.path.join(self.user_data_dir, "updates", "update.apk")

    def _download_and_install_apk(self, url, expected_sha256=""):
        if getattr(self, "_updating", False):
            return
        self._updating = True
        dest = self._get_update_apk_path()
        self._show_update_info("Pobieranie aktualizacji APK...", duration=120.0)
        threading.Thread(target=self._download_apk_worker, args=(url, dest, expected_sha256), daemon=True).start()

    def _download_apk_worker(self, url, dest, expected_sha256=""):
        temporary = dest + ".part"
        try:
            if not re.fullmatch(
                r"[0-9a-f]{64}",
                expected_sha256 or "",
            ):
                raise ValueError("Missing or invalid SHA256")
            if not _is_trusted_https_url(url, UPDATE_DOWNLOAD_HOSTS):
                raise ValueError("Niezaufany adres pobierania")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            req = urllib.request.Request(url, headers={"User-Agent": "SIECIOR-TV-PRO"})
            sha = hashlib.sha256()
            with _urlopen_https(req, timeout=90) as r, open(temporary, "wb") as f:
                if not _is_trusted_https_url(r.geturl(), UPDATE_DOWNLOAD_HOSTS):
                    raise ValueError("Przekierowanie na niezaufany adres")
                total = int(r.headers.get("Content-Length") or 0)
                downloaded = 0
                last_pct = -1
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    f.write(chunk)
                    sha.update(chunk)
                    downloaded += len(chunk)
                    if total > 0:
                        pct = int(downloaded * 100 / total)
                        if pct >= last_pct + 5 or pct == 100:
                            last_pct = pct
                            Clock.schedule_once(
                                lambda dt, p=pct: self._show_update_info(f"Pobieranie aktualizacji: {p}%", duration=30.0)
                            )
            size_mb = os.path.getsize(temporary) / (1024.0 * 1024.0)
            with open(temporary, "rb") as f_chk:
                magic = f_chk.read(4)
            print(f"[UPDATE] Pobrano {dest} ({size_mb:.2f} MB), magic={magic!r}", flush=True)
            if magic != b"PK\x03\x04":
                raise ValueError("Pobrany plik nie jest poprawnym archiwum APK")
            if sha.hexdigest() != expected_sha256:
                raise ValueError("Suma kontrolna SHA-256 pliku APK nie zgadza się z wydaniem")
            if total > 0 and downloaded != total:
                raise ValueError("Incomplete APK download")

            os.replace(temporary, dest)

        except Exception as e:
            try:
                os.remove(temporary)
            except OSError:
                pass
            err_msg = f"Błąd pobierania: {e}"
            Clock.schedule_once(lambda dt, m=err_msg: self._finish_update_error(m))
            return
        Clock.schedule_once(lambda dt, p=dest: self._install_apk(p))

    def _install_apk(self, path):
        self._updating = False
        if platform != "android":
            self._show_update_info(f"Pobrano APK: {path}", duration=6.0)
            return
        try:
            from jnius import autoclass, cast
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            File = autoclass("java.io.File")
            BuildVersion = autoclass("android.os.Build$VERSION")
            FileProvider = autoclass("androidx.core.content.FileProvider")

            activity = PythonActivity.mActivity
            context = cast("android.content.Context", activity)
            pkg = activity.getPackageName()

            print(f"[UPDATE] Start instalacji: {path}, SDK={BuildVersion.SDK_INT}", flush=True)
            if BuildVersion.SDK_INT >= 26:
                pm = activity.getPackageManager()
                can_inst = pm.canRequestPackageInstalls()
                print(f"[UPDATE] canRequestPackageInstalls={can_inst}", flush=True)
                if not can_inst:
                    self.video_backend.hide()
                    Settings = autoclass("android.provider.Settings")
                    perm_intent = Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES)
                    perm_intent.setData(Uri.parse(f"package:{pkg}"))
                    perm_intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    activity.startActivity(perm_intent)
                    self._show_update_info("Zezwól na instalację z tego źródła i uruchom aktualizację ponownie.", duration=8.0)
                    return

            self.video_backend.hide()
            apk_file = File(path)
            apk_uri = FileProvider.getUriForFile(context, f"{pkg}.fileprovider", apk_file)
            print(f"[UPDATE] apk_uri={apk_uri.toString()}", flush=True)
            intent = Intent(Intent.ACTION_VIEW)
            intent.setDataAndType(apk_uri, "application/vnd.android.package-archive")
            intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            activity.startActivity(intent)
            print("[UPDATE] startActivity(ACTION_VIEW) wywołane", flush=True)
        except Exception as e:
            self._show_update_error(f"Błąd instalacji: {e}")

    def on_pause(self):
        """Aplikacja schodzi w tło (np. HOME): zwolnij strumień, żeby nie grał dalej i nie blokował tunera."""
        self._resume_playback = False
        try:
            self.set_android_key_capture(False)
            if self.video_backend.is_playing:
                if is_e2iplayer_sref(getattr(self.video_backend, "current_sref", "")):
                    active_ip = getattr(self.main_screen, "_active_stream_ip", "") or self.config_data.get("ip", "")
                    notify_e2i_proxy_stop(self.config_data, ip_override=active_ip)
                self.main_screen._cancel_failover_monitor()
                self.video_backend.hide()
                self._resume_playback = True
        except Exception as e:
            print(f"[LIFECYCLE] on_pause: {e}", flush=True)
        return True

    def on_resume(self):
        if getattr(self, "_resume_playback", False):
            self._resume_playback = False
            Clock.schedule_once(self._resume_after_pause, 0.4)

    def _resume_after_pause(self, dt):
        ms = self.main_screen
        cur = self.root.current if self.root else ""
        if cur == "player" and ms.playing_item:
            ms.play_channel_fullscreen(ms.playing_item)
        elif cur == "main":
            ms._on_enter_resume_pig(0)
        elif cur == "epg" and ms.playing_item:
            ms._start_pig_for_item(ms.playing_item, save_last=False)
            Clock.schedule_once(lambda _dt: self.epg_screen._sync_pig(), 0.3)

    def on_stop(self):
        self.set_android_key_capture(False)
        if is_e2iplayer_sref(getattr(self.video_backend, "current_sref", "")):
            active_ip = getattr(self.main_screen, "_active_stream_ip", "") or self.config_data.get("ip", "")
            notify_e2i_proxy_stop(self.config_data, ip_override=active_ip)
        self.video_backend.stop()
        self.picon_manager.shutdown()

    def _poll_tv_keys(self, dt):
        if not self._android_activity_cls:
            return
        while True:
            kc = self._android_activity_cls.pollTvKey()
            if kc < 0:
                break
            self._dispatch_android_keycode(kc)
        if self._awaiting_e2i_audio_pick:
            chosen_idx = self.video_backend.poll_custom_audio_choice()
            if chosen_idx >= 0:
                self._awaiting_e2i_audio_pick = False
                self.main_screen.apply_e2i_audio_variant_idx(chosen_idx, return_to_player=True)

    def _dispatch_android_keycode(self, kc):
        if self._is_custom_key_capture_active():
            self.settings_screen.active_modal.on_captured_key(android_kc_to_key_id(kc))
            return

        key_id = android_kc_to_key_id(kc)
        codepoint = ""
        nkey = None
        if kc == 19:
            nkey = 273
        elif kc == 20:
            nkey = 274
        elif kc == 21:
            nkey = 276
        elif kc == 22:
            nkey = 275
        elif kc in (23, 66, 160):
            nkey = 13
        elif kc == 4:
            nkey = 27
        elif kc == 82:
            nkey = ord("m")
        elif kc == 166:
            nkey = 280
        elif kc == 167:
            nkey = 281
        elif kc == 172:
            nkey = ord("e")
        elif kc == 165:
            nkey = ord("1") if self.root.current == "epg" else ord("e")
        elif kc == 183:
            nkey = ord("1") if self.root.current == "epg" else ord("r")
        elif kc == 184:
            nkey = ord("2") if self.root.current == "epg" else ord("g")
        elif kc == 185:
            nkey = ord("3") if self.root.current == "epg" else ord("y")
        elif kc == 186:
            nkey = ord("4") if self.root.current == "epg" else ord("b")
        elif kc == 222:
            nkey = ord("a")
        elif kc == 175:
            nkey = ord("s")
        elif kc == 67:
            nkey = 8
        elif 7 <= kc <= 16:
            if self.root.current == "epg":
                # Na ekranie EPG kody "1"-"4" oznaczają kolorowe przyciski; cyfry pilota nie mogą ich udawać
                nkey = -int(kc)
            else:
                nkey = 48 + (kc - 7)
                codepoint = str(kc - 7)
        elif key_id:
            nkey = -int(kc)

        if nkey is not None:
            handled = self._route_key(nkey, codepoint, key_id=key_id)
            if not handled and nkey == 27 and platform == "android":
                self.stop()

    def exit_application(self):
        try:
            self.set_android_key_capture(False)
            if is_e2iplayer_sref(getattr(self.video_backend, "current_sref", "")):
                active_ip = getattr(self.main_screen, "_active_stream_ip", "") or self.config_data.get("ip", "")
                notify_e2i_proxy_stop(self.config_data, ip_override=active_ip)
        except Exception:
            pass
        try:
            self.picon_manager.shutdown()
        except Exception:
            pass
        if platform == "android" and hasattr(self.video_backend, "finish_app"):
            self.video_backend.finish_app()
        else:
            self.video_backend.stop()
            self.stop()

    def _can_double_back_exit(self):
        cur = self.root.current
        if cur == "main":
            return (not self.main_screen.active_modal) and (not self.main_screen._lbtn_focus)
        if cur == "settings":
            return (
                (not self.settings_screen.active_modal)
                and (self.settings_screen.zone == "fields")
                and (not self.settings_screen._has_saved_ip())
            )
        return False

    def _route_key(self, nkey, codepoint="", key_id=None):
        if nkey == 27 and self._can_double_back_exit():
            now = time.monotonic()
            if now - self._last_back_ts <= 1.8:
                self.exit_application()
                return True
            self._last_back_ts = now
        else:
            self._last_back_ts = 0.0

        cur = self.root.current
        if cur == "settings":
            return self.settings_screen.handle_dpad(nkey, codepoint)
        if cur == "main":
            return self.main_screen.handle_dpad(nkey, key_id=key_id)
        if cur == "player":
            return self.player_screen.handle_dpad(nkey, key_id=key_id)
        if cur == "epg":
            return self.epg_screen.handle_dpad(nkey)
        return False

    def on_keyboard(self, window, key, scancode, codepoint, modifier):
        nkey = normalize_remote_key(key, scancode)
        if self._is_custom_key_capture_active():
            return self.settings_screen.active_modal.on_captured_key(kivy_key_to_key_id(nkey))
        return self._route_key(nkey, codepoint or "", key_id=kivy_key_to_key_id(nkey))

    def load_enigma_config(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("picon_dir") == "/usr/share/enigma/picons":
                    data["picon_dir"] = DEFAULT_PICON_DIR
                return data
            except Exception:
                pass
        return {}

    def _write_config_file(self):
        os.makedirs(self.user_data_dir, exist_ok=True)
        # Zapis przez plik tymczasowy: przerwanie w trakcie nie zostawia uciętej konfiguracji
        tmp_path = self.config_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.config_data, f)
        os.replace(tmp_path, self.config_path)

    def update_config_fields(self, **kwargs):
        self.config_data.update(kwargs)
        self._write_config_file()

    def save_config(self, ip, web_port, stream_port, picon_dir, pig_mode=None,
                    username="", password="", stream_auth=False, e2i_proxy_port=DEFAULT_E2I_PROXY_PORT,
                    backup_ip="", backup_web_port="80", backup_stream_port="8001",
                    backup_username="", backup_password="", backup_stream_auth=False,
                    remote_mode=None, custom_keymap=None):
        self.config_data.update({
            "ip": ip,
            "web_port": web_port,
            "stream_port": stream_port,
            "username": username,
            "password": password,
            "stream_auth": bool(stream_auth),
            "backup_ip": (backup_ip or "").strip(),
            "backup_web_port": (backup_web_port or "").strip() or "80",
            "backup_stream_port": (backup_stream_port or "").strip() or "8001",
            "backup_username": (backup_username or "").strip(),
            "backup_password": backup_password or "",
            "backup_stream_auth": bool(backup_stream_auth),
            "picon_dir": picon_dir,
            "e2i_proxy_port": str(e2i_proxy_port),
        })
        if pig_mode is not None:
            self.config_data["pig_mode"] = pig_mode
        elif "pig_mode" not in self.config_data:
            self.config_data["pig_mode"] = "follow"
        if remote_mode is not None:
            self.config_data["remote_mode"] = remote_mode
        elif "remote_mode" not in self.config_data:
            self.config_data["remote_mode"] = "android"
        if custom_keymap is not None:
            self.config_data["custom_keymap"] = normalize_custom_keymap(custom_keymap)
        elif "custom_keymap" not in self.config_data:
            self.config_data["custom_keymap"] = dict(DEFAULT_CUSTOM_KEYMAP_ANDROID)
        self._write_config_file()


if __name__ == "__main__":
    EnigmaTVApp().run()
