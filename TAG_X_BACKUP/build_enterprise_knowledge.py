# -*- coding: utf-8 -*-
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = r"C:\DefconRecht"
OUTPUT_FILE = os.path.join(BASE_DIR, "DEFCON_RECHT_Enterprise_Base.md")

# 8-Ebenen Definition
EBENEN_TITEL = {
    1: "Ebene 1 – Bund (Das normative Fundament: SGB I-XIV, WoGG, BKGG, Bundesgerichte)",
    2: "Ebene 2 – Länder (Föderale Transformationsschicht: Landesrecht, Ausführungsgesetze, Landesregeln)",
    3: "Ebene 3 – Kommunen & Landkreise (Reale Vollzugspraxis: KdU, Satzungen, Gebühren, WBS, Katastrophenschutz)",
    4: "Ebene 4 – Zivile Daseinsvorsorge (Infrastruktur, Notlagen, Kultur, Senioren & Freie Träger)",
    5: "Ebene 5 – Prozessebene (Geschäftsarchitektur: Verwaltungsverfahren, Fristen, Bescheide)",
    6: "Ebene 6 – Daten- & Registerarchitektur (Informationsarchitektur: ZVR, Melderegister, Meldedaten)",
    7: "Ebene 7 – IT-Anwendungs- & Fachinfrastruktur (Technologie: Standards, Vergabe, Gewerbe, Versorgung)",
    8: "Ebene 8 – Identity & Access Management (Frontend: BundID, Rentenzugang, Service-BW Portale)",
}

# Vollstaendige 8-Ebenen-Zuordnung (kein Auffang-Sektor fuer bekannte Slots)
SLOT_ZUORDNUNG = {
    # Ebene 1 – Bund
    "1": 1, "2": 1, "3": 1, "4": 1, "5": 1, "6": 1, "7": 1, "8": 1, "9A": 1, "9B": 1,
    "10A": 1, "10B": 1, "11A": 1, "11B": 1, "15": 1, "16": 1, "19": 1, "20": 1, "21": 1,
    "22": 1, "23": 1, "26": 1, "27": 1, "29": 1, "30": 1, "31": 1,

    # Ebene 2 – Laender
    "14": 2, "18": 2, "Z16": 2, "Z31": 2, "Z32": 2, "Z33": 2, "Z34": 2, "Z37": 2,
    "Z42": 2, "Z46": 2, "Z54": 2, "Z59": 2, "Z60": 2, "Z67": 2, "Z69": 2, "Z70": 2, "Z82": 2,

    # Ebene 3 – Kommunen, Landkreise & Sozialer Wohnbau
    "12A": 3, "12B": 3, "17": 3, "Z1": 3, "Z3": 3, "Z9": 3, "Z10": 3, "Z11": 3,
    "Z19": 3, "Z21": 3, "Z23": 3, "Z24": 3, "Z25": 3, "Z26": 3, "Z28": 3, "Z41": 3, "Z85": 3,
    "PF_K5_WOHNBAU": 3, "CW_K5_WOHNBAU": 3,
    "ENZ_ST_01": 3, "ENZ_ST_02": 3, "ENZ_ST_03": 3, "ENZ_ST_04": 3, "ENZ_ST_05": 3,
    "ENZ_GM_01": 3, "ENZ_GM_02": 3, "ENZ_GM_03": 3, "ENZ_GM_04": 3, "ENZ_GM_05": 3,
    "ENZ_GM_06": 3, "ENZ_GM_07": 3, "ENZ_GM_08": 3, "ENZ_GM_09": 3, "ENZ_GM_10": 3,
    "ENZ_GM_11": 3, "ENZ_GM_12": 3, "ENZ_GM_13": 3, "ENZ_GM_14": 3, "ENZ_GM_15": 3,
    "ENZ_GM_16": 3, "ENZ_GM_17": 3, "ENZ_GM_18": 3, "ENZ_GM_19": 3, "ENZ_GM_20": 3,
    "ENZ_GM_21": 3, "ENZ_GM_22": 3, "ENZ_GM_23": 3,
    "CW_Z1": 3, "CW_Z3": 3, "CW_Z10": 3, "CW_Z11": 3, "CW_Z24": 3, "CW_Z28": 3,
    "FDS_Z1": 3, "FDS_Z3": 3, "FDS_Z10": 3, "FDS_Z11": 3, "FDS_Z24": 3, "FDS_Z28": 3,
    "CW_ST_01": 3, "CW_ST_02": 3, "CW_ST_03": 3, "CW_ST_04": 3, "CW_ST_05": 3,
    "CW_ST_06": 3, "CW_ST_07": 3, "CW_ST_08": 3, "CW_ST_09": 3, "CW_ST_10": 3,
    "CW_GM_01": 3, "CW_GM_02": 3, "CW_GM_03": 3, "CW_GM_04": 3, "CW_GM_05": 3,
    "CW_GM_06": 3, "CW_GM_07": 3, "CW_GM_08": 3, "CW_GM_09": 3, "CW_GM_10": 3,
    "CW_GM_11": 3, "CW_GM_12": 3, "CW_GM_13": 3, "CW_GM_14": 3, "CW_GM_15": 3,
    "FDS_ST_01": 3, "FDS_ST_02": 3, "FDS_ST_03": 3, "FDS_ST_04": 3,
    "FDS_GM_01": 3, "FDS_GM_02": 3, "FDS_GM_03": 3, "FDS_GM_04": 3, "FDS_GM_05": 3,
    "FDS_GM_06": 3, "FDS_GM_07": 3, "FDS_GM_08": 3, "FDS_GM_09": 3, "FDS_GM_10": 3,
    "FDS_GM_11": 3, "FDS_GM_12": 3, "FDS_GM_13": 3, "FDS_GM_14": 3, "FDS_GM_15": 3,
    "FDS_GM_16": 3, "FDS_GM_17": 3, "FDS_GM_18": 3, "FDS_GM_19": 3, "FDS_GM_20": 3,
    "FDS_GM_21": 3, "FDS_GM_22": 3,

    # Ebene 4 – Zivile Daseinsvorsorge, Soziales & Notlagen
    "25": 4, "Z5": 4, "Z7": 4, "Z8": 4, "Z12": 4, "Z13": 4, "Z14": 4, "Z15": 4, "Z17": 4,
    "Z18": 4, "Z20": 4, "Z22": 4, "Z27": 4, "Z50": 4, "Z52": 4, "Z53": 4, "Z57": 4,
    "Z58": 4, "Z83": 4,
    "CW_Z5": 4, "CW_Z12": 4, "CW_Z27": 4, "FDS_Z5": 4, "FDS_Z12": 4, "FDS_Z27": 4,
    "PF_ENZ_K2_APO": 4, "CW_FDS_K2_APO": 4, "BW_KRITIS_K4_LEBENSMITTEL": 4,
    "PF_ENZ_K6_DWD": 4, "CW_FDS_K6_DWD": 4,
    "PF_SOZ_01": 4, "PF_SOZ_02": 4, "PF_SOZ_03": 4, "PF_SOZ_04": 4, "PF_SOZ_05": 4,
    "PF_SOZ_06": 4, "PF_SOZ_07": 4, "PF_SOZ_08": 4, "PF_SOZ_09": 4, "PF_SOZ_10": 4,
    "PF_SOZ_11": 4, "PF_SOZ_12": 4, "PF_SOZ_13": 4, "PF_SOZ_14": 4, "PF_SOZ_15": 4,
    "PF_SOZ_16": 4, "PF_SOZ_17": 4, "PF_SOZ_18": 4, "PF_SOZ_19": 4, "PF_SOZ_20": 4,
    "PF_SOZ_21": 4, "PF_SOZ_22": 4,

    # Ebene 5 – Prozessebene
    "13": 5, "24": 5, "Z29": 5, "Z30": 5, "Z40": 5, "Z45": 5, "Z47": 5, "Z51": 5,
    "Z56": 5, "Z62": 5, "Z84": 5, "Z86": 5,

    # Ebene 6 – Daten- & Registerarchitektur
    "28": 6, "Z36": 6, "Z65": 6, "Z79": 6, "Z80": 6, "Z81": 6,

    # Ebene 7 – IT-Anwendungs-, Fach- & Versorgungsinfrastruktur
    "Z2": 7, "Z4": 7, "Z35": 7, "Z38": 7, "Z39": 7, "Z43": 7, "Z44": 7, "Z64": 7,
    "Z66": 7, "Z68": 7, "Z71": 7, "Z72": 7, "Z73": 7, "Z74": 7, "Z75": 7, "Z76": 7,
    "Z77": 7, "Z78": 7, "32": 7, "33": 7, "CW_Z2": 7, "CW_Z4": 7, "FDS_Z2": 7, "FDS_Z4": 7,
    "PF_ENZ_K1_STROM": 7, "CW_FDS_K1_STROM": 7, "BW_KRITIS_K3_CYBER": 7, "CW_FDS_KRITIS_WASSER": 7,

    # Ebene 8 – Identity & Access Management
    "Z6": 8, "Z48": 8, "Z49": 8, "Z55": 8, "Z61": 8, "Z63": 8, "Z87": 8, "Z88": 8,
    "Z89": 8, "Z90": 8, "Z91": 8, "Z92": 8,
}

# Bekannte Service-BW-Duplikat-Slots (Z83 bleibt erhalten wegen Nothilfe-SMS-Nummern)
DUPLICATE_SLOTS = {"Z82", "Z84", "Z85", "Z86"}

# Harte Qualitaets-Gatekeeper-Filter gegen Scraping-Muell & Altlasten
NOISE_PATTERNS = [
    (
        "Impressum/USt-ID",
        re.compile(r"(§\s*27\s*a\s*umsatzsteuer|§\s*27a\s*ustg|umsatzsteuer-identifikationsnummer)", re.I),
    ),
    (
        "Cookie/DSGVO-Website-Tracking",
        re.compile(
            r"(cookie-richtlinie|cookie-ablauffrist|hwdatenschutz_cookie|readspeaker|alangu|"
            r"netzmonitor|server-log-daten|speicherung einer ip-adresse|ip-adressen|video-inhalte|"
            r"youtube-dienste|online-formulare.*dsgvo|dsgvo.*online-formulare|"
            r"automatische löschung erfolgt nach 180 tagen|einwilligungs-cookies|"
            r"datenschutz-speicherfrist|datenschutz-löschfrist)",
            re.I,
        ),
    ),
    (
        "Ministeriums-Freigabevermerk",
        re.compile(r"(freigabevermerk|freigabedatum der informationen|aktualisierungsdatum der informationen)", re.I),
    ),
    (
        "Website-Meta/Support/Haftungsausschluss",
        re.compile(r"(supportzeiten juris|es erfolgt keine rechtsberatung|bekanntmachungsverzeichnis baden-württemberg)", re.I),
    ),
    (
        "Service-BW-Teaser-Huelse",
        re.compile(
            r"(in dieser lebenslage finden sie|auf den folgenden seiten finden sie|"
            r"hier finden sie einen überblick|hier erhalten sie umfangreiche informationen|"
            r"vor, während und nach der heirat sind viele formalitäten|"
            r"grundlegende informationen zur heim- und nutztierhaltung|"
            r"in diesem portal können sie im bereich öffentliche ausschreibungen|"
            r"was es beim neubau, bei der errichtung, änderung)",
            re.I,
        ),
    ),
    (
        "Kommunal-Beifang/Abgelaufene-Meldungen",
        re.compile(
            r"(playmobil|heimatbücher|bezugspreis mitteilungsblatt|geschwindigkeitsdisplays|"
            r"friedhofswasser|wasser auf den friedhöfen|wasserzähler|kundenselbstablesung|"
            r"zählerablesung|wärmeplanungsgesetz|wärmeplanung|200-jähriges bestehen des marktrechts|"
            r"flurbereinigung|stellenanzeige|stellenausschreibung|sanierung turn- und schwimmhalle|"
            r"urbanfotografie|spendenmitteilung|spendenbetrag|spende sparkasse|spende firma|"
            r"sitzungsbericht|abfuhrplan 2027|lärmaktionsplan|bürgermeisterwahl|wählerverzeichnis|"
            r"landessanierungsprogramm 2014|trennsystem freudenstädter|vollsperrung der|"
            r"verkehrsfreigabe l571|wasserentnahmeverbot|beschränkung der entnahme von wasser|"
            r"schließung rentenservice|4\.\s*rate der grundsteuer|studierenden-aktion|"
            r"projektaufruf enzkreis)",
            re.I,
        ),
    ),
    (
        "Veraltete-UVG-2022-Saetze",
        re.compile(r"(stand\s*01\.01\.2022|177\s*€\s*monatlich\s*für\s*kinder)", re.I),
    ),
    (
        "Abgelaufener-Einsatztermin-2023",
        re.compile(r"(31\.08\.2023|1\.\s*september,?\s*2023)", re.I),
    ),
]

WO_KATASTROPHENSCHUTZ = """## [WO-KATS] Notfalltreffpunkte (NFTP) & Katastrophenschutz CW / FDS
- **Konzept & Definition:** Offizielle Anlaufstellen („Notfall-Leuchttürme“) bei langanhaltendem Stromausfall (Blackout), Ausfall der Telekommunikation und Evakuierungen.
- **Kernleistungen vor Ort:** Absetzen von Notrufen an Rettungsleitstellen, Erste-Hilfe-Leistung, Ausgabe von Lageinformationen, Notstromversorgung und Ausleuchtung.
- **Kennzeichnung:** Landesweit einheitliches blaues Hinweisschild (Symbol: Haus mit zwei Personen).
- **Landesportal & Leitfaden:** https://www.notfalltreffpunkt-bw.de/

### Standorte Landkreis Calw
- **Calw (Kernstadt):** Zentrales Feuerwehrgerätehaus Calw (vollständiges Musterausstattungsset).
- **Nagold:** Feuerwehr Nagold (direkte Koppelung an die örtliche Feuerwehrstruktur).
- **Ebhausen:** Gemeindehalle Ebhausen.
- **Weitere ausgestattete Kommunen:** Altensteig, Bad Teinach-Zavelstein, Egenhausen, Simmozheim, Wildberg sowie 7 weitere Kreisgemeinden (über 15 Kommunen im Ausbau).

### Standorte Landkreis Freudenstadt
- **Freudenstadt & Horb am Neckar:** Dezentrale Koppelung an Feuerwehrhäuser und zentrale Hallen in den Kernstädten und Teilorten zur Sicherung von Notstrom und Funkverbindungen.
- **Flächendeckende Teilorte:** Primäre Anlaufstellen an den Feuerwehrhäusern der jeweiligen Gemeinden.
"""

WO_REGIONAL_LIFE = """## [WO-LIFE] Regionales Leben, Senioren & Barrierefreie Teilhabe CW / FDS

### Sektor Landkreis Calw
- **Veranstaltungen & Termine:**
  - Stadt Calw: https://www.calw.de/veranstaltungskalender sowie https://www.calw.de/kultur/veranstaltungen
  - Landkreis Calw (Kultur & Feste): https://www.kreis-calw.de/Freizeit-Kultur/Kultur-Brauchtum-und-Feste/
  - Aktuelle Events Übersicht: https://www.kreis-calw.de/Freizeit-Kultur/Aktuelle-Veranstaltungen/
- **Freizeit, Natur & Kultur:**
  - Freizeitportal: https://www.kreis-calw.de/Freizeit-Kultur/
  - Freizeit-Highlights: https://www.kreis-calw.de/Freizeit-Kultur/Freizeit-Highlights/
  - Naturerlebnisse: https://www.kreis-calw.de/Freizeit-Kultur/Naturerlebnisse-im-Landkreis-Calw
- **Senioren, Betreuung & Soziales:**
  - Kreisseniorenrat Calw e.V.: https://www.kreisseniorenratcalw.de/
  - Stadtseniorenrat Calw e.V.: https://www.calw.de/attraktionen/stadtseniorenrat-calw-e.-v.-a4d2f23423
  - DRK Seniorenausflüge Calw: https://www.drk-kv-calw.de/angebote/wohnen-und-betreuung/seniorenausfluege.html
  - Soziale Angebotskarte & Wegweiser: https://www.kreis-calw.de/soziale-angebotskarte
- **Barrierefreiheit:**
  - Barrierefreie Führungen Calw/Hirsau: https://www.schwarzwald-tourismus.info/attraktionen/barrierefreie-fuehrungen-durch-calw-und-hirsau-fee2a7929d
  - Erklärung Barrierefreiheit Kreis Calw: https://www.kreis-calw.de/Schnellnavigation/Barrierefreiheit/

### Sektor Landkreis Freudenstadt
- **Veranstaltungen & Termine:**
  - Stadt Freudenstadt: https://www.freudenstadt.de/de/Tourismus/Veranstaltungen/Veranstaltungskalender
  - Landkreis Freudenstadt: https://www.kreis-fds.de/aktuelles/veranstaltungen sowie https://www.kreis-fds.de/2960162
- **Freizeit & Natur:**
  - Tourismus & Freizeit: https://www.kreis-fds.de/unser-kreis/freizeit-und-natur
  - Ausflugsziele im Landkreis: https://www.kreis-fds.de/unser-kreis/freizeit-und-natur/ausflugsziele
- **Senioren & Teilhabe:**
  - Kreisseniorenrat Freudenstadt: https://ksr-freudenstadt.de/
  - Seniorenwegweiser KSR (Wohnen/Pflege): https://ksr-freudenstadt.de/wegweiser-begegnung-wohnen-pflege/
  - Seniorentermine: https://ksr-freudenstadt.de/termine/
  - Städtische Angebote: https://www.freudenstadt.de/senioren
  - Sozialamt / Teilhabe Behördenwegweiser: https://www.kreis-fds.de/-/behoerdenwegweiser/sozialamt/oe6004188
- **Barrierefreiheit & Wohnen:**
  - Barrierefreie geführte Spaziergänge: https://ksr-freudenstadt.de/serien/barrierefreie-gefuehrte-spaziergaenge/
  - Barrierefreies Wohnen / Wohnberatung LRA FDS: https://www.kreis-fds.de/-/dienstleistungen-a-z/wohnberatung---barrierefreies-wohnen-fuer-aeltere-und-behinderte-menschen/vbid6026581
  - Barrierefreier Urlaub Outdooractive FDS: https://www.outdooractive.com/de/barrierefreie-ausflugstipps/freudenstadt/barrierefreier-urlaub-im-landkreis-freudenstadt/202376960/
  - Barrierefreie Stadt Freudenstadt: https://www.freudenstadt.de/barrierefrei

### Regional übergreifend
- **Kultursommer Nordschwarzwald:** https://kultursommer.nordschwarzwald.de/
"""

Z90_DRV_2026_BLOCK = """## [Z90_DRV_2026] Sektor Z90_DRV_2026
| Norm / AZ | Wert / Parameter | Kontext / Detail |
| :--- | :--- | :--- |
| **DRV-Pressemitteilung 07.10.2026 / § 109 SGB VI** | Ab dem 55. Lebensjahr alle 3 Jahre (sowie jederzeit auf Antrag) | Automatischer Versand der grundlegend überarbeiteten neuen Rentenauskunft mit tabellarischer Übersicht zum regulären und vorgezogenen Rentenbeginn sowie zur Erfüllung der Mindestversicherungszeiten. |
| **Netto-Renten-Transparenz (KVdR / PVdR)** | Ausweisung der Kranken- und Pflegeversicherungsbeiträge | Direkte Berechnung der auf die Rente anfallenden Beiträge zur Kranken- und Pflegeversicherung zur realistischen Einschätzung des monatlichen Netto-Auszahlungsbetrags. |
| **Kontenklärungs-Wächter (§ 149 SGB VI)** | Markierung ungeklärter Lücken im Versicherungsverlauf | Konkreter Hinweis auf ungeklärte Zeiträume im Versicherungskonto mit Aufruf zur Kontenklärung für eine korrekte und schnelle Rentenberechnung. |
| **Kostenfreiheit & Verbraucherschutz** | 0,00 Euro (kostenlos über DRV-Online-Services / 0800 1000 4800) | Kostenlose Anforderung unabhängig vom Lebensalter über das DRV-Kundenportal, elektronische Zustellung und Digitale Rentenübersicht; keine kostenpflichtigen Dienstleister erforderlich. |
"""


def clean_encoding(text):
    if not isinstance(text, str):
        return str(text)
    try:
        return text.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def sanitize_cell(text):
    text = clean_encoding(text)
    text = re.sub(r"[\r\n]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = text.replace("|", " / ")
    return text


def apply_gatekeeper(slot_id, norm, val, ctx, stats):
    """Prueft, filtert und normalisiert einzelne Claims."""
    norm = sanitize_cell(norm)
    val = sanitize_cell(val)
    ctx = sanitize_cell(ctx)

    if not norm and not val:
        stats["dropped"]["Leerer-Eintrag"] += 1
        return None

    combined = f"{norm} || {val} || {ctx}"

    # 1. Harter Muell- & Altlasten-Filter
    for reason, pattern in NOISE_PATTERNS:
        if pattern.search(combined):
            stats["dropped"][reason] += 1
            return None

    # 2. Gezielte fachliche Korrekturen (Audit-Befunde Dezember 2026)
    corrected = False

    if slot_id == "19" and norm == "§ 13 BGB" and "widerrufsfrist" in ctx.lower():
        norm = "§§ 355, 312g BGB (i.V.m. § 13 BGB)"
        corrected = True

    if slot_id == "21" and "urlaub muss am stück gewährt werden" in val.lower():
        norm = "§ 7 Abs. 2 BUrlG"
        val = (
            "Urlaub ist grundsätzlich zusammenhängend zu gewähren, es sei denn, "
            "dringende betriebliche oder persönliche Gründe erfordern eine Teilung; "
            "ein Urlaubsteil muss mindestens 12 aufeinanderfolgende Werktage (2 Wochen bei 6-Tage-Woche) umfassen."
        )
        corrected = True

    if slot_id == "Z89" and "20.763,75" in val and "2025" in ctx:
        ctx = "Hinzuverdienstgrenze für die Rente wegen voller Erwerbsminderung ab 01.01.2026 (korrigiert; 2025 galt ein niedrigerer Wert)"
        corrected = True

    if slot_id == "Z65" and "grundsicherung" in norm.lower() and "passrecht" in norm.lower():
        norm = "Passgesetz (PassG)"
        corrected = True

    if slot_id == "12A" and ("bürgergeld" in val.lower() or "karrenzzeit" in val.lower()):
        val = re.sub(r"Bürgergeld", "Grundsicherungsgeld (SGB II, ehem. Bürgergeld)", val, flags=re.I)
        val = re.sub(r"Karrenzzeit", "Karenzzeit", val, flags=re.I)
        if "1,5" not in val and "eineinhalb" not in val.lower():
            val += " [Korrektur-Hinweis: Seit 01.07.2026 Deckelung auf max. 1,5-fache angemessene KdU gem. § 22 Abs. 1 Satz 6 SGB II]"
        ctx = re.sub(r"Bürgergeld", "Grundsicherungsgeld (SGB II)", ctx, flags=re.I)
        corrected = True

    if "hartz 4" in norm.lower() or "hartz iv" in norm.lower():
        norm = "Grundsicherung für Arbeitsuchende (SGB II – Grundsicherungsgeld)"
        corrected = True

    if "arbeitslosengeld ii" in val.lower() and "grundsicherungsgeld" not in val.lower():
        val = re.sub(r"Arbeitslosengeld II", "Grundsicherungsgeld (ehem. Bürgergeld/ALG II)", val, flags=re.I)
        corrected = True

    if slot_id in ("Z30", "Z48", "FDS_Z27"):
        if norm.lower() == "bürgergeld":
            norm = "SGB II – Grundsicherungsgeld (ehem. Bürgergeld)"
            corrected = True
        if "bürgergeld" in val.lower() and "grundsicherungsgeld" not in val.lower():
            val = re.sub(r"Bürgergeld", "Grundsicherungsgeld (ehem. Bürgergeld)", val, flags=re.I)
            corrected = True
        if "bürgergeld" in ctx.lower() and "grundsicherungsgeld" not in ctx.lower():
            ctx = re.sub(r"Bürgergeld", "Grundsicherungsgeld (ehem. Bürgergeld)", ctx, flags=re.I)
            corrected = True

    if "erziehungsgeld" in val.lower():
        val = re.sub(r"Erziehungsgeld", "Elterngeld (BEEG, ehem. Erziehungsgeld)", val, flags=re.I)
        corrected = True

    if "grunsicherungsleistungen" in val.lower():
        val = re.sub(r"Grunsicherungsleistungen", "Grundsicherungsleistungen", val, flags=re.I)
        corrected = True

    if norm.lower().startswith("http://") or norm.lower().startswith("https://"):
        norm = f"Service-BW Lebenslage ({slot_id})"
        corrected = True

    if corrected:
        stats["corrected"] += 1

    return (norm, val, ctx)


def parse_claims_from_slot(slot_id, slot_obj, stats):
    claims = []
    if not isinstance(slot_obj, dict):
        return claims

    raw_claims = slot_obj.get("claims", [])
    seen_in_slot = set()

    if isinstance(raw_claims, list):
        for c in raw_claims:
            if not isinstance(c, dict):
                continue
            stats["raw_total"] += 1
            norm = c.get("norm", "")
            val = c.get("extracted_value") or c.get("wert") or ""
            ctx = c.get("context") or c.get("kontext") or ""
            checked = apply_gatekeeper(slot_id, norm, val, ctx, stats)
            if not checked:
                continue
            dedup_key = (checked[0].lower(), checked[1].lower())
            if dedup_key in seen_in_slot:
                stats["dropped"]["Dublette-im-Slot"] += 1
                continue
            seen_in_slot.add(dedup_key)
            claims.append(checked)
    return claims


def build():
    state_files = [
        os.path.join(BASE_DIR, "radar_state_v44.json"),
        os.path.join(BASE_DIR, "radar_state_zusatz_v44.json"),
        os.path.join(BASE_DIR, "radar_state_cw_fds_v44.json"),
    ]

    ebenen_katalog = {i: [] for i in range(1, 9)}
    auffang_becken = []
    stats = {
        "raw_total": 0,
        "kept_total": 0,
        "corrected": 0,
        "skipped_duplicate_slots": 0,
        "dropped": Counter(),
    }

    for s_path in state_files:
        if not os.path.exists(s_path):
            print(f"[WARNUNG] Datei nicht gefunden: {s_path}")
            continue

        try:
            with open(s_path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
        except Exception as e:
            print(f"[WARNUNG] Fehler beim Lesen von {s_path}: {e}")
            continue

        if not isinstance(data, dict):
            continue

        for raw_slot, content in data.items():
            slot_id = str(raw_slot).replace("slot_", "").replace("cw_fds_", "").replace("praxis_", "").strip()

            if slot_id in DUPLICATE_SLOTS:
                stats["skipped_duplicate_slots"] += 1
                continue

            extracted = parse_claims_from_slot(slot_id, content, stats)
            if not extracted:
                continue

            target_ebene = SLOT_ZUORDNUNG.get(slot_id)
            slot_name = f"Sektor {slot_id}"
            if isinstance(content, dict) and "name" in content:
                slot_name = sanitize_cell(content["name"])

            item = (slot_id, slot_name, extracted)
            stats["kept_total"] += len(extracted)

            if target_ebene:
                ebenen_katalog[target_ebene].append(item)
            else:
                auffang_becken.append(item)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    md = []
    md.append("# DEFCON RECHT – Enterprise Edition (Systematische Rechts- & Praxisbasis 2026)")
    md.append(f"> Stand: {timestamp} | Multi-Level-Architektur: 8 Ebenen (Bund, Länder, Kommunen, Daseinsvorsorge & IT)")
    md.append("> Qualitäts-Status: Gatekeeper V2.0 aktiv | 100 % Air-Gap geschützt (Keine privaten Chroniken / Mandantentrennung aktiv)\n")

    for e_idx in range(1, 9):
        md.append(f"# === {EBENEN_TITEL[e_idx]} ===\n")
        slots_in_ebene = ebenen_katalog[e_idx]

        if e_idx == 3:
            md.append(WO_KATASTROPHENSCHUTZ)
        elif e_idx == 4:
            md.append(WO_REGIONAL_LIFE)

        if not slots_in_ebene and e_idx not in (3, 4, 8):
            md.append("_Derzeit keine aktiven Scans in dieser Ebene hinterlegt._\n")
            continue

        z90_injected = False
        for s_id, s_name, claims in slots_in_ebene:
            if e_idx == 8 and s_id == "Z91" and not z90_injected:
                md.append(Z90_DRV_2026_BLOCK)
                z90_injected = True

            md.append(f"## [{s_id}] {s_name}")
            md.append("| Norm / AZ | Wert / Parameter | Kontext / Detail |")
            md.append("| :--- | :--- | :--- |")
            for norm, val, ctx in claims:
                md.append(f"| **{norm}** | {val} | {ctx} |")
            md.append("")

        if e_idx == 8 and not z90_injected:
            md.append(Z90_DRV_2026_BLOCK)

    if auffang_becken:
        md.append("# === Auffang-Sektor (Dynamische Erweiterungen / Neue Slots) ===\n")
        for s_id, s_name, claims in auffang_becken:
            md.append(f"## [{s_id}] {s_name}")
            md.append("| Norm / AZ | Wert / Parameter | Kontext / Detail |")
            md.append("| :--- | :--- | :--- |")
            for norm, val, ctx in claims:
                md.append(f"| **{norm}** | {val} | {ctx} |")
            md.append("")

    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(md))

    dropped_total = sum(stats["dropped"].values())
    print("============================================================")
    print(f"[SUCCESS] Enterprise Knowledge-Base V2.0 generiert: {OUTPUT_FILE}")
    print(f"Gepruefte Roh-Claims:          {stats['raw_total']}")
    print(f"Sauber uebernommen:            {stats['kept_total']}")
    print(f"Davon fachlich korrigiert:     {stats['corrected']}")
    print(f"Ausgefilterte Muell-Claims:    {dropped_total}")
    print(f"Uebersprungene Duplikat-Slots: {stats['skipped_duplicate_slots']}")
    print(f"Verbleibend im Auffang-Sektor: {len(auffang_becken)} Slots")
    if dropped_total > 0:
        print("--- Filter-Aufschluesselung ---")
        for reason, cnt in stats["dropped"].most_common():
            print(f"  - {reason}: {cnt}")
    print("============================================================")


if __name__ == "__main__":
    build()
