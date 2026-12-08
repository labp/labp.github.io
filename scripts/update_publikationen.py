#!/usr/bin/env python3
"""Aktualisiert data/publikationen.json aus dem Google-Scholar-Profil.

Wird monatlich von .github/workflows/publikationen.yml ausgeführt und kann
lokal mit `python3 scripts/update_publikationen.py` gestartet werden.

Optionen (Environment):
  SCHOLAR_USER_ID   Scholar-ID (Default: Lnac2sAAAAAJ)
  SCHOLAR_HTML      Pfad zu einer lokal gespeicherten Scholar-Seite (Offline-Test)
"""

import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

SCHOLAR_USER_ID = os.environ.get("SCHOLAR_USER_ID", "Lnac2sAAAAAJ")
DATEN_DATEI = os.path.join(os.path.dirname(__file__), "..", "data", "publikationen.json")
OHNE_JAHR = "ohne Jahr"
SEITENGROESSE = 100
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
)


def lade_scholar_seite(cstart):
    url = (
        "https://scholar.google.com/citations?user=%s&hl=de&cstart=%d&pagesize=%d&view_op=list_works"
        % (SCHOLAR_USER_ID, cstart, SEITENGROESSE)
    )
    anfrage = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(anfrage, timeout=30) as antwort:
        return antwort.read().decode("utf-8", errors="replace")


def hole_html():
    datei = os.environ.get("SCHOLAR_HTML")
    if datei:
        with open(datei, encoding="utf-8") as f:
            return f.read()

    seiten = []
    cstart = 0
    while True:
        seite = lade_scholar_seite(cstart)
        if "gsc_a_tr" not in seite:
            if cstart == 0:
                raise SystemExit(
                    "Keine Publikationen gefunden (evtl. CAPTCHA oder geänderte Seite)."
                )
            break
        seiten.append(seite)
        if seite.count('class="gsc_a_tr"') < SEITENGROESSE:
            break
        cstart += SEITENGROESSE
        time.sleep(1.5)

    return "\n".join(seiten)


def text(wert):
    wert = re.sub(r"<[^>]+>", "", wert)
    return html.unescape(re.sub(r"\s+", " ", wert)).strip()


def parse_publikationen(seite):
    eintraege = []
    for zeile in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', seite, re.S):
        anker = re.search(
            r'<a[^>]*class="gsc_a_at"[^>]*>(.*?)</a>', zeile, re.S
        )
        if not anker:
            continue
        href = re.search(r'href="([^"]+)"', anker.group(0))
        titel = text(anker.group(1))
        grau = re.findall(r'<div class="gs_gray">(.*?)</div>', zeile, re.S)
        autoren = text(grau[0]) if len(grau) > 0 else ""
        quelle = text(grau[1]) if len(grau) > 1 else ""

        jahr_treffer = re.search(
            r'<td class="gsc_a_y"><span[^>]*>(\d{4})</span>', zeile
        )
        jahr = jahr_treffer.group(1) if jahr_treffer else ""

        if jahr:
            quelle = re.sub(r",\s*" + jahr + r"\s*$", "", quelle).strip()
        quelle = re.sub(r",\s*0\s*$", "", quelle).strip().rstrip(",").strip()

        schola_link = ""
        if href:
            schola_link = "https://scholar.google.com" + html.unescape(href.group(1))

        eintraege.append(
            {
                "jahr": jahr or OHNE_JAHR,
                "autoren": autoren,
                "titel": titel,
                "quelle": quelle,
                "scholar": schola_link,
            }
        )
    return eintraege


def norm(titel):
    titel = titel.lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        titel = titel.replace(alt, neu)
    return re.sub(r"[^a-z0-9]", "", titel)


def lade_bestehende():
    try:
        with open(DATEN_DATEI, encoding="utf-8") as f:
            daten = json.load(f)
    except (OSError, ValueError):
        return {}
    return {norm(p["titel"]): p for p in daten if p.get("titel")}


def openalex_url(titel, jahr):
    """Sucht eine DOI/Verlags-URL; gibt None zurück, wenn nichts passt."""
    try:
        query = urllib.parse.quote(titel)
        url = (
            "https://api.openalex.org/works?search=%s&per-page=5"
            "&select=doi,title,publication_year,primary_location" % query
        )
        anfrage = urllib.request.Request(
            url, headers={"User-Agent": "labp-website/1.0 (mailto:info@labp.de)"}
        )
        with urllib.request.urlopen(anfrage, timeout=20) as antwort:
            treffer = json.load(antwort).get("results", [])
    except Exception:
        return None

    import difflib

    bestes = None
    bester_wert = 0.0
    for kandidat in treffer:
        if not kandidat.get("title"):
            continue
        wert = difflib.SequenceMatcher(None, norm(titel), norm(kandidat["title"])).ratio()
        if jahr.isdigit() and kandidat.get("publication_year"):
            if str(kandidat["publication_year"]) != jahr:
                wert -= 0.15
        if wert > bester_wert:
            bester_wert = wert
            bestes = kandidat
    if bestes and bester_wert >= 0.92:
        return bestes.get("doi") or (bestes.get("primary_location") or {}).get(
            "landing_page_url"
        )
    return None


def quelle_url(eintrag, bestehende):
    alt = bestehende.get(norm(eintrag["titel"]))
    if alt and alt.get("url"):
        return alt["url"]

    arxiv = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})", eintrag["quelle"])
    if arxiv:
        return "https://arxiv.org/abs/" + arxiv.group(1)

    url = openalex_url(eintrag["titel"], eintrag["jahr"])
    if url:
        return url

    return eintrag["scholar"] or None


def main():
    bestehende = lade_bestehende()
    rohdaten = parse_publikationen(hole_html())
    if not rohdaten:
        raise SystemExit("Parsing ergab keine Einträge – Datei wird nicht verändert.")

    ergebnis = []
    neu = 0
    for eintrag in rohdaten:
        alt = bestehende.get(norm(eintrag["titel"]))
        autoren = eintrag["autoren"]
        if alt and ("..." in autoren or "\u2026" in autoren):
            if alt.get("autoren") and len(alt["autoren"]) > len(autoren):
                autoren = alt["autoren"]

        url = quelle_url(eintrag, bestehende)
        if not alt:
            neu += 1
            time.sleep(0.15)

        ergebnis.append(
            OrderedDict(
                [
                    ("jahr", eintrag["jahr"]),
                    ("autoren", autoren),
                    ("titel", eintrag["titel"]),
                    ("quelle", eintrag["quelle"]),
                    ("url", url or ""),
                ]
            )
        )

    ergebnis.sort(
        key=lambda p: (0, -int(p["jahr"])) if p["jahr"].isdigit() else (1, 0)
    )

    with open(DATEN_DATEI, "w", encoding="utf-8") as f:
        json.dump(ergebnis, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print("%d Publikationen geschrieben (%d neu)." % (len(ergebnis), neu))
    return 0


if __name__ == "__main__":
    sys.exit(main())
