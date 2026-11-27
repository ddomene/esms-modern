"""Transfermarkt club squad fetcher, parser, and ESMS 5-9 attribute synthesizer."""

from __future__ import annotations

import asyncio
import ipaddress
import math
import re
import socket
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote_plus, urljoin, urlparse

import httpx

_ALLOWED_TM_DOMAINS = frozenset(
    {
        "transfermarkt.es",
        "transfermarkt.com",
        "transfermarkt.de",
        "transfermarkt.co.uk",
        "transfermarkt.fr",
        "transfermarkt.it",
        "transfermarkt.pt",
        "transfermarkt.nl",
        "transfermarkt.com.ar",
        "transfermarkt.com.br",
        "transfermarkt.mx",
        "transfermarkt.com.tr",
        "transfermarkt.tr",
        "transfermarkt.pl",
        "transfermarkt.at",
        "transfermarkt.ch",
        "transfermarkt.be",
        "transfermarkt.us",
        "transfermarkt.co.in",
        "transfermarkt.in",
        "transfermarkt.co.za",
        "transfermarkt.gr",
        "transfermarkt.ro",
        "transfermarkt.ru",
        "transfermarkt.world",
        "transfermarkt.technology",
    }
)
_MAX_TM_RESPONSE_BYTES = 5 * 1024 * 1024
_MAX_TM_REDIRECTS = 3
_VEREIN_RE = re.compile(r"/verein/(\d+)")
_WETTBEWERB_RE = re.compile(r"/wettbewerb/([A-Za-z0-9_-]+)")
_SEASON_RE = re.compile(r"/saison_id/(\d+)")
_SPIELER_RE = re.compile(r"/spieler/(\d+)")
_AGE_RE = re.compile(r"\((\d{2})\)")
_HEIGHT_RE = re.compile(r"(\d)[,.](\d{2})\s*m", re.I)
_CONTRACT_YEAR_RE = re.compile(r"(\d{4})\b")

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

_COUNTRY_TO_NAT: dict[str, str] = {
    "espana": "esp",
    "spain": "esp",
    "portugal": "por",
    "francia": "fra",
    "france": "fra",
    "italia": "ita",
    "italy": "ita",
    "alemania": "ger",
    "germany": "ger",
    "inglaterra": "eng",
    "england": "eng",
    "escocia": "sco",
    "scotland": "sco",
    "gales": "wal",
    "wales": "wal",
    "irlanda": "irl",
    "ireland": "irl",
    "irlanda del norte": "nir",
    "paises bajos": "ned",
    "netherlands": "ned",
    "holanda": "ned",
    "belgica": "bel",
    "belgium": "bel",
    "suiza": "sui",
    "switzerland": "sui",
    "austria": "aut",
    "dinamarca": "den",
    "denmark": "den",
    "suecia": "swe",
    "sweden": "swe",
    "noruega": "nor",
    "norway": "nor",
    "finlandia": "fin",
    "finland": "fin",
    "polonia": "pol",
    "poland": "pol",
    "ucrania": "ukr",
    "ukraine": "ukr",
    "rusia": "rus",
    "russia": "rus",
    "croacia": "cro",
    "croatia": "cro",
    "serbia": "srb",
    "bosnia y herzegovina": "bih",
    "eslovenia": "svn",
    "slovenia": "svn",
    "eslovaquia": "svk",
    "slovakia": "svk",
    "republica checa": "cze",
    "czech republic": "cze",
    "chequia": "cze",
    "hungria": "hun",
    "hungary": "hun",
    "rumania": "rou",
    "romania": "rou",
    "bulgaria": "bul",
    "grecia": "gre",
    "greece": "gre",
    "turquia": "tur",
    "turkey": "tur",
    "turkiye": "tur",
    "georgia": "geo",
    "brasil": "bra",
    "brazil": "bra",
    "argentina": "arg",
    "uruguay": "uru",
    "colombia": "col",
    "chile": "chi",
    "paraguay": "par",
    "peru": "per",
    "ecuador": "ecu",
    "venezuela": "ven",
    "bolivia": "bol",
    "mexico": "mex",
    "estados unidos": "usa",
    "united states": "usa",
    "canada": "can",
    "costa rica": "crc",
    "panama": "pan",
    "marruecos": "mar",
    "morocco": "mar",
    "argelia": "alg",
    "algeria": "alg",
    "tunez": "tun",
    "tunisia": "tun",
    "egipto": "egy",
    "egypt": "egy",
    "senegal": "sen",
    "mali": "mli",
    "nigeria": "nga",
    "ghana": "gha",
    "costa de marfil": "civ",
    "ivory coast": "civ",
    "cote d'ivoire": "civ",
    "camerun": "cmr",
    "cameroon": "cmr",
    "rd del congo": "cod",
    "dr congo": "cod",
    "guinea": "gui",
    "guinea ecuatorial": "gnq",
    "cabo verde": "cpv",
    "sudafrica": "rsa",
    "south africa": "rsa",
    "angola": "ang",
    "japon": "jpn",
    "japan": "jpn",
    "corea del sur": "kor",
    "south korea": "kor",
    "china": "chn",
    "australia": "aus",
    "nueva zelanda": "nzl",
    "new zealand": "nzl",
    "israel": "isr",
    "islandia": "isl",
    "iceland": "isl",
}

_POSITION_MAP: dict[str, str] = {
    "portero": "GK",
    "goalkeeper": "GK",
    "lateral izquierdo": "LI",
    "left-back": "LI",
    "left back": "LI",
    "carrilero izquierdo": "LI",
    "defensa central": "DF",
    "centre-back": "DF",
    "centre back": "DF",
    "center-back": "DF",
    "center back": "DF",
    "defensa": "DF",
    "defender": "DF",
    "lateral derecho": "LD",
    "right-back": "LD",
    "right back": "LD",
    "carrilero derecho": "LD",
    "pivote": "DM",
    "defensive midfield": "DM",
    "defensive midfielder": "DM",
    "mediocentro defensivo": "DM",
    "interior izquierdo": "MI",
    "left midfield": "MI",
    "left midfielder": "MI",
    "mediocentro": "MF",
    "central midfield": "MF",
    "central midfielder": "MF",
    "centrocampista": "MF",
    "midfielder": "MF",
    "midfield": "MF",
    "interior derecho": "MD",
    "right midfield": "MD",
    "right midfielder": "MD",
    "extremo izquierdo": "EI",
    "left winger": "EI",
    "mediocentro ofensivo": "AM",
    "mediapunta": "AM",
    "attacking midfield": "AM",
    "attacking midfielder": "AM",
    "extremo derecho": "ED",
    "right winger": "ED",
    "delantero centro": "FW",
    "centre-forward": "FW",
    "centre forward": "FW",
    "center-forward": "FW",
    "center forward": "FW",
    "segundo delantero": "FW",
    "second striker": "FW",
    "delantero": "FW",
    "striker": "FW",
    "forward": "FW",
    "attack": "FW",
}
_POSITION_ENTRIES: tuple[tuple[str, str], ...] = tuple(
    sorted(_POSITION_MAP.items(), key=lambda kv: len(kv[0]), reverse=True)
)


class TransfermarktError(ValueError):
    """Raised when a Transfermarkt URL is invalid or data cannot be fetched/parsed."""

    def __init__(self, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class TransfermarktUrlInfo:
    """Parsed components of a Transfermarkt club URL."""

    host: str
    slug: str
    club_id: str
    season_id: str | None
    kader_url: str
    stats_url: str
    canonical_url: str


@dataclass(slots=True)
class RawTransfermarktPlayer:
    """Extracted Transfermarkt player facts combining kader and leistungsdaten tables."""

    tm_player_id: str | None
    display_name: str
    age: int
    nationality_name: str
    position_tm: str
    position_esms: str
    height_cm: int | None
    foot: str | None
    contract_years_left: float
    market_value_eur: int
    market_value_display: str
    appearances: int = 0
    goals: int = 0
    assists: int = 0
    yellow_cards: int = 0
    second_yellows: int = 0
    red_cards: int = 0
    ppg: float = 0.0
    minutes_played: int = 0


@dataclass(frozen=True, slots=True)
class GeneratedPlayerPreview:
    """ESMS-ready player preview row with derived attributes (main skill in 5..9)."""

    name: str
    display_name: str
    age: int
    nat: str
    nationality_name: str
    position_tm: str
    position_esms: str
    st: int
    tk: int
    ps: int
    sh: int
    sm: int
    vel: int
    ag: int
    market_value_eur: int
    market_value_display: str
    appearances: int
    minutes_played: int
    goals: int
    assists: int
    yellow_cards: int
    red_cards: int
    height_cm: int | None
    foot: str | None
    quality_score: int


@dataclass(frozen=True, slots=True)
class TransfermarktSquadPreview:
    """Full parsed squad preview returned to the admin panel."""

    club_id: str
    club_name: str
    suggested_abbr: str
    source_url: str
    crest_url: str = ""
    stadium_name: str | None = None
    warnings: list[str] = field(default_factory=list)
    players: list[GeneratedPlayerPreview] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TransfermarktClubSearchResult:
    """Club match returned by Transfermarkt search for crest selection."""

    club_id: str
    club_name: str
    club_url: str
    crest_url: str
    country: str = ""


@dataclass(frozen=True, slots=True)
class TransfermarktCompetitionUrlInfo:
    """Parsed components of a Transfermarkt competition URL."""

    host: str
    slug: str
    competition_id: str
    season_id: str | None
    startseite_url: str
    canonical_url: str


@dataclass(frozen=True, slots=True)
class TransfermarktCompetitionClubSummary:
    """Club summary extracted from a Transfermarkt division/competition table."""

    club_id: str
    club_name: str
    suggested_abbr: str
    club_url: str
    crest_url: str
    squad_size: int
    avg_age: float
    market_value_eur: int
    market_value_display: str


@dataclass(frozen=True, slots=True)
class TransfermarktCompetitionPreview:
    """Parsed Transfermarkt division preview with selectable clubs."""

    competition_id: str
    competition_name: str
    suggested_slug: str
    season_label: str | None
    source_url: str
    crest_url: str = ""
    warnings: list[str] = field(default_factory=list)
    clubs: list[TransfermarktCompetitionClubSummary] = field(default_factory=list)


def build_transfermarkt_crest_url(
    source_url: str | None = None, club_id: str | None = None
) -> str | None:
    """Build Transfermarkt official club crest CDN URL from club_id or source_url."""
    cid = (club_id or "").strip()
    if not cid and source_url:
        m = _VEREIN_RE.search(source_url)
        if m:
            cid = m.group(1)
    if cid and cid.isdigit():
        return f"https://tmssl.akamaized.net/images/wappen/head/{cid}.png"
    return None


def build_transfermarkt_competition_crest_url(competition_id: str | None = None) -> str | None:
    """Build Transfermarkt official competition logo CDN URL from competition_id."""
    cid = (competition_id or "").strip().lower()
    if cid and re.match(r"^[a-z0-9_-]+$", cid):
        return f"https://tmssl.akamaized.net/images/logo/header/{cid}.png"
    return None


class _HtmlNode:
    """Minimal DOM node for resilient stdlib HTML table parsing."""

    __slots__ = ("tag", "attrs", "children", "text_parts")

    def __init__(self, tag: str, attrs: list[tuple[str, str | None]] | None = None) -> None:
        self.tag = tag
        self.attrs: dict[str, str] = {k: (v or "") for k, v in (attrs or [])}
        self.children: list[_HtmlNode] = []
        self.text_parts: list[str] = []

    def text(self) -> str:
        parts = list(self.text_parts)
        for child in self.children:
            parts.append(child.text())
        return " ".join(" ".join(parts).split())

    def find_all(self, tag: str | None = None, cls: str | None = None) -> list[_HtmlNode]:
        matches: list[_HtmlNode] = []
        for child in self.children:
            classes = child.attrs.get("class", "").split()
            if (tag is None or child.tag == tag) and (cls is None or cls in classes):
                matches.append(child)
            matches.extend(child.find_all(tag, cls))
        return matches

    def find_first(self, tag: str | None = None, cls: str | None = None) -> _HtmlNode | None:
        for child in self.children:
            classes = child.attrs.get("class", "").split()
            if (tag is None or child.tag == tag) and (cls is None or cls in classes):
                return child
            nested = child.find_first(tag, cls)
            if nested is not None:
                return nested
        return None


class _HtmlTreeBuilder(HTMLParser):
    """HTML5-tolerant DOM builder using Python stdlib only."""

    _VOID_TAGS = frozenset(
        {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = _HtmlNode("root")
        self.stack: list[_HtmlNode] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = _HtmlNode(tag.lower(), attrs)
        self.stack[-1].children.append(node)
        if node.tag not in self._VOID_TAGS:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        target = tag.lower()
        for idx in range(len(self.stack) - 1, 0, -1):
            if self.stack[idx].tag == target:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        stripped = data.strip()
        if stripped:
            self.stack[-1].text_parts.append(stripped)


def _parse_html_tree(html: str) -> _HtmlNode:
    builder = _HtmlTreeBuilder()
    builder.feed(html)
    builder.close()
    return builder.root


def _strip_accents(value: str) -> str:
    nfkd = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _clamp(val: float, low: float, high: float) -> float:
    return min(high, max(low, val))


def _clamp_int(val: float, low: int, high: int) -> int:
    return max(low, min(high, int(round(val))))


def _is_allowed_tm_host(host: str) -> bool:
    """Return True only if host belongs to an official Transfermarkt domain."""
    norm = host.strip().lower().rstrip(".")
    if not norm:
        return False
    if norm in _ALLOWED_TM_DOMAINS:
        return True
    for domain in _ALLOWED_TM_DOMAINS:
        if norm == f"www.{domain}" or norm == f"tmapi-alpha.{domain}":
            return True
    return False


def _assert_public_resolved_host(host: str) -> None:
    """Resolve hostname and reject loopback, private, link-local, or reserved IP addresses."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise TransfermarktError(
            f"No se pudo resolver el dominio '{host}'.",
            status_code=502,
        ) from exc
    if not infos:
        raise TransfermarktError(
            f"El dominio '{host}' no devolvió direcciones IP válidas.",
            status_code=502,
        )
    for info in infos:
        raw_ip = info[4][0]
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError as exc:
            raise TransfermarktError(
                f"Dirección IP inválida resuelta para '{host}'.",
                status_code=422,
            ) from exc
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise TransfermarktError(
                "Acceso bloqueado por seguridad (SSRF guard): el dominio resuelve a una IP no pública.",
                status_code=422,
            )


def _sanitize_tm_slug(raw_slug: str, default: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw_slug.strip()).strip("-")
    if not cleaned or cleaned in (".", ".."):
        return default
    return cleaned[:80]


async def _safe_tm_get(
    http: httpx.AsyncClient,
    url: str,
    *,
    validate_dns: bool = True,
) -> httpx.Response:
    """Perform an SSRF-safe GET request to Transfermarkt with manual redirect & size validation."""
    current_url = url
    is_real_httpx = type(http).__module__.startswith("httpx")
    for _ in range(_MAX_TM_REDIRECTS + 1):
        host, _path, _segments, _season = _validate_tm_url(current_url)
        if validate_dns and is_real_httpx:
            await asyncio.to_thread(_assert_public_resolved_host, host)
        res = await http.get(current_url)
        if res.status_code in (301, 302, 303, 307, 308):
            loc = res.headers.get("location")
            if not loc:
                break
            current_url = urljoin(current_url, loc)
            continue
        raw_content = getattr(res, "content", b"") or b""
        if len(raw_content) > _MAX_TM_RESPONSE_BYTES:
            raise TransfermarktError(
                "La respuesta de Transfermarkt excede el tamaño máximo permitido (5 MB).",
                status_code=502,
            )
        return res
    raise TransfermarktError(
        "Demasiadas redirecciones al consultar Transfermarkt.",
        status_code=502,
    )


def _validate_tm_url(raw_url: str) -> tuple[str, str, list[str], str | None]:
    """Validate Transfermarkt scheme/host (SSRF guard) and return (host, path, segments, season_id)."""
    cleaned = raw_url.strip()
    if not cleaned:
        raise TransfermarktError("Introduce una URL de Transfermarkt.", status_code=422)
    if "://" not in cleaned:
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in ("http", "https")
        or parsed.username is not None
        or parsed.password is not None
        or parsed.port not in (None, 80, 443)
        or not _is_allowed_tm_host(host)
    ):
        raise TransfermarktError(
            "La URL debe pertenecer a un dominio oficial de Transfermarkt (ej. transfermarkt.es o transfermarkt.com).",
            status_code=422,
        )
    segments = [seg for seg in parsed.path.split("/") if seg]
    m_season = _SEASON_RE.search(parsed.path)
    season_id = m_season.group(1) if m_season else None
    return host, parsed.path, segments, season_id


def parse_transfermarkt_club_url(raw_url: str) -> TransfermarktUrlInfo:
    """Validate and normalize a Transfermarkt club URL into kader/stats endpoints."""
    host, path, segments, season_id = _validate_tm_url(raw_url)

    m_verein = _VEREIN_RE.search(path)
    if not m_verein:
        raise TransfermarktError(
            "La URL de Transfermarkt debe apuntar a un club e incluir '/verein/<id>'.",
            status_code=422,
        )
    club_id = m_verein.group(1)

    slug = "club"
    if segments and segments[0] not in ("startseite", "kader", "leistungsdaten", "verein"):
        slug = _sanitize_tm_slug(segments[0], "club")

    season_suffix = f"/saison_id/{season_id}" if season_id else ""

    kader_url = f"https://{host}/{slug}/kader/verein/{club_id}/plus/1{season_suffix}"
    stats_url = f"https://{host}/{slug}/leistungsdaten/verein/{club_id}/plus/1{season_suffix}"
    canonical_url = f"https://{host}/{slug}/startseite/verein/{club_id}{season_suffix}"
    return TransfermarktUrlInfo(
        host=host,
        slug=slug,
        club_id=club_id,
        season_id=season_id,
        kader_url=kader_url,
        stats_url=stats_url,
        canonical_url=canonical_url,
    )


def parse_transfermarkt_competition_url(raw_url: str) -> TransfermarktCompetitionUrlInfo:
    """Validate and normalize a Transfermarkt competition/division URL (/wettbewerb/<id>)."""
    host, path, segments, season_id = _validate_tm_url(raw_url)

    m_comp = _WETTBEWERB_RE.search(path)
    if not m_comp:
        raise TransfermarktError(
            "La URL debe apuntar a una competición/división de Transfermarkt e incluir '/wettbewerb/<id>' (ej. .../laliga/startseite/wettbewerb/ES1).",
            status_code=422,
        )
    competition_id = m_comp.group(1)

    slug = "competicion"
    if segments and segments[0] not in ("startseite", "tabelle", "gesamtspielplan", "wettbewerb"):
        slug = _sanitize_tm_slug(segments[0], "competicion")

    season_suffix = f"/saison_id/{season_id}" if season_id else ""
    startseite_url = (
        f"https://{host}/{slug}/startseite/wettbewerb/{competition_id}{season_suffix}"
    )
    return TransfermarktCompetitionUrlInfo(
        host=host,
        slug=slug,
        competition_id=competition_id,
        season_id=season_id,
        startseite_url=startseite_url,
        canonical_url=startseite_url,
    )


def country_to_nat_code(country_name: str) -> str:
    """Map Spanish/English country name to 3-letter ESMS nationality code."""
    normalized = _strip_accents(country_name).lower().strip()
    if not normalized:
        return "esp"
    if normalized in _COUNTRY_TO_NAT:
        return _COUNTRY_TO_NAT[normalized]
    letters_only = re.sub(r"[^a-z]", "", normalized)
    return (letters_only[:3] or "int").ljust(3, "x")


def map_tm_position(position_text: str) -> str:
    """Map Transfermarkt Spanish/English position label to one of the 12 ESMS positions."""
    norm = _strip_accents(position_text).lower().strip()
    if norm in _POSITION_MAP:
        return _POSITION_MAP[norm]
    for key, esms_pos in _POSITION_ENTRIES:
        if key in norm:
            return esms_pos
    return "MF"


def parse_market_value_eur(raw: str) -> int:
    """Parse Transfermarkt market value strings such as '3,00 M€', '1.502,50 M€' or '800 mil €' into EUR."""
    txt = _strip_accents(raw).lower().strip()
    if not txt or txt == "-":
        return 0
    m = re.search(r"(\d+(?:[.,]\d{3})*(?:[.,]\d+)?)", txt)
    if not m:
        return 0
    num_str = m.group(1)

    has_billion_unit = bool(
        "mil mill" in txt
        or "mill. m" in txt
        or "mrd" in txt
        or "bn" in txt
        or re.search(r"\bmm\b", txt)
    )
    has_million_unit = bool(
        not has_billion_unit
        and (
            "mill" in txt
            or "m€" in txt
            or re.search(r"\d\s*m\b", txt)
            or re.search(r"\d[.,]\d+\s*m\b", txt)
        )
    )
    has_thousand_unit = bool(
        not has_billion_unit
        and not has_million_unit
        and (
            "mil" in txt
            or re.search(r"(?:\b|\d)k\b", txt)
            or re.search(r"\b(?:th|tsd)\.?\b", txt)
        )
    )
    has_unit = has_billion_unit or has_million_unit or has_thousand_unit

    if "." in num_str and "," in num_str:
        if num_str.rfind(",") > num_str.rfind("."):
            num_str = num_str.replace(".", "").replace(",", ".")
        else:
            num_str = num_str.replace(",", "")
    elif "," in num_str:
        if num_str.count(",") > 1 or (not has_unit and re.search(r"^\d{1,3},\d{3}$", num_str)):
            num_str = num_str.replace(",", "")
        else:
            num_str = num_str.replace(",", ".")
    elif "." in num_str:
        if num_str.count(".") > 1 or (not has_unit and re.search(r"^\d{1,3}\.\d{3}$", num_str)):
            num_str = num_str.replace(".", "")

    try:
        num = float(num_str)
    except ValueError:
        return 0

    if has_billion_unit:
        return int(round(num * 1_000_000_000))
    if has_million_unit:
        return int(round(num * 1_000_000))
    if has_thousand_unit:
        return int(round(num * 1_000))
    return int(round(num))


def format_esms_player_name(display_name: str, used_names: set[str]) -> str:
    """Convert player name to whitespace-free ESMS roster token (<= 64 chars, unique)."""
    trans = str.maketrans({"đ": "d", "Đ": "D", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "ß": "ss"})
    normalized = display_name.strip().translate(trans)
    # Transliterate non-Latin-1 characters (e.g. Slavic ž, ć, š) while preserving Spanish accents
    chars: list[str] = []
    for ch in normalized:
        if ord(ch) <= 255:
            chars.append(ch)
        else:
            decomposed = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
            chars.append(decomposed)
    cleaned = re.sub(r"\s+", "_", "".join(chars))
    cleaned = re.sub(r"[^0-9A-Za-zÀ-ÿ_.-]", "", cleaned).strip("_")
    if not cleaned:
        cleaned = "Jugador"
    base = cleaned[:60]
    candidate = base
    suffix = 2
    while candidate.casefold() in used_names:
        tail = f"_{suffix}"
        candidate = f"{base[: 64 - len(tail)]}{tail}"
        suffix += 1
    used_names.add(candidate.casefold())
    return candidate


def _suggest_abbr(club_name: str, slug: str) -> str:
    tokens = [
        t
        for t in re.split(r"[\s-]+", _strip_accents(club_name).upper())
        if t and t not in {"CF", "FC", "CD", "UD", "SD", "AD", "CA", "RC", "DE", "DEL", "LA", "EL", "SAD"}
    ]
    if len(tokens) >= 3:
        abbr = "".join(t[0] for t in tokens[:3])
    elif len(tokens) == 2:
        abbr = (tokens[0][:2] + tokens[1][0])[:3]
    elif tokens:
        abbr = tokens[0][:3]
    else:
        letters = re.sub(r"[^A-Z]", "", _strip_accents(slug).upper())
        abbr = (letters[:3] or "CLB").ljust(3, "X")
    return abbr[:8] if len(abbr) >= 2 else (abbr + "FC")[:3]


def _parse_int_stat(raw: str) -> int:
    digits = re.sub(r"[^\d]", "", raw)
    return int(digits) if digits else 0


def _parse_float_stat(raw: str) -> float:
    cleaned = raw.strip().replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def _parse_age(raw: str) -> int:
    m = _AGE_RE.search(raw)
    if m:
        return _clamp_int(int(m.group(1)), 15, 50)
    digits = re.search(r"\b(\d{2})\b", raw)
    if digits:
        return _clamp_int(int(digits.group(1)), 15, 50)
    return 24


def _parse_height_cm(raw: str) -> int | None:
    m = _HEIGHT_RE.search(raw)
    if not m:
        return None
    return int(m.group(1)) * 100 + int(m.group(2))


def _parse_contract_years_left(raw: str, current_year: int) -> float:
    years = _CONTRACT_YEAR_RE.findall(raw)
    if not years:
        return 1.5
    end_year = int(years[-1])
    return _clamp(float(end_year - current_year), 0.0, 6.0)


def extract_club_name_from_html(html: str, fallback_slug: str) -> str:
    """Extract readable club name from page title or heading."""
    root = _parse_html_tree(html)
    h1s = root.find_all("h1")
    for h1 in h1s:
        txt = h1.text()
        if txt:
            return txt
    titles = root.find_all("title")
    if titles:
        raw_title = titles[0].text()
        head = raw_title.split(" - ", 1)[0].strip()
        if head:
            return head
    return fallback_slug.replace("-", " ").title()


def extract_stadium_name_from_html(html: str) -> str | None:
    """Extract home stadium name from Transfermarkt club/squad HTML when present."""
    root = _parse_html_tree(html)
    for a in root.find_all("a"):
        href = a.attrs.get("href", "")
        if "/stadion/verein/" in href.lower():
            txt = " ".join(a.text().split()).strip()
            if txt and len(txt) >= 2:
                return txt[:120]

    labels = ("estadio:", "stadium:", "stadion:", "stadio:", "stade:", "estádio:")
    for node in root.find_all("li", "data-header__label"):
        full_txt = " ".join(node.text().split()).strip()
        low = full_txt.lower()
        for lbl in labels:
            if lbl in low:
                content_spans = node.find_all("span", "data-header__content")
                candidate = (
                    " ".join(content_spans[0].text().split()).strip()
                    if content_spans
                    else full_txt.split(":", 1)[-1].strip()
                )
                candidate = re.sub(
                    r"\s+\d[\d.,]*\s*(?:asientos|seats|plazas|espectadores|zuschauer)\b.*$",
                    "",
                    candidate,
                    flags=re.I,
                ).strip()
                if candidate and len(candidate) >= 2:
                    return candidate[:120]
    return None


def parse_kader_html(html: str, current_year: int | None = None) -> list[RawTransfermarktPlayer]:
    """Parse Transfermarkt detailed squad HTML ('/kader/verein/<id>/plus/1')."""
    year_now = current_year or datetime.now(UTC).year
    root = _parse_html_tree(html)
    tables = root.find_all("table", "items")
    if not tables:
        return []

    tbodies = [c for c in tables[0].children if c.tag == "tbody"]
    if not tbodies:
        return []

    players: list[RawTransfermarktPlayer] = []
    for row in tbodies[0].children:
        if row.tag != "tr":
            continue
        tds = [c for c in row.children if c.tag == "td"]
        if len(tds) < 4:
            continue

        player_cell = next((td for td in tds if "posrela" in td.attrs.get("class", "").split()), tds[1])
        links = player_cell.find_all("a")
        player_link = next((a for a in links if "/spieler/" in a.attrs.get("href", "")), None)
        if player_link is None:
            continue

        display_name = player_link.text()
        if not display_name:
            continue

        href = player_link.attrs.get("href", "")
        m_id = _SPIELER_RE.search(href)
        tm_player_id = m_id.group(1) if m_id else None

        inline_tds = player_cell.find_all("td")
        position_tm = inline_tds[-1].text() if inline_tds else ""
        if not position_tm:
            position_tm = tds[0].attrs.get("title", "")
        position_esms = map_tm_position(position_tm)

        age = _parse_age(tds[2].text() if len(tds) > 2 else "")

        nat_imgs = tds[3].find_all("img") if len(tds) > 3 else []
        nationality_name = ""
        if nat_imgs:
            nationality_name = (
                nat_imgs[0].attrs.get("title") or nat_imgs[0].attrs.get("alt") or ""
            ).strip()

        height_cm = _parse_height_cm(tds[4].text()) if len(tds) > 4 else None
        foot_raw = tds[5].text().strip() if len(tds) > 5 else ""
        foot = foot_raw if foot_raw and foot_raw != "-" else None

        contract_raw = tds[8].text() if len(tds) > 8 else ""
        contract_years_left = _parse_contract_years_left(contract_raw, year_now)

        mv_cell = next(
            (td for td in tds if "hauptlink" in td.attrs.get("class", "").split()),
            tds[-1],
        )
        mv_display = mv_cell.text() or "-"
        mv_eur = parse_market_value_eur(mv_display)

        players.append(
            RawTransfermarktPlayer(
                tm_player_id=tm_player_id,
                display_name=display_name,
                age=age,
                nationality_name=nationality_name,
                position_tm=position_tm or position_esms,
                position_esms=position_esms,
                height_cm=height_cm,
                foot=foot,
                contract_years_left=contract_years_left,
                market_value_eur=mv_eur,
                market_value_display=mv_display,
            )
        )

    return players


def parse_leistungsdaten_html(html: str) -> dict[str, dict[str, Any]]:
    """Parse Transfermarkt squad performance table ('/leistungsdaten/verein/<id>/plus/1')."""
    root = _parse_html_tree(html)
    tables = root.find_all("table", "items")
    if not tables:
        return {}
    tbodies = [c for c in tables[0].children if c.tag == "tbody"]
    if not tbodies:
        return {}

    stats_by_key: dict[str, dict[str, Any]] = {}
    for row in tbodies[0].children:
        if row.tag != "tr":
            continue
        tds = [c for c in row.children if c.tag == "td"]
        if len(tds) < 10:
            continue

        links = tds[1].find_all("a")
        player_link = next((a for a in links if "/spieler/" in a.attrs.get("href", "")), None)
        if player_link is None:
            continue

        href = player_link.attrs.get("href", "")
        m_id = _SPIELER_RE.search(href)
        tm_id = m_id.group(1) if m_id else None
        name_key = _strip_accents(player_link.text()).casefold()

        # In detailed performance view (/plus/1):
        # [4]=Convocado, [5]=Alineaciones, [6]=Goles, [7]=Asistencias,
        # [8]=Amarillas, [9]=2ª Amarilla, [10]=Rojas, [-2]=PPP, [-1]=Minutos
        appearances = _parse_int_stat(tds[5].text()) if len(tds) > 5 else 0
        goals = _parse_int_stat(tds[6].text()) if len(tds) > 6 else 0
        assists = _parse_int_stat(tds[7].text()) if len(tds) > 7 else 0
        yellows = _parse_int_stat(tds[8].text()) if len(tds) > 8 else 0
        second_yellows = _parse_int_stat(tds[9].text()) if len(tds) > 9 else 0
        reds = _parse_int_stat(tds[10].text()) if len(tds) > 10 else 0
        ppg = _parse_float_stat(tds[-2].text()) if len(tds) >= 14 else 0.0
        minutes_played = _parse_int_stat(tds[-1].text())

        entry = {
            "appearances": appearances,
            "goals": goals,
            "assists": assists,
            "yellow_cards": yellows,
            "second_yellows": second_yellows,
            "red_cards": reds,
            "ppg": ppg,
            "minutes_played": minutes_played,
        }
        if tm_id:
            stats_by_key[f"id:{tm_id}"] = entry
        if name_key:
            stats_by_key[f"name:{name_key}"] = entry

    return stats_by_key


def _age_prime_score(age: int) -> float:
    if 24 <= age <= 28:
        return 0.88
    if 21 <= age <= 23:
        return 0.78
    if 29 <= age <= 31:
        return 0.72
    if 18 <= age <= 20:
        return 0.60
    if 32 <= age <= 34:
        return 0.50
    if age < 18:
        return 0.45
    return 0.35


def _assign_skills_from_metrics(
    p: RawTransfermarktPlayer,
    quality: float,
    max_minutes: int,
) -> tuple[int, int, int, int, int, int, int]:
    """Compute (st, tk, ps, sh, sm, vel, ag) with main skill in [5, 9] and fitting secondaries."""
    main = _clamp_int(5.0 + 4.2 * quality, 5, 9)
    pos = p.position_esms

    foot_norm = _strip_accents(p.foot or "").lower()
    ambidextrous_bonus = 1 if ("ambid" in foot_norm or "both" in foot_norm) else 0

    mins = max(1, p.minutes_played)
    goal_rate = (p.goals * 90.0) / mins if p.minutes_played >= 180 else 0.0
    assist_rate = (p.assists * 90.0) / mins if p.minutes_played >= 180 else 0.0
    goal_bonus = 1 if goal_rate >= 0.30 else 0
    assist_bonus = 1 if assist_rate >= 0.22 else 0

    if pos == "GK":
        st = main
        tk = _clamp_int(main * 0.26, 1, 3)
        ps = _clamp_int(main * 0.36 + ambidextrous_bonus, 1, 4)
        sh = 1
    elif pos == "DF":
        st = 1
        tk = main
        ps = _clamp_int(main * 0.55 + ambidextrous_bonus, 2, max(2, main - 1))
        sh = _clamp_int(main * 0.30 + goal_bonus, 1, 4)
    elif pos in ("LI", "LD"):
        st = 1
        tk = main
        ps = _clamp_int(main * 0.72 + ambidextrous_bonus + assist_bonus, 3, max(3, main - 1))
        sh = _clamp_int(main * 0.40 + goal_bonus, 2, 5)
    elif pos == "DM":
        st = 1
        ps = main
        tk = _clamp_int(main * 0.84 + ambidextrous_bonus + assist_bonus, 4, main)
        sh = _clamp_int(main * 0.45 + goal_bonus, 2, 5)
    elif pos in ("MI", "MD"):
        st = 1
        ps = main
        tk = _clamp_int(main * 0.65, 3, max(3, main - 1))
        sh = _clamp_int(main * 0.55 + goal_bonus, 2, max(2, main - 1))
    elif pos == "MF":
        st = 1
        ps = main
        tk = _clamp_int(main * 0.65, 2, max(2, main - 1))
        sh = _clamp_int(main * 0.55 + goal_bonus, 2, max(2, main - 1))
    elif pos in ("EI", "ED"):
        st = 1
        ps = main
        sh = _clamp_int(main * 0.88 + goal_bonus, 4, main)
        tk = _clamp_int(main * 0.34, 1, 4)
    elif pos == "AM":
        st = 1
        ps = main
        sh = _clamp_int(main * 0.88 + goal_bonus, 4, main)
        tk = _clamp_int(main * 0.35, 1, 4)
    else:  # FW
        st = 1
        sh = main
        ps = _clamp_int(main * 0.60 + assist_bonus, 2, max(2, main - 1))
        tk = _clamp_int(main * 0.25, 1, 3)

    # Stamina (Sm): position baseline + proven match minutes + age curve
    sm_base_map = {
        "GK": 52,
        "DF": 62,
        "LI": 70,
        "LD": 70,
        "DM": 72,
        "MI": 71,
        "MF": 71,
        "MD": 71,
        "EI": 66,
        "AM": 64,
        "ED": 66,
        "FW": 62,
    }
    min_share = (p.minutes_played / max(1, max_minutes)) if max_minutes > 0 else 0.45
    age_sm = 4 if 21 <= p.age <= 27 else (1 if 28 <= p.age <= 30 else (-4 if p.age >= 34 else 0))
    sm = _clamp_int(sm_base_map[pos] + 10.0 * min_share + age_sm, 45, 85)

    # Velocity (Vel): position baseline + age + stature + quality
    vel_base_map = {
        "GK": 9,
        "DF": 12,
        "DM": 13,
        "MF": 14,
        "AM": 14,
        "FW": 15,
        "LI": 16,
        "LD": 16,
        "MI": 16,
        "MD": 16,
        "EI": 17,
        "ED": 17,
    }
    if p.age <= 22:
        age_vel = 2
    elif p.age <= 26:
        age_vel = 1
    elif p.age <= 29:
        age_vel = 0
    elif p.age <= 32:
        age_vel = -1
    else:
        age_vel = -2

    height_vel = 0
    if pos != "GK" and p.height_cm is not None:
        if p.height_cm <= 176:
            height_vel = 1
        elif p.height_cm >= 190:
            height_vel = -1

    qual_vel = 1 if quality >= 0.72 else (-1 if quality < 0.20 else 0)
    vel_max = 13 if pos == "GK" else 19
    vel = _clamp_int(vel_base_map[pos] + age_vel + height_vel + qual_vel, 7, vel_max)

    # Aggression (Ag): position baseline + card discipline per 90 mins
    ag_base_map = {
        "GK": 18,
        "AM": 23,
        "EI": 23,
        "ED": 23,
        "FW": 26,
        "MI": 26,
        "MD": 26,
        "MF": 27,
        "LI": 29,
        "LD": 29,
        "DF": 31,
        "DM": 33,
    }
    card_units = p.yellow_cards + 2 * p.second_yellows + 3 * p.red_cards
    cards_per_90 = (card_units * 90.0 / p.minutes_played) if p.minutes_played >= 180 else (card_units * 0.25)
    ag = _clamp_int(ag_base_map[pos] + min(10.0, cards_per_90 * 12.0), 15, 45)

    return st, tk, ps, sh, sm, vel, ag


def synthesize_esms_squad(
    raw_players: list[RawTransfermarktPlayer],
) -> list[GeneratedPlayerPreview]:
    """Score squad players across multiple Transfermarkt metrics and compute ESMS 5-9 stats."""
    if not raw_players:
        return []

    max_minutes = max((p.minutes_played for p in raw_players), default=0)
    max_apps = max((p.appearances for p in raw_players), default=0)
    has_season_stats = max_minutes > 0 or max_apps > 0

    # Rank players by market value for squad-relative percentile
    from bisect import bisect_left

    sorted_vals = sorted(p.market_value_eur for p in raw_players)
    n = len(sorted_vals)

    used_names: set[str] = set()
    generated: list[GeneratedPlayerPreview] = []

    for p in raw_players:
        if p.market_value_eur > 0:
            log_mv = math.log10(max(75_000, p.market_value_eur))
            # Map log10(75k)=4.875 .. log10(50M)=7.699 -> [0, 1]
            mv_global = _clamp((log_mv - 4.875) / (7.699 - 4.875), 0.0, 1.0)
            rank_idx = bisect_left(sorted_vals, p.market_value_eur)
            mv_rel = rank_idx / max(1, n - 1)
        else:
            mv_global = 0.08
            mv_rel = 0.05

        if has_season_stats:
            min_ratio = _clamp(p.minutes_played / max(1, max_minutes), 0.0, 1.0)
            app_ratio = _clamp(p.appearances / max(1, max_apps), 0.0, 1.0)
            playtime_score = 0.65 * min_ratio + 0.35 * app_ratio

            ppg_score = _clamp(p.ppg / 3.0, 0.0, 1.0) if p.appearances >= 2 else 0.35
            if p.minutes_played >= 180 and p.position_esms in ("FW", "AM", "EI", "ED", "MI", "MD", "MF"):
                contrib_90 = ((p.goals * 1.2 + p.assists * 0.9) * 90.0) / p.minutes_played
                contrib_score = _clamp(contrib_90 / 0.70, 0.0, 1.0)
                impact_score = 0.45 * ppg_score + 0.55 * contrib_score
            else:
                impact_score = 0.60 * ppg_score + 0.40 * min_ratio
        else:
            playtime_score = 0.55 * mv_global + 0.45 * mv_rel
            impact_score = playtime_score

        contract_score = _clamp(p.contract_years_left / 5.0, 0.0, 1.0)
        age_contract_score = 0.65 * _age_prime_score(p.age) + 0.35 * contract_score

        quality = _clamp(
            0.44 * mv_global
            + 0.22 * mv_rel
            + 0.16 * playtime_score
            + 0.10 * impact_score
            + 0.08 * age_contract_score,
            0.0,
            1.0,
        )

        st, tk, ps, sh, sm, vel, ag = _assign_skills_from_metrics(p, quality, max_minutes)
        esms_name = format_esms_player_name(p.display_name, used_names)
        nat = country_to_nat_code(p.nationality_name)

        generated.append(
            GeneratedPlayerPreview(
                name=esms_name,
                display_name=p.display_name,
                age=p.age,
                nat=nat,
                nationality_name=p.nationality_name or "Desconocida",
                position_tm=p.position_tm,
                position_esms=p.position_esms,
                st=st,
                tk=tk,
                ps=ps,
                sh=sh,
                sm=sm,
                vel=vel,
                ag=ag,
                market_value_eur=p.market_value_eur,
                market_value_display=p.market_value_display,
                appearances=p.appearances,
                minutes_played=p.minutes_played,
                goals=p.goals,
                assists=p.assists,
                yellow_cards=p.yellow_cards,
                red_cards=p.red_cards + p.second_yellows,
                height_cm=p.height_cm,
                foot=p.foot,
                quality_score=int(round(quality * 100)),
            )
        )

    generated.sort(
        key=lambda gp: build_roster_sort_key(
            position_esms=gp.position_esms,
            st=gp.st,
            tk=gp.tk,
            ps=gp.ps,
            sh=gp.sh,
            name=gp.name,
        )
    )
    return generated


POSITION_ROSTER_ORDER: dict[str, int] = {
    "GK": 0,
    "LI": 1,
    "DF": 2,
    "LD": 3,
    "DM": 4,
    "MI": 5,
    "MF": 6,
    "MD": 7,
    "EI": 8,
    "AM": 9,
    "ED": 10,
    "FW": 11,
}


def infer_player_position_esms(
    *,
    name: str,
    st: int,
    tk: int,
    ps: int,
    sh: int,
    meta: dict[str, object] | None = None,
) -> str:
    """Resolve or infer a player's 12-position ESMS code (GK..FW)."""
    if isinstance(meta, dict):
        pos = str(meta.get("position_esms") or "").strip().upper()
        if pos in POSITION_ROSTER_ORDER:
            return pos

    tokens = [tok for tok in name.upper().split("_") if tok]
    has_coded_suffix = any(any(ch.isdigit() for ch in tok) for tok in tokens)
    if has_coded_suffix:
        for token in tokens:
            if token in POSITION_ROSTER_ORDER:
                return token
            stripped_digits = token.rstrip("0123456789")
            if stripped_digits in POSITION_ROSTER_ORDER and stripped_digits != token:
                return stripped_digits

    if st >= max(tk, ps, sh) and st >= 5:
        return "GK"
    if tk > ps and tk >= sh:
        return "DF"
    if sh > ps and sh > tk:
        return "FW"
    if ps >= tk and ps >= sh:
        if tk > sh and tk >= ps - 1:
            return "DM"
        if sh > tk and sh >= ps - 1:
            return "AM"
        return "MF"
    if sh >= max(tk, ps):
        return "FW"
    if tk >= ps:
        return "DF"
    return "MF"


def build_roster_sort_key(
    *,
    position_esms: str,
    st: int,
    tk: int,
    ps: int,
    sh: int,
    st_ab: int = 300,
    tk_ab: int = 300,
    ps_ab: int = 300,
    sh_ab: int = 300,
    name: str = "",
) -> tuple[int, int, int, int, int, int, int, int, int, str]:
    """Return the exact 12-position + ascending skill/experience sort key."""
    pos = position_esms.strip().upper()
    pos_idx = POSITION_ROSTER_ORDER.get(pos, 6)

    if pos == "GK":
        skills = (st, ps, tk, sh)
        exp = (st_ab, ps_ab, tk_ab, sh_ab)
    elif pos in ("LI", "DF", "LD"):
        skills = (tk, ps, sh, st)
        exp = (tk_ab, ps_ab, sh_ab, st_ab)
    elif pos in ("DM", "MI", "MF", "MD"):
        skills = (ps, tk, sh, st)
        exp = (ps_ab, tk_ab, sh_ab, st_ab)
    elif pos in ("EI", "AM", "ED"):
        skills = (ps, sh, tk, st)
        exp = (ps_ab, sh_ab, tk_ab, st_ab)
    else:  # FW
        skills = (sh, ps, tk, st)
        exp = (sh_ab, ps_ab, tk_ab, st_ab)

    return (
        pos_idx,
        skills[0],
        skills[1],
        skills[2],
        skills[3],
        exp[0],
        exp[1],
        exp[2],
        exp[3],
        name.casefold(),
    )


def _dedupe_abbr(base_abbr: str, used_abbrs: set[str]) -> str:
    """Normalize a club abbreviation to ASCII A-Z0-9 (2..8 chars) and ensure uniqueness."""
    clean = re.sub(r"[^A-Z0-9]", "", _strip_accents(base_abbr).upper())[:8]
    if len(clean) < 2:
        clean = (clean + "FC")[:3]
    candidate = clean
    suffix = 2
    while candidate in used_abbrs:
        tail = str(suffix)
        candidate = f"{clean[: max(1, 8 - len(tail))]}{tail}"
        suffix += 1
    used_abbrs.add(candidate)
    return candidate


def _slugify(value: str) -> str:
    ascii_text = _strip_accents(value).lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")


def extract_competition_name_from_html(html: str, fallback_slug: str) -> str:
    """Extract readable competition name from competition overview HTML."""
    root = _parse_html_tree(html)
    for h1 in root.find_all("h1"):
        txt = re.sub(r"\s+", " ", h1.text()).strip()
        if txt:
            return txt
    for title in root.find_all("title"):
        txt = title.text().split("|")[0].split("-")[0].strip()
        if txt:
            return txt
    return fallback_slug.replace("-", " ").title()


def _extract_table_club_summaries(
    table: _HtmlNode,
    *,
    host: str,
    season_id: str | None,
    strict_startseite: bool,
    seen_ids: set[str],
    used_abbrs: set[str],
) -> list[TransfermarktCompetitionClubSummary]:
    """Extract club rows from one Transfermarkt competition table."""
    clubs: list[TransfermarktCompetitionClubSummary] = []
    tbodies = [c for c in table.children if c.tag == "tbody"]
    rows = (
        [tr for tbody in tbodies for tr in tbody.children if tr.tag == "tr"]
        if tbodies
        else table.find_all("tr")
    )

    for tr in rows:
        links = [a for a in tr.find_all("a") if _VEREIN_RE.search(a.attrs.get("href", ""))]
        if not links:
            continue

        # Ignore standings/schedule mini widget links (/spielplan/verein/...)
        club_links = [a for a in links if "/spielplan/" not in a.attrs.get("href", "").lower()]
        if strict_startseite:
            club_links = [
                a for a in club_links if "/startseite/verein/" in a.attrs.get("href", "").lower()
            ]
        if not club_links:
            continue

        primary_link = next(
            (
                a
                for a in club_links
                if a.text().strip() and not a.text().strip().isdigit()
            ),
            club_links[0],
        )
        href = primary_link.attrs.get("href", "")
        m_verein = _VEREIN_RE.search(href)
        if not m_verein:
            continue
        club_id = m_verein.group(1)
        if club_id in seen_ids:
            continue

        club_name = (
            next(
                (
                    a.text().strip()
                    for a in club_links
                    if a.text().strip() and not a.text().strip().isdigit()
                ),
                "",
            )
            or primary_link.attrs.get("title", "").strip()
            or next((a.attrs.get("title", "").strip() for a in club_links if a.attrs.get("title")), "")
        )
        if not club_name:
            img = tr.find_first("img")
            if img:
                club_name = img.attrs.get("alt", "").strip() or img.attrs.get("title", "").strip()
        if not club_name:
            club_name = f"Club {club_id}"

        href_path = urlparse(href).path if "://" in href else href
        href_segments = [seg for seg in href_path.split("/") if seg]
        club_slug = "club"
        if href_segments and href_segments[0] not in ("startseite", "kader", "leistungsdaten", "verein"):
            club_slug = href_segments[0]

        m_row_season = _SEASON_RE.search(href_path)
        effective_season = m_row_season.group(1) if m_row_season else season_id
        season_suffix = f"/saison_id/{effective_season}" if effective_season else ""
        club_url = f"https://{host}/{club_slug}/startseite/verein/{club_id}{season_suffix}"

        # Extract squad size, avg age, and total market value from row cells
        tds = [c for c in tr.children if c.tag == "td"] or tr.find_all("td")

        squad_size = 0
        kader_link = next(
            (a for a in links if f"/kader/verein/{club_id}" in a.attrs.get("href", "").lower()),
            None,
        )
        if kader_link:
            squad_size = _parse_int_stat(kader_link.text())

        avg_age = 0.0
        market_value_display = "-"
        market_value_eur = 0
        club_name_norm = club_name.casefold()

        for td in tds:
            txt = re.sub(r"\s+", " ", td.text()).strip()
            if not txt or txt.casefold() == club_name_norm:
                continue
            if squad_size == 0 and re.fullmatch(r"\d{1,3}", txt):
                val_int = int(txt)
                if val_int >= 1:
                    squad_size = val_int
                continue
            if avg_age == 0.0 and re.fullmatch(r"\d{1,2}[.,]\d", txt):
                avg_age = _parse_float_stat(txt)
                continue
            if "€" in txt or "eur" in txt.lower() or "mil" in txt.lower() or re.search(
                r"\d\s*[mk]\b", txt, re.I
            ):
                parsed_mv = parse_market_value_eur(txt)
                # Rightmost monetary cell on Transfermarkt is total squad market value
                if parsed_mv > 0 or market_value_display == "-":
                    market_value_eur = parsed_mv
                    market_value_display = txt

        seen_ids.add(club_id)
        crest_url = build_transfermarkt_crest_url(club_id=club_id) or ""
        suggested_abbr = _dedupe_abbr(_suggest_abbr(club_name, club_slug), used_abbrs)

        clubs.append(
            TransfermarktCompetitionClubSummary(
                club_id=club_id,
                club_name=club_name,
                suggested_abbr=suggested_abbr,
                club_url=club_url,
                crest_url=crest_url,
                squad_size=squad_size,
                avg_age=avg_age,
                market_value_eur=market_value_eur,
                market_value_display=market_value_display,
            )
        )
    return clubs


def parse_competition_clubs_html(
    html: str,
    *,
    host: str = "www.transfermarkt.es",
    season_id: str | None = None,
) -> list[TransfermarktCompetitionClubSummary]:
    """Parse club rows from a Transfermarkt competition overview page (/wettbewerb/...)."""
    root = _parse_html_tree(html)
    all_tables = root.find_all("table")
    items_tables = [t for t in all_tables if "items" in t.attrs.get("class", "").split()]
    candidate_tables = items_tables or all_tables

    seen_ids: set[str] = set()
    used_abbrs: set[str] = set()
    clubs: list[TransfermarktCompetitionClubSummary] = []

    # Pass 1: strict match for /startseite/verein/ (excludes sidebar standings widget)
    for table in candidate_tables:
        clubs.extend(
            _extract_table_club_summaries(
                table,
                host=host,
                season_id=season_id,
                strict_startseite=True,
                seen_ids=seen_ids,
                used_abbrs=used_abbrs,
            )
        )

    # Pass 2 fallback: accept any /verein/<id> excluding /spielplan/
    if not clubs:
        for table in candidate_tables:
            clubs.extend(
                _extract_table_club_summaries(
                    table,
                    host=host,
                    season_id=season_id,
                    strict_startseite=False,
                    seen_ids=seen_ids,
                    used_abbrs=used_abbrs,
                )
            )
    return clubs


async def fetch_transfermarkt_competition_preview(
    raw_url: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> TransfermarktCompetitionPreview:
    """Fetch competition metadata and list of clubs from a Transfermarkt division URL."""
    info = parse_transfermarkt_competition_url(raw_url)
    warnings: list[str] = []

    validate_dns = client is None

    async def _do_fetch(http: httpx.AsyncClient) -> tuple[Any, Any]:
        page_req = _safe_tm_get(http, info.startseite_url, validate_dns=validate_dns)
        meta_req = _safe_tm_get(
            http,
            f"https://tmapi-alpha.transfermarkt.technology/competition/{info.competition_id}",
            validate_dns=validate_dns,
        )
        return await asyncio.gather(page_req, meta_req, return_exceptions=True)

    if client is not None:
        page_res, meta_res = await _do_fetch(client)
    else:
        async with httpx.AsyncClient(
            headers=_DEFAULT_HEADERS, follow_redirects=False, timeout=20.0
        ) as local_client:
            page_res, meta_res = await _do_fetch(local_client)

    if isinstance(page_res, Exception):
        raise TransfermarktError(
            f"No se pudo conectar con Transfermarkt: {page_res}",
            status_code=502,
        ) from page_res

    if page_res.status_code != 200:
        raise TransfermarktError(
            f"Transfermarkt devolvió HTTP {page_res.status_code} al consultar la competición.",
            status_code=502,
        )

    clubs = parse_competition_clubs_html(
        page_res.text, host=info.host, season_id=info.season_id
    )
    if not clubs:
        raise TransfermarktError(
            "No se encontraron clubes en la página de competición de Transfermarkt (comprueba que la URL corresponda a una división o torneo con tabla de clubes).",
            status_code=422,
        )

    competition_name = ""
    api_season_id: str | None = info.season_id
    if not isinstance(meta_res, Exception) and meta_res.status_code == 200:
        try:
            data = (meta_res.json().get("data") or {})
            competition_name = str(
                data.get("name") or data.get("shortName") or ""
            ).strip()
            if not api_season_id and data.get("currentSeasonId") is not None:
                api_season_id = str(data.get("currentSeasonId"))
        except Exception:
            pass

    if not competition_name:
        competition_name = extract_competition_name_from_html(page_res.text, info.slug)

    season_label: str | None = None
    if api_season_id and api_season_id.isdigit():
        yr = int(api_season_id)
        season_label = f"{yr}/{str(yr + 1)[-2:]}"

    suggested_slug = _slugify(competition_name) or _slugify(info.slug) or info.competition_id.lower()
    crest_url = build_transfermarkt_competition_crest_url(info.competition_id) or ""

    return TransfermarktCompetitionPreview(
        competition_id=info.competition_id,
        competition_name=competition_name,
        suggested_slug=suggested_slug,
        season_label=season_label,
        source_url=info.canonical_url,
        crest_url=crest_url,
        warnings=warnings,
        clubs=clubs,
    )


async def fetch_transfermarkt_squad_preview(
    raw_url: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> TransfermarktSquadPreview:
    """Fetch club metadata, squad roster, and performance metrics from Transfermarkt."""
    info = parse_transfermarkt_club_url(raw_url)
    warnings: list[str] = []

    validate_dns = client is None

    async def _do_fetch(http: httpx.AsyncClient) -> tuple[Any, Any, Any]:
        kader_req = _safe_tm_get(http, info.kader_url, validate_dns=validate_dns)
        stats_req = _safe_tm_get(http, info.stats_url, validate_dns=validate_dns)
        meta_req = _safe_tm_get(
            http,
            f"https://tmapi-alpha.transfermarkt.technology/club/{info.club_id}",
            validate_dns=validate_dns,
        )
        return await asyncio.gather(kader_req, stats_req, meta_req, return_exceptions=True)

    if client is not None:
        kader_res, stats_res, meta_res = await _do_fetch(client)
    else:
        async with httpx.AsyncClient(
            headers=_DEFAULT_HEADERS, follow_redirects=False, timeout=20.0
        ) as local_client:
            kader_res, stats_res, meta_res = await _do_fetch(local_client)

    if isinstance(kader_res, Exception):
        raise TransfermarktError(
            f"No se pudo conectar con Transfermarkt: {kader_res}",
            status_code=502,
        ) from kader_res

    if kader_res.status_code != 200:
        raise TransfermarktError(
            f"Transfermarkt devolvió HTTP {kader_res.status_code} al consultar la plantilla.",
            status_code=502,
        )

    raw_players = parse_kader_html(kader_res.text)
    if not raw_players:
        raise TransfermarktError(
            "No se encontró tabla de jugadores en la página de Transfermarkt (puede requerir verificación manual o URL distinta).",
            status_code=422,
        )

    if not isinstance(stats_res, Exception) and stats_res.status_code == 200:
        stats_map = parse_leistungsdaten_html(stats_res.text)
        matched_stats = 0
        for p in raw_players:
            stat = (
                stats_map.get(f"id:{p.tm_player_id}") if p.tm_player_id else None
            ) or stats_map.get(f"name:{_strip_accents(p.display_name).casefold()}")
            if stat:
                p.appearances = stat["appearances"]
                p.goals = stat["goals"]
                p.assists = stat["assists"]
                p.yellow_cards = stat["yellow_cards"]
                p.second_yellows = stat["second_yellows"]
                p.red_cards = stat["red_cards"]
                p.ppg = stat["ppg"]
                p.minutes_played = stat["minutes_played"]
                matched_stats += 1
        if matched_stats == 0:
            warnings.append("No se pudieron cruzar métricas de rendimiento; medias calculadas con valor de mercado, edad y contrato.")
    else:
        warnings.append("Métricas de temporada no disponibles; medias calculadas con valor de mercado, edad y contrato.")

    club_name = ""
    suggested_abbr = ""
    stadium_name: str | None = None
    if not isinstance(meta_res, Exception) and meta_res.status_code == 200:
        try:
            meta_json = meta_res.json()
            data = meta_json.get("data") or {}
            base = data.get("baseDetails") or {}
            club_name = str(data.get("name") or base.get("shortName") or "").strip()
            raw_abbr = str(base.get("abbreviation") or "").strip().upper()
            if 2 <= len(raw_abbr) <= 16:
                suggested_abbr = raw_abbr
            stad_raw = data.get("stadiumName") or (
                data.get("stadium").get("name")
                if isinstance(data.get("stadium"), dict)
                else data.get("stadium")
            )
            if isinstance(stad_raw, str) and stad_raw.strip():
                stadium_name = stad_raw.strip()[:120]
        except Exception:
            pass

    if not club_name:
        club_name = extract_club_name_from_html(kader_res.text, info.slug)
    if not suggested_abbr:
        suggested_abbr = _suggest_abbr(club_name, info.slug)
    if not stadium_name:
        stadium_name = extract_stadium_name_from_html(kader_res.text)

    generated_players = synthesize_esms_squad(raw_players)
    crest_url = (
        build_transfermarkt_crest_url(club_id=info.club_id)
        or f"https://tmssl.akamaized.net/images/wappen/head/{info.club_id}.png"
    )
    return TransfermarktSquadPreview(
        club_id=info.club_id,
        club_name=club_name,
        suggested_abbr=suggested_abbr,
        source_url=info.canonical_url,
        crest_url=crest_url,
        stadium_name=stadium_name,
        warnings=warnings,
        players=generated_players,
    )


def parse_club_search_html(
    html: str,
    *,
    host: str = "www.transfermarkt.es",
    limit: int = 12,
) -> list[TransfermarktClubSearchResult]:
    """Parse Transfermarkt club search HTML results into selectable club/crest items."""
    root = _parse_html_tree(html)
    seen_ids: set[str] = set()
    results: list[TransfermarktClubSearchResult] = []

    rows = root.find_all("tr")
    for tr in rows:
        links = tr.find_all("a")
        club_link = next(
            (a for a in links if "/startseite/verein/" in a.attrs.get("href", "").lower()),
            None,
        )
        if club_link is None:
            continue
        href = club_link.attrs.get("href", "")
        m_cid = _VEREIN_RE.search(href)
        if not m_cid:
            continue
        club_id = m_cid.group(1)
        if club_id in seen_ids:
            continue

        club_name = (
            club_link.text()
            or club_link.attrs.get("title", "")
            or next(
                (
                    img.attrs.get("alt") or img.attrs.get("title") or ""
                    for img in tr.find_all("img")
                    if "wappen" in img.attrs.get("src", "").lower()
                    or "wappen" in img.attrs.get("class", "").lower()
                ),
                "",
            )
        ).strip()
        if not club_name:
            continue

        segs = [s for s in href.split("/") if s]
        club_slug = segs[0] if segs and segs[0] not in ("startseite", "verein") else "club"
        club_url = f"https://{host}/{club_slug}/startseite/verein/{club_id}"
        crest_url = build_transfermarkt_crest_url(club_id=club_id) or ""

        country = ""
        for img in tr.find_all("img", "flaggenrahmen"):
            c_txt = (img.attrs.get("title") or img.attrs.get("alt") or "").strip()
            if c_txt:
                country = c_txt
                break

        seen_ids.add(club_id)
        results.append(
            TransfermarktClubSearchResult(
                club_id=club_id,
                club_name=club_name,
                club_url=club_url,
                crest_url=crest_url,
                country=country,
            )
        )
        if len(results) >= limit:
            return results

    if not results:
        for a in root.find_all("a"):
            href = a.attrs.get("href", "")
            if "/startseite/verein/" not in href.lower():
                continue
            m_cid = _VEREIN_RE.search(href)
            if not m_cid:
                continue
            club_id = m_cid.group(1)
            if club_id in seen_ids:
                continue
            club_name = (a.text() or a.attrs.get("title", "")).strip()
            if not club_name:
                continue
            segs = [s for s in href.split("/") if s]
            club_slug = segs[0] if segs and segs[0] not in ("startseite", "verein") else "club"
            seen_ids.add(club_id)
            results.append(
                TransfermarktClubSearchResult(
                    club_id=club_id,
                    club_name=club_name,
                    club_url=f"https://{host}/{club_slug}/startseite/verein/{club_id}",
                    crest_url=build_transfermarkt_crest_url(club_id=club_id) or "",
                    country="",
                )
            )
            if len(results) >= limit:
                break

    return results


async def search_transfermarkt_clubs(
    query: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> list[TransfermarktClubSearchResult]:
    """Search Transfermarkt for clubs matching query and return their official crest URLs."""
    cleaned = " ".join((query or "").split()).strip()
    if len(cleaned) < 2:
        raise TransfermarktError(
            "Introduce al menos 2 caracteres para buscar el escudo en Transfermarkt.",
            status_code=422,
        )

    search_url = (
        f"https://www.transfermarkt.es/schnellsuche/ergebnis/schnellsuche"
        f"?query={quote_plus(cleaned)}"
    )
    try:
        if client is not None:
            res = await _safe_tm_get(client, search_url, validate_dns=False)
        else:
            async with httpx.AsyncClient(
                headers=_DEFAULT_HEADERS, follow_redirects=False, timeout=20.0
            ) as local_client:
                res = await _safe_tm_get(local_client, search_url, validate_dns=True)
    except TransfermarktError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TransfermarktError(
            f"No se pudo buscar el club en Transfermarkt: {exc}",
            status_code=502,
        ) from exc

    if res.status_code != 200:
        raise TransfermarktError(
            f"Transfermarkt devolvió HTTP {res.status_code} al buscar escudos.",
            status_code=502,
        )

    return parse_club_search_html(res.text)


async def fetch_transfermarkt_squads_batch(
    club_urls: Sequence[str],
    *,
    max_concurrency: int = 5,
) -> list[TransfermarktSquadPreview | Exception]:
    """Fetch multiple Transfermarkt club squads concurrently using one shared HTTP client."""
    semaphore = asyncio.Semaphore(max(1, max_concurrency))
    async with httpx.AsyncClient(
        headers=_DEFAULT_HEADERS, follow_redirects=False, timeout=25.0
    ) as client:

        async def _fetch_one(url: str) -> TransfermarktSquadPreview | Exception:
            async with semaphore:
                try:
                    return await fetch_transfermarkt_squad_preview(url, client=client)
                except Exception as exc:  # noqa: BLE001
                    return exc

        return list(await asyncio.gather(*(_fetch_one(u) for u in club_urls)))
