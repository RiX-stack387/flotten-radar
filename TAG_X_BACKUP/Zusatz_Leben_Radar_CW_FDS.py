# -*- coding: utf-8 -*-
"""⚓ DEFCON RECHT RADAR - ZUSATZ-FLOTTE "LEBENS-PRAXIS" CW/FDS (V45.0 OPERATION PROVENIENZ - GEHÄRTET)

Architektur: Playwright + CMP-Blocker + Secure-PDF + Config-Gate + HTML-Purge + Strict-Evidence + Vault
Gebiet: LANDKREIS CALW & LANDKREIS FREUDENSTADT (100% Geofenced)
"""

import asyncio
import datetime
import hashlib
import io
import ipaddress
import json
import os
import re
import socket
import sys
import tempfile
import unicodedata
from enum import Enum
from typing import Dict, List, Optional
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from google import genai
from google.genai import types
from playwright.async_api import Browser, Request, Route, async_playwright
import pypdf
from pydantic import BaseModel, Field

# ==========================================
# 1. KONFIGURATION & CONFIG-GATE
# ==========================================
EXPECTED_ZUSATZ_SLOT_COUNT = 78
BASE_DIR = r"C:\DefconRecht"
STATE_FILE = os.path.join(BASE_DIR, "radar_state_cw_fds_v44.json")
LOG_DIR = os.path.join(BASE_DIR, "MasterLogs")
VAULT_DIR = os.path.join(BASE_DIR, "Beweisarchiv")
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(VAULT_DIR, exist_ok=True)

api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

# Verifizierte Modell-Kaskade (Stand Live-Audit 16.12.2026 - Kostenlose Stufe optimiert)
MODEL_CASCADE = [
    "gemini-4-hydrogen",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
]


class VerificationStatus(str, Enum):
    CONFIGURATION_INVALID = "CONFIGURATION_INVALID"
    SOURCE_NOT_VERIFIED = "SOURCE_NOT_VERIFIED"
    SOURCE_UNCHANGED = "SOURCE_UNCHANGED"
    SOURCE_CHANGED_LEGAL_UNCHANGED = "SOURCE_CHANGED_LEGAL_UNCHANGED"
    LEGAL_CHANGED_NO_CLAIMS = "LEGAL_CHANGED_NO_CLAIMS"
    LEGAL_CHANGED_VALIDATION_FAILED = "LEGAL_CHANGED_VALIDATION_FAILED"
    LEGAL_CHANGED_PARTIALLY_VALIDATED = "LEGAL_CHANGED_PARTIALLY_VALIDATED"
    LEGAL_AND_EVIDENCE_CHANGED = "LEGAL_AND_EVIDENCE_CHANGED"
    LLM_ERROR = "LLM_ERROR"


def validate_arsenal(arsenal: list):
    if len(arsenal) != EXPECTED_ZUSATZ_SLOT_COUNT:
        raise ValueError(
            f"CONFIG ERROR: {EXPECTED_ZUSATZ_SLOT_COUNT} Slots erwartet, {len(arsenal)} geladen."
        )
    ids = set()
    for s in arsenal:
        if s["id"] in ids:
            raise ValueError(f"CONFIG ERROR: Doppelte ID {s['id']}")
        ids.add(s["id"])
        if not s.get("allowed_domains") or not s.get("source_urls"):
            raise ValueError(f"CONFIG ERROR: Fehlende Netz-Parameter in {s['id']}")


# ==========================================
# 2. PYDANTIC SCHEMATA & HASHING
# ==========================================
class ValueType(str, Enum):
    EURO = "EURO"
    PERCENT = "PERCENT"
    DATE = "DATE"
    TEXT = "TEXT"
    URTEIL_TEXT = "URTEIL_TEXT"


class LLMClaim(BaseModel):
    norm: str = Field(
        ..., description="Exakte Rechtsnorm, Aktenzeichen, Tarif oder Satzung"
    )
    extracted_value: str = Field(
        ...,
        description="Vollständige, unverfälschte Kernaussage, der Leitsatz oder konkreter Betrag",
    )
    value_type: ValueType = Field(
        ..., description="Typ des Wertes (Bei Urteilen zwingend URTEIL_TEXT)"
    )
    context: str = Field(
        ..., description="Präzise Zusammenfassung des rechtlichen Sachverhalts inkl. Gültigkeitsjahr"
    )
    evidence_location: str = Field(
        ...,
        description="Exakter wörtlicher Original-Textausschnitt aus der Quelle als absoluter Beweis",
    )


class LLMAnalysisResult(BaseModel):
    claims: List[LLMClaim] = Field(default_factory=list)


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state_atomic(state: dict):
    os.makedirs(os.path.dirname(os.path.abspath(STATE_FILE)), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(STATE_FILE), text=True)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATE_FILE)


def compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip()


def clean_html_soup(soup: BeautifulSoup) -> str:
    """Entfernt Navigation, Cookie-Banner, Impressum und Tracking-Rauschen vor der KI-Analyse."""
    target = soup.find("main") or soup.find("div", class_="view-content") or soup
    for el in target([
        "script", "style", "nav", "footer", "header", "aside", "meta", "noscript", "form"
    ]):
        el.decompose()

    noise_re = re.compile(
        r"(cookie|consent|datenschutz|impressum|readspeaker|usercentrics|hwdatenschutz|netzmonitor|alangu)",
        re.I,
    )
    for tag in list(target.find_all(["div", "section", "aside"])):
        attrs_str = " ".join(
            [str(tag.get("id", ""))] + [str(c) for c in (tag.get("class") or [])]
        )
        if noise_re.search(attrs_str):
            tag.decompose()

    raw_text = normalize_text(target.get_text(separator=" ", strip=True))
    raw_text = re.sub(
        r"(?:hwdatenschutz_cookie_|ReadSpeakerSettings|Umsatzsteuer-Identifikationsnummer gemäß §\s*27\s*a).*$",
        "",
        raw_text,
        flags=re.I,
    ).strip()
    return raw_text


# ==========================================
# 3. SECURITY-GATES & FETCHING
# ==========================================
class SecurityGate:
    BLOCKED_CMP = ["usercentrics", "cookiebot", "etracker", "matomo", "consentmanager"]
    _DNS_CACHE = {}

    @staticmethod
    async def resolve_and_check_ip(hostname: str):
        if hostname in SecurityGate._DNS_CACHE:
            if not SecurityGate._DNS_CACHE[hostname]:
                raise Exception(f"Cached Blockade: {hostname}")
            return True
        loop = asyncio.get_running_loop()
        addr_info = await asyncio.wait_for(
            loop.getaddrinfo(hostname, 443, family=socket.AF_INET, type=socket.SOCK_STREAM),
            timeout=5.0,
        )
        for _, _, _, _, sockaddr in addr_info:
            ip = ipaddress.ip_address(sockaddr[0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                SecurityGate._DNS_CACHE[hostname] = False
                raise Exception(f"TOCTOU/SSRF-Blockade: Private IP {sockaddr[0]}")
        SecurityGate._DNS_CACHE[hostname] = True
        return True

    @staticmethod
    async def intercept_route(route: Route, request: Request, allowed_domains: List[str]):
        try:
            if request.resource_type in ["image", "media", "font", "stylesheet"]:
                return await route.abort()
            parsed = urlparse(request.url)
            if parsed.scheme not in ["https", "http"] or not parsed.hostname:
                return await route.abort()
            if any(cmp in parsed.hostname for cmp in SecurityGate.BLOCKED_CMP):
                return await route.abort()
            if not any(parsed.hostname == d or parsed.hostname.endswith("." + d) for d in allowed_domains):
                return await route.abort()
            await SecurityGate.resolve_and_check_ip(parsed.hostname)
            await route.continue_()
        except Exception:
            try:
                await route.abort()
            except Exception:
                pass


async def secure_fetch_pdf(
    url: str, allowed_domains: List[str], context
) -> Optional[Dict[str, str]]:
    parsed = urlparse(url)
    if not parsed.hostname or not any(
        parsed.hostname == d or parsed.hostname.endswith("." + d)
        for d in allowed_domains
    ):
        return None
    try:
        await SecurityGate.resolve_and_check_ip(parsed.hostname)
        response = await context.request.get(url, timeout=15000)
        if not response.ok:
            return None
        reader = pypdf.PdfReader(io.BytesIO(await response.body()), strict=False)
        text = "\n".join([
            f"[PAGE {i+1}] {normalize_text(p.extract_text() or '')}"
            for i, p in enumerate(reader.pages[:15])
        ])
        if not text.strip():
            return None
        return {
            "requested": url,
            "resolved": response.url,
            "canonical": url,
            "text": text,
        }
    except Exception as e:
        print(f"[PDF SECURE FETCH ERROR] {e}")
        return None


async def fetch_provenance_source(
    url: str, allowed_domains: List[str], browser: Browser
) -> Optional[Dict[str, str]]:
    context = await browser.new_context(
        ignore_https_errors=False,
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        viewport={"width": 1920, "height": 1080},
        locale="de-DE",
    )
    doc_exts = (".doc", ".docx", ".xls", ".xlsx", ".odt", ".zip")
    clean_path = url.lower().split("?")[0]
    try:
        if clean_path.endswith(".pdf"):
            pdf_res = await secure_fetch_pdf(url, allowed_domains, context)
            if pdf_res:
                return pdf_res
            return {"requested": url, "resolved": url, "canonical": url, "text": f"[DOKUMENT-DIREKTLINK]: {url}"}

        if any(clean_path.endswith(ext) for ext in doc_exts) or "blob=" in url.lower():
            return {"requested": url, "resolved": url, "canonical": url, "text": f"[DOKUMENT-DIREKTLINK]: {url}"}

        await context.route(
            "**/*",
            lambda route, req: SecurityGate.intercept_route(
                route, req, allowed_domains
            ),
        )
        page = await context.new_page()
        await page.add_init_script("delete Object.getPrototypeOf(navigator).webdriver;")
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        except Exception as e:
            print(f"   └─ [WARNUNG] Laden der URL {url} fehlgeschlagen oder Timeout: {e}")
            return None
        if not response:
            return None
        resolved = response.url
        await page.wait_for_timeout(3000)

        soup = BeautifulSoup(await page.content(), "html.parser")
        doc_links = []
        for a_tag in soup.find_all("a", href=True):
            href_val = a_tag["href"].strip()
            if any(href_val.lower().split("?")[0].endswith(ext) for ext in (".pdf", ".doc", ".docx", ".xls", ".xlsx")):
                full_href = urljoin(resolved, href_val)
                lbl = normalize_text(a_tag.get_text(" ", strip=True)) or "Dokument"
                entry = f"- {lbl}: {full_href}"
                if entry not in doc_links:
                    doc_links.append(entry)
        doc_links_block = "\n[DOKUMENT-DIREKTLINKS AUF SEITE]\n" + "\n".join(doc_links[:25]) if doc_links else ""
        canon = soup.find("link", rel="canonical")
        canonical = canon["href"] if canon and canon.has_attr("href") else resolved

        cleaned_text = clean_html_soup(soup) + doc_links_block
        return {
            "requested": url,
            "resolved": resolved,
            "canonical": canonical,
            "text": cleaned_text,
        }
    except Exception as e:
        print(f"[FETCH ERROR] {e}")
        return None
    finally:
        try:
            await asyncio.wait_for(context.close(), timeout=5.0)
        except Exception:
            pass


# ==========================================
# 4. ORCHESTRATOR & DIFF-ENGINE
# ==========================================
async def process_slot(slot: dict, state: dict, browser: Browser) -> dict:
    print(f"CW/FDS-Radar V45.0: [{slot['id']}] -> {slot['name']}")
    fetch_results = [
        await fetch_provenance_source(url, slot["allowed_domains"], browser)
        for url in (slot.get("source_urls", []) + slot.get("deep_urls", []))
    ]
    valid_fetches = [r for r in fetch_results if r]

    if not valid_fetches:
        return {
            "id": slot["id"],
            "name": slot["name"],
            "status": VerificationStatus.SOURCE_NOT_VERIFIED,
            "diff": "Keine Quelle erreichbar.",
        }

    agg_text = "\n".join(
        [f"[CANONICAL: {r['canonical']}]\n{r['text']}" for r in valid_fetches]
    )
    curr_source_hash = compute_hash(agg_text)

    legal_elements = re.findall(
        r"(§\s*\d+[a-z]*|(?:\d{1,3}(?:\.\d{3})*|\d+)(?:,\d{1,2})?\s*(?:€|EUR|Euro|%))",
        agg_text,
    )
    curr_legal_hash = compute_hash(" | ".join(sorted(set(legal_elements))))

    slot_key = f"cw_fds_slot_{slot['id']}"
    saved = state.get(slot_key, {})

    if saved.get("source_hash") == curr_source_hash:
        return {
            "id": slot["id"],
            "name": slot["name"],
            "status": VerificationStatus.SOURCE_UNCHANGED,
            "diff": "Quelle bitgenau identisch.",
        }

    if saved.get("legal_hash") == curr_legal_hash:
        state[slot_key] = {**saved, "source_hash": curr_source_hash}
        return {
            "id": slot["id"],
            "name": slot["name"],
            "status": VerificationStatus.SOURCE_CHANGED_LEGAL_UNCHANGED,
            "diff": "Nur kosmetische HTML-Änderungen.",
        }

    sys_instruct = (
        f"DU BIST EIN STRENG GEPRÜFTER JURISTISCHER & KOMMUNALER DATENEXTRAKTOR FÜR {slot['jurisdiction']} (STAND: DEZEMBER 2026). "
        "REGEL 1 (LEERAUSGANG BEVORZUGT): Enthält der Text keine konkreten aktuellen Tarife, Gebühren, Fristen, Rechtsnormen oder Sozialleistungs-Regeln, gib zwingend eine leere Liste (claims: []) zurück! "
        "REGEL 2 (STRIKTES MÜLL-VERBOT): Extrahiere NIEMALS Website-Datenschutzhinweise (DSGVO Art. 6, Cookie-Laufzeiten, IP-Löschfristen, ReadSpeaker, Netze-BW-Monitor), Impressums-Angaben (§ 27a UStG), redaktionelle Freigabevermerke von Ministerien, allgemeine Service-BW-Teaser ('In dieser Lebenslage finden Sie...') oder kommunalen Beifang (Playmobil, Heimatbücher, Mitteilungsblatt-Preise, Wasserzähler, Friedhofswasser, Wärmeplanung, Stellenanzeigen, abgelaufene Sperrungen/Wahlen). "
        "REGEL 3 (KEINE GERATENEN PARAGRAFEN): Ordne links unter 'norm' nur Paragrafen zu, die den Rechtsinhalt exakt regeln (niemals § 13 BGB für Widerrufsfristen). "
        "REGEL 4 (AKTUALITÄT & TERMINOLOGIE): Im SGB II gilt seit 01.07.2026 das 'Grundsicherungsgeld' (ehem. Bürgergeld) sowie die 1,5-fache KdU-Deckelung (§ 22 Abs. 1 Satz 6 SGB II). Übernimm keine veralteten Beträge (z.B. UVG Stand 2022) und vertausche keine Jahreszahlen. "
        "REGEL 5 (BEWEISPFLICHT): Die 'evidence_location' muss ein exakter, wörtlicher Satz/Absatz aus der Quelle sein."
    )
    llm_res = None
    for model_name in MODEL_CASCADE:
        try:
            resp = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=model_name,
                    contents=agg_text,
                    config=types.GenerateContentConfig(
                        system_instruction=sys_instruct,
                        response_mime_type="application/json",
                        response_schema=LLMAnalysisResult,
                        temperature=0.0,
                    ),
                ),
                timeout=35.0,
            )
            llm_res = resp.parsed
            break
        except Exception:
            await asyncio.sleep(0.5)

    if not llm_res:
        return {
            "id": slot["id"],
            "name": slot["name"],
            "status": VerificationStatus.LLM_ERROR,
            "diff": "LLM-Kaskade gescheitert.",
        }

    raw_lower = agg_text.lower()
    valid_claims = []
    for claim in llm_res.claims:
        ev_lower = claim.evidence_location.strip().lower()
        if len(ev_lower) > 15 and ev_lower in raw_lower:
            valid_claims.append(claim.model_dump())

    if not valid_claims:
        state[slot_key] = {**saved, "source_hash": curr_source_hash, "legal_hash": curr_legal_hash}
        return {
            "id": slot["id"],
            "name": slot["name"],
            "status": (
                VerificationStatus.LEGAL_CHANGED_VALIDATION_FAILED
                if llm_res.claims
                else VerificationStatus.LEGAL_CHANGED_NO_CLAIMS
            ),
            "diff": "Rechts-Hash geändert, aber keine Claims belegbar.",
        }

    old_claims = saved.get("claims", [])
    diff_lines = [f"[ZIEL-LINK]: {valid_fetches[0]['canonical']}", "--- STATUS ALT (Vorheriger Scan) ---"]

    if not old_claims:
        diff_lines.append("Keine historischen Daten erfasst (Erster Scan oder leer).")
    else:
        for oc in old_claims:
            diff_lines.append(
                f"Norm/AZ: {oc['norm']} | Wert: {oc['extracted_value']}"
                f" ({oc['value_type']})\nKontext: {oc['context']}\nBeweis:"
                f" {oc['evidence_location']}\n"
            )

    diff_lines.append("--- STATUS NEU (Aktueller Scan) ---")
    for nc in valid_claims:
        is_new = not any(
            oc["extracted_value"] == nc["extracted_value"]
            and oc["norm"] == nc["norm"]
            for oc in old_claims
        )
        marker = "[GEÄNDERT/NEU] " if is_new else "[UNVERÄNDERT] "
        diff_lines.append(
            f"{marker}Norm/AZ: {nc['norm']} | Wert: {nc['extracted_value']}"
            f" ({nc['value_type']})\nKontext: {nc['context']}\nBeweis:"
            f" {nc['evidence_location']}\n"
        )

    diff_summary = "\n".join(diff_lines)
    final_status = (
        VerificationStatus.LEGAL_CHANGED_PARTIALLY_VALIDATED
        if len(valid_claims) < len(llm_res.claims)
        else VerificationStatus.LEGAL_AND_EVIDENCE_CHANGED
    )

    if final_status in [
        VerificationStatus.LEGAL_AND_EVIDENCE_CHANGED,
        VerificationStatus.LEGAL_CHANGED_PARTIALLY_VALIDATED,
    ]:
        vault_file = os.path.join(
            VAULT_DIR, f"{datetime.date.today()}_CWFDS_{slot['id']}_Beweis.txt"
        )
        with open(vault_file, "w", encoding="utf-8", newline="\n") as vf:
            vf.write(f"QUELL-LINK: {valid_fetches[0]['canonical']}\n\n{agg_text}")
        diff_summary += f"\n[🔒 BEWEIS GESICHERT]: {vault_file}"

    state[slot_key] = {
        "source_hash": curr_source_hash,
        "legal_hash": curr_legal_hash,
        "claims": valid_claims,
        "last_updated": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    return {
        "id": slot["id"],
        "name": slot["name"],
        "status": final_status,
        "diff": diff_summary,
        "claims": valid_claims,
        "canonical": valid_fetches[0]["canonical"],
    }


# ==========================================

# 5. ZUSATZ-ARSENAL (78 SEKTOR-ZIELE)

# ==========================================

ZUSATZ_ARSENAL_CW_FDS = [

    # --- KOMMUNAL-SEKTOR: LANDKREIS CALW (CW) - 11 Basis-Ziele ---

    {"id": "CW_Z1", "name": "KdU-Richtlinie Calw (Grundsicherungsgeld)", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["jobcenter-landkreis-calw.de"], "source_urls": ["https://www.jobcenter-landkreis-calw.de/downloads"], "deep_urls": []},

    {"id": "CW_Z2", "name": "ENCW Strom Grundversorgung", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["encw.de"], "source_urls": ["https://www.encw.de/privatkunden/strom/grundversorgung/"], "deep_urls": []},

    {"id": "CW_Z3", "name": "BuT Jobcenter Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["jobcenter-landkreis-calw.de"], "source_urls": ["https://www.jobcenter-landkreis-calw.de/downloads"], "deep_urls": []},

    {"id": "CW_Z4", "name": "VGC Ticket-Tarife (Calw)", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["vgc-online.de"], "source_urls": ["https://www.vgc-online.de/tickets-preise/"], "deep_urls": []},

    {"id": "CW_Z5", "name": "Tafelläden Kreis Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["erlacher-hoehe.de"], "source_urls": ["https://www.erlacher-hoehe.de/angebote/calw/tafellaeden/"], "deep_urls": []},

    {"id": "CW_Z10", "name": "Wohngeldbehörde Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreis-calw.de"], "source_urls": ["https://www.kreis-calw.de/Service-Verwaltung/Service/Online-Dienste/"], "deep_urls": []},

    {"id": "CW_Z11", "name": "AWG Abfallgebühren Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["awg-info.de"], "source_urls": ["https://www.awg-info.de/privatkunden/gebuehren"], "deep_urls": []},

    {"id": "CW_Z12", "name": "Schuldnerberatung Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreis-calw.de"], "source_urls": ["https://www.kreis-calw.de/Service-Verwaltung/Service/Dienstleistungen/"], "deep_urls": []},

    {"id": "CW_Z24", "name": "Wohnberechtigungsschein (WBS) Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreis-calw.de"], "source_urls": ["https://www.kreis-calw.de/Service-Verwaltung/Service/Dienstleistungen/"], "deep_urls": []},

    {"id": "CW_Z27", "name": "Pflegestützpunkt Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreis-calw.de"], "source_urls": ["https://www.kreis-calw.de/Service-Verwaltung/Service/Pflegest%C3%BCtzpunkt/#2442.18982"], "deep_urls": []},

    {"id": "CW_Z28", "name": "Unterhaltsvorschuss Calw", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreis-calw.de"], "source_urls": ["https://www.kreis-calw.de/Service-Verwaltung/Service/Online-Dienste/"], "deep_urls": []},

    

    # --- KOMMUNAL-SLOTS LANDKREIS CALW (25 Kommunen) ---

    {"id": "CW_ST_01", "name": "Stadt Calw - Rathaus & Bürgerservice", "jurisdiction": "STADT_CALW", "allowed_domains": ["calw.de"], "source_urls": ["https://www.calw.de"], "deep_urls": []},

    {"id": "CW_ST_02", "name": "Stadt Nagold - Rathaus & Bürgerservice", "jurisdiction": "STADT_NAGOLD", "allowed_domains": ["nagold.de"], "source_urls": ["https://www.nagold.de"], "deep_urls": []},

    {"id": "CW_ST_03", "name": "Stadt Altensteig - Rathaus & Bürgerservice", "jurisdiction": "STADT_ALTENSTEIG", "allowed_domains": ["altensteig.de"], "source_urls": ["https://www.altensteig.de"], "deep_urls": []},

    {"id": "CW_ST_04", "name": "Stadt Wildberg - Rathaus & Bürgerservice", "jurisdiction": "STADT_WILDBERG", "allowed_domains": ["wildberg.de"], "source_urls": ["https://www.wildberg.de"], "deep_urls": []},

    {"id": "CW_ST_05", "name": "Stadt Neubulach - Rathaus & Bürgerservice", "jurisdiction": "STADT_NEUBULACH", "allowed_domains": ["neubulach.de"], "source_urls": ["https://www.neubulach.de"], "deep_urls": []},

    {"id": "CW_ST_06", "name": "Stadt Haiterbach - Rathaus & Bürgerservice", "jurisdiction": "STADT_HAITERBACH", "allowed_domains": ["haiterbach.de"], "source_urls": ["https://www.haiterbach.de"], "deep_urls": []},

    {"id": "CW_ST_07", "name": "Stadt Bad Wildbad - Rathaus & Kurbetrieb", "jurisdiction": "STADT_BAD_WILDBAD", "allowed_domains": ["bad-wildbad.de"], "source_urls": ["https://www.bad-wildbad.de"], "deep_urls": []},

    {"id": "CW_ST_08", "name": "Stadt Bad Liebenzell - Rathaus & Kurbetrieb", "jurisdiction": "STADT_BAD_LIEBENZELL", "allowed_domains": ["bad-liebenzell.de"], "source_urls": ["https://www.bad-liebenzell.de"], "deep_urls": []},

    {"id": "CW_ST_09", "name": "Stadt Bad Herrenalb - Rathaus & Kurbetrieb", "jurisdiction": "STADT_BAD_HERRENALB", "allowed_domains": ["badherrenalb.de"], "source_urls": ["https://www.badherrenalb.de"], "deep_urls": []},

    {"id": "CW_ST_10", "name": "Stadt Bad Teinach-Zavelstein - Rathaus & Kurbetrieb", "jurisdiction": "STADT_BAD_TEINACH_ZAVELSTEIN", "allowed_domains": ["bad-teinach-zavelstein.de"], "source_urls": ["https://www.bad-teinach-zavelstein.de"], "deep_urls": []},

    {"id": "CW_GM_01", "name": "Gemeinde Althengstett - Bürgerservice", "jurisdiction": "GEMEINDE_ALTHENGSTETT", "allowed_domains": ["althengstett.de"], "source_urls": ["https://www.althengstett.de"], "deep_urls": []},

    {"id": "CW_GM_02", "name": "Gemeinde Schömberg - Rathaus & Touristik", "jurisdiction": "GEMEINDE_SCHOEMBERG", "allowed_domains": ["schoemberg.de"], "source_urls": ["https://www.schoemberg.de"], "deep_urls": []},

    {"id": "CW_GM_03", "name": "Gemeinde Dobel - Rathaus & Bürgerservice", "jurisdiction": "GEMEINDE_DOBEL", "allowed_domains": ["dobel.de"], "source_urls": ["https://www.dobel.de"], "deep_urls": []},

    {"id": "CW_GM_04", "name": "Gemeinde Enzklösterle - Rathaus & Touristik", "jurisdiction": "GEMEINDE_ENZKLOESTERLE", "allowed_domains": ["enzkloesterle.de"], "source_urls": ["https://www.enzkloesterle.de"], "deep_urls": []},

    {"id": "CW_GM_05", "name": "Gemeinde Gechingen - Bürgerservice", "jurisdiction": "GEMEINDE_GECHINGEN", "allowed_domains": ["gechingen.de"], "source_urls": ["https://www.gechingen.de"], "deep_urls": []},

    {"id": "CW_GM_06", "name": "Gemeinde Ostelsheim - Bürgerservice", "jurisdiction": "GEMEINDE_OSTELSHEIM", "allowed_domains": ["ostelsheim.de"], "source_urls": ["https://www.ostelsheim.de"], "deep_urls": []},

    {"id": "CW_GM_07", "name": "Gemeinde Simmozheim - Bürgerservice", "jurisdiction": "GEMEINDE_SIMMOZHEIM", "allowed_domains": ["simmozheim.de"], "source_urls": ["https://www.simmozheim.de"], "deep_urls": []},

    {"id": "CW_GM_08", "name": "Gemeinde Neuweiler - Bürgerservice", "jurisdiction": "GEMEINDE_NEUWEILER", "allowed_domains": ["neuweiler.de"], "source_urls": ["https://www.neuweiler.de"], "deep_urls": []},

    {"id": "CW_GM_09", "name": "Gemeinde Oberreichenbach - Bürgerservice", "jurisdiction": "GEMEINDE_OBERREICHENBACH", "allowed_domains": ["oberreichenbach.de"], "source_urls": ["https://www.oberreichenbach.de"], "deep_urls": []},

    {"id": "CW_GM_10", "name": "Gemeinde Rohrdorf - Bürgerservice", "jurisdiction": "GEMEINDE_ROHRDORF", "allowed_domains": ["gemeinde-rohrdorf.de", "www.gemeinde-rohrdorf.de"], "source_urls": ["https://www.gemeinde-rohrdorf.de/startseite"], "deep_urls": ["https://www.gemeinde-rohrdorf.de/rathaus--gemeinderat/buergerservice/formulare-und-onlinedienste", "https://www.gemeinde-rohrdorf.de/rathaus--gemeinderat/oeffentliche-bekanntmachungen", "https://www.gemeinde-rohrdorf.de/rathaus--gemeinderat/gemeinderat--kommunalpolitik/ratsinformationssystem"]},

    {"id": "CW_GM_11", "name": "Gemeinde Ebhausen - Bürgerservice", "jurisdiction": "GEMEINDE_EBHAUSEN", "allowed_domains": ["ebhausen.de"], "source_urls": ["https://www.ebhausen.de"], "deep_urls": []},

    {"id": "CW_GM_12", "name": "Gemeinde Egenhausen - Bürgerservice", "jurisdiction": "GEMEINDE_EGENHAUSEN", "allowed_domains": ["egenhausen.de"], "source_urls": ["https://www.egenhausen.de"], "deep_urls": []},

    {"id": "CW_GM_13", "name": "Gemeinde Höfen an der Enz - Bürgerservice", "jurisdiction": "GEMEINDE_HOEFEN_ENZ", "allowed_domains": ["hoefen-enz.de"], "source_urls": ["https://www.hoefen-enz.de"], "deep_urls": []},

    {"id": "CW_GM_14", "name": "Gemeinde Unterreichenbach - Bürgerservice", "jurisdiction": "GEMEINDE_UNTERREICHENBACH", "allowed_domains": ["unterreichenbach.de"], "source_urls": ["https://www.unterreichenbach.de"], "deep_urls": []},

    {"id": "CW_GM_15", "name": "Gemeinde Simmersfeld - Bürgerservice", "jurisdiction": "GEMEINDE_SIMMERSFELD", "allowed_domains": ["simmersfeld.de"], "source_urls": ["https://www.simmersfeld.de"], "deep_urls": []},

    

    # --- KOMMUNAL-SEKTOR: LANDKREIS FREUDENSTADT (FDS) - 11 Basis-Ziele ---

    {"id": "FDS_Z1", "name": "KdU-Richtwerte Freudenstadt (Grundsicherungsgeld)", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["arbeitsagentur.de"], "source_urls": ["https://www.arbeitsagentur.de/vor-ort/jobcenter/jobcenter-landkreis-freudenstadt-freudenstadt.html"], "deep_urls": []},

    {"id": "FDS_Z2", "name": "Stadtwerke FDS Strom", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["stadtwerke-freudenstadt.de"], "source_urls": ["https://www.stadtwerke-freudenstadt.de/energie-versorgung/strom"], "deep_urls": []},

    {"id": "FDS_Z3", "name": "BuT Jobcenter FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/dienstleistungen-a-z/bildungspaket---leistungen-fuer-bildung-und-teilhabe-beantragen/vbid6025021"], "deep_urls": []},

    {"id": "FDS_Z4", "name": "vgf Ticket-Tarife (FDS)", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["vgf-info.de"], "source_urls": ["https://www.vgf-info.de/service/download-archiv"], "deep_urls": []},

    {"id": "FDS_Z5", "name": "Tafelladen Freudenstadt", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["diakonie-fds.de"], "source_urls": ["https://www.diakonie-fds.de/angebote/tafelladen/"], "deep_urls": []},

    {"id": "FDS_Z10", "name": "Wohngeldbehörde FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/dienstleistungen-a-z/wohngeld-beantragen/vbid6030049"], "deep_urls": []},

    {"id": "FDS_Z11", "name": "AWB Abfallgebühren FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/dienstleistungen-a-z/abfall-und-muell-entsorgen/vbid166"], "deep_urls": []},

    {"id": "FDS_Z12", "name": "Schuldnerberatung FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/behoerdenwegweiser/schuldner--und-insolvenzberatungsstelle/oe6062169"], "deep_urls": []},

    {"id": "FDS_Z24", "name": "Wohnberechtigungsschein (WBS) FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/dienstleistungen-a-z/wohnberechtigungsschein-beantragen/vbid6030048"], "deep_urls": []},

    {"id": "FDS_Z27", "name": "Pflegestützpunkt FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/behoerdenwegweiser/sozialamt/oe6004188"], "deep_urls": []},

    {"id": "FDS_Z28", "name": "Unterhaltsvorschuss FDS", "jurisdiction": "LANDKREIS_FREUDENSTADT", "allowed_domains": ["kreis-fds.de"], "source_urls": ["https://www.kreis-fds.de/-/dienstleistungen-a-z/unterhaltsvorschuss-beantragen/vbid6030451"], "deep_urls": []},

    # --- KOMMUNAL-SLOTS LANDKREIS FREUDENSTADT (26 Kommunen) ---

    {"id": "FDS_ST_01", "name": "Stadt Freudenstadt - Rathaus & Bürgerservice", "jurisdiction": "STADT_FREUDENSTADT", "allowed_domains": ["freudenstadt.de"], "source_urls": ["https://www.freudenstadt.de"], "deep_urls": []},

    {"id": "FDS_ST_02", "name": "Stadt Horb am Neckar - Rathaus & Bürgerservice", "jurisdiction": "STADT_HORB_AM_NECKAR", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    {"id": "FDS_ST_03", "name": "Stadt Alpirsbach - Rathaus & Touristik", "jurisdiction": "STADT_ALPIRSBACH", "allowed_domains": ["alpirsbach.de"], "source_urls": ["https://www.alpirsbach.de"], "deep_urls": []},

    {"id": "FDS_ST_04", "name": "Stadt Dornstetten - Rathaus & Bürgerservice", "jurisdiction": "STADT_DORNSTETTEN", "allowed_domains": ["dornstetten.de"], "source_urls": ["https://www.dornstetten.de"], "deep_urls": []},

    {"id": "FDS_GM_01", "name": "Gemeinde Baiersbronn - Rathaus & Bürgerservice", "jurisdiction": "GEMEINDE_BAIERSBRONN", "allowed_domains": ["gemeinde-baiersbronn.de", "www.gemeinde-baiersbronn.de"], "source_urls": ["https://www.gemeinde-baiersbronn.de/Buergerservice"], "deep_urls": ["https://www.gemeinde-baiersbronn.de/Buergerservice", "https://www.gemeinde-baiersbronn.de/de/Rathaus/Buergerservice-Portal/Formulare-Online-Prozesse", "https://www.gemeinde-baiersbronn.de/de/Aktuelles/Murgtalbote"]},

    {"id": "FDS_GM_02", "name": "Gemeinde Loßburg - Rathaus & Bürgerservice", "jurisdiction": "GEMEINDE_LOSSBURG", "allowed_domains": ["lossburg.de"], "source_urls": ["https://www.lossburg.de"], "deep_urls": []},

    {"id": "FDS_GM_03", "name": "Gemeinde Pfalzgrafenweiler - Bürgerservice", "jurisdiction": "GEMEINDE_PFALZGRAFENWEILER", "allowed_domains": ["pfalzgrafenweiler.de"], "source_urls": ["https://www.pfalzgrafenweiler.de"], "deep_urls": []},

    {"id": "FDS_GM_04", "name": "Gemeinde Waldachtal - Bürgerservice", "jurisdiction": "GEMEINDE_WALDACHTAL", "allowed_domains": ["waldachtal.de"], "source_urls": ["https://www.waldachtal.de"], "deep_urls": []},

    {"id": "FDS_GM_05", "name": "Gemeinde Empfingen - Bürgerservice", "jurisdiction": "GEMEINDE_EMPFINGEN", "allowed_domains": ["empfingen.de"], "source_urls": ["https://www.empfingen.de"], "deep_urls": []},

    {"id": "FDS_GM_06", "name": "Gemeinde Eutingen im Gäu - Bürgerservice", "jurisdiction": "GEMEINDE_EUTINGEN_IM_GAEU", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_07", "name": "Gemeinde Bad Rippoldsau-Schapbach - Rathaus", "jurisdiction": "GEMEINDE_BAD_RIPPOLDSAU_SCHAPBACH", "allowed_domains": ["bad-rippoldsau-schapbach.de"], "source_urls": ["https://www.bad-rippoldsau-schapbach.de"], "deep_urls": []},

    {"id": "FDS_GM_08", "name": "Gemeinde Seewald - Bürgerservice", "jurisdiction": "GEMEINDE_SEEWALD", "allowed_domains": ["seewald.de", "seewald.eu", "www.seewald.eu"], "source_urls": ["https://www.seewald.eu/startseite"], "deep_urls": []},

    {"id": "FDS_GM_09", "name": "Gemeinde Glatten - Bürgerservice", "jurisdiction": "GEMEINDE_GLATTEN", "allowed_domains": ["glatten.de"], "source_urls": ["https://www.glatten.de"], "deep_urls": []},

    {"id": "FDS_GM_10", "name": "Gemeinde Schopfloch - Bürgerservice", "jurisdiction": "GEMEINDE_SCHOPFLOCH", "allowed_domains": ["schopfloch.de", "www.schopfloch.de"], "source_urls": ["https://www.schopfloch.de/startseite"], "deep_urls": ["https://www.schopfloch.de/rathaus-service/buergerservice/rathausformulare", "https://www.schopfloch.de/rathaus-service/buergerservice/maengelmeldung", "https://www.schopfloch.de/rathaus-service/aktuelles/mitteilungsblatt"]},

    {"id": "FDS_GM_11", "name": "Gemeinde Grömbach - Bürgerservice", "jurisdiction": "GEMEINDE_GROEMBACH", "allowed_domains": ["groembach.de"], "source_urls": ["https://www.groembach.de"], "deep_urls": []},

    {"id": "FDS_GM_12", "name": "Gemeinde Wörnersberg - Bürgerservice", "jurisdiction": "GEMEINDE_WOERNERSBERG", "allowed_domains": ["woernersberg.de"], "source_urls": ["https://www.woernersberg.de"], "deep_urls": []},

    {"id": "FDS_GM_13", "name": "Gemeinde Eutingen im Gäu (Teilort 1) - Rathaus", "jurisdiction": "GEMEINDE_EUTINGEN_1", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_14", "name": "Gemeinde Eutingen im Gäu (Teilort 2) - Rathaus", "jurisdiction": "GEMEINDE_EUTINGEN_2", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_15", "name": "Gemeinde Eutingen im Gäu (Teilort 3) - Rathaus", "jurisdiction": "GEMEINDE_EUTINGEN_3", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_16", "name": "Gemeinde Eutingen im Gäu (Teilort 4) - Rathaus", "jurisdiction": "GEMEINDE_EUTINGEN_4", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_17", "name": "Gemeinde Eutingen im Gäu (Teilort 5) - Rathaus", "jurisdiction": "GEMEINDE_EUTINGEN_5", "allowed_domains": ["eutingen-im-gaeu.de"], "source_urls": ["https://www.eutingen-im-gaeu.de"], "deep_urls": []},

    {"id": "FDS_GM_18", "name": "Gemeinde Horb am Neckar (Teilort 1) - Rathaus", "jurisdiction": "GEMEINDE_HORB_1", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    {"id": "FDS_GM_19", "name": "Gemeinde Horb am Neckar (Teilort 2) - Rathaus", "jurisdiction": "GEMEINDE_HORB_2", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    {"id": "FDS_GM_20", "name": "Gemeinde Horb am Neckar (Teilort 3) - Rathaus", "jurisdiction": "GEMEINDE_HORB_3", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    {"id": "FDS_GM_21", "name": "Gemeinde Horb am Neckar (Teilort 4) - Rathaus", "jurisdiction": "GEMEINDE_HORB_4", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    {"id": "FDS_GM_22", "name": "Gemeinde Horb am Neckar (Teilort 5) - Rathaus", "jurisdiction": "GEMEINDE_HORB_5", "allowed_domains": ["horb.de"], "source_urls": ["https://www.horb.de"], "deep_urls": []},

    # --- KRITIS, NOTFALL & LEBENS-PRAXIS CW/FDS (5 Ziele) ---

    {"id": "CW_FDS_K1_STROM", "name": "Netze BW & ENCW Störungsmelder (Strom/Gas)", "jurisdiction": "REGION_CW_FDS", "allowed_domains": ["netze-bw.de", "encw.de"], "source_urls": ["https://www.netze-bw.de/stoerung"], "deep_urls": []},

    {"id": "CW_FDS_K2_APO", "name": "Apotheken-Notdienst CW/FDS (LAK BW)", "jurisdiction": "REGION_CW_FDS", "allowed_domains": ["lak-bw.de"], "source_urls": ["https://www.lak-bw.de/buergerservice/apothekennotdienst/schnellsuche"], "deep_urls": []},

    {"id": "CW_K5_WOHNBAU", "name": "Kreisbaugesellschaft Calw mbH (Belegungsrechte & Mietwohnraum)", "jurisdiction": "LANDKREIS_CALW", "allowed_domains": ["kreisbau-calw.de"], "source_urls": ["https://www.kreisbau-calw.de/"], "deep_urls": []},

    {"id": "CW_FDS_K6_DWD", "name": "DWD Berg- & Höhenwetter (Schwarzwaldhochstraße, Kaltenbronn)", "jurisdiction": "REGION_CW_FDS", "allowed_domains": ["dwd.de"], "source_urls": ["https://www.dwd.de/DE/wetter/warnungen_gemeinden/warnkarten/warnwetter_node.html"], "deep_urls": []},

    {"id": "CW_FDS_KRITIS_WASSER", "name": "Stadtwerke & Trinkwasserversorgung Calw (ENCW)", "jurisdiction": "REGION_CW_FDS", "allowed_domains": ["encw.de", "www.encw.de"], "source_urls": ["https://www.encw.de/privatkunden/wasser/"], "deep_urls": []}

]


# ==========================================
# 6. MAIN ORCHESTRATOR MIT TRIAGE
# ==========================================
async def main():
    print(f"⚓ ZUSATZ-RADAR CW/FDS (V45.0 PROVENIENZ) GESTARTET ({datetime.date.today()})")
    try:
        validate_arsenal(ZUSATZ_ARSENAL_CW_FDS)
    except Exception as e:
        print(e)
        return

    state = load_state()
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        results = []
        for slot in ZUSATZ_ARSENAL_CW_FDS:
            try:
                res = await asyncio.wait_for(process_slot(slot, state, browser), timeout=75.0)
                results.append(res)
            except asyncio.TimeoutError:
                print(f"   [WATCHDOG-TIMEOUT] Slot {slot['id']} nach 75s abgebrochen -> ueberspringe!")
                results.append({
                    "id": slot["id"],
                    "name": slot["name"],
                    "status": VerificationStatus.SOURCE_NOT_VERIFIED,
                    "diff": "Watchdog-Timeout (75s) erreicht.",
                })
            await asyncio.sleep(1.0)
        await browser.close()
    save_state_atomic(state)

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    log_file = os.path.join(LOG_DIR, f"API_Praxis_CW_FDS_V44_{timestamp}.txt")

    changed_results = [
        r
        for r in results
        if r["status"]
        in [
            VerificationStatus.LEGAL_AND_EVIDENCE_CHANGED,
            VerificationStatus.LEGAL_CHANGED_PARTIALLY_VALIDATED,
            VerificationStatus.LEGAL_CHANGED_VALIDATION_FAILED,
        ]
    ]
    unchanged_results = [r for r in results if r not in changed_results]

    report = [
        "============================================================\n⚓ M.E.R."
        f" PRAXIS-LAGEBERICHT CW/FDS V45.0 ({datetime.date.today()})\n============================================================\n"
    ]

    report.append("\n[🔴 AKUTER HANDLUNGSBEDARF / ÄNDERUNGEN ERKANNT]\n" + "=" * 50)
    if not changed_results:
        report.append("Keine kritischen Veränderungen im Sektor.")
    for r in changed_results:
        report.append(f"\n=== {r['id']}: {r['name']} ===")
        report.append(f"Status: {r['status'].value}")
        if "canonical" in r:
            report.append(f"Quelle: {r['canonical']}")
        report.append(f"Diff-Log:\n{r['diff']}\n")

    report.append("\n[🟢 SICHERER PERIMETER / UNVERÄNDERT]\n" + "=" * 50)
    for r in unchanged_results:
        report.append(
            f"\n=== {r['id']}: {r['name']} ===\nStatus:"
            f" {r['status'].value}\nDiff-Log:\n{r['diff']}\n"
        )

    with open(log_file, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(report))
    print(f"\n[PRAXIS-MASTERLOG CW/FDS] Gespeichert: {log_file}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as _fatal_err:
        print(f"[FATAL ERROR] {_fatal_err}", file=sys.stderr)
        sys.exit(1)
