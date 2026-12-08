#!/usr/bin/env python3
"""Aktualisiert data/publikationen.json aus dem Google-Scholar-Profil.

Wird monatlich von .github/workflows/publikationen.yml ausgeführt und kann
lokal mit `python3 scripts/update_publikationen.py` gestartet werden.

Datenquellen (Reihenfolge):
  1. SerpAPI (engine=google_scholar_author) – zuverlässig aus GitHub Actions,
     benötigt das Environment SERPAPI_KEY (Repo-Secret).
  2. Direkter Abruf von scholar.google.com – funktioniert lokal, wird von
     GitHub-Runnern aber meist mit HTTP 403 blockiert.
  3. Ohne erreichbare Scholar-Quelle bleibt die Datei unverändert (Exit 0).
     Optional kann mit OPENALEX_FALLBACK=1 ein Merge-Fallback aktiviert werden:
     bestehende Einträge bleiben unverändert, nur neue, noch nicht enthaltene
     Arbeiten werden ergänzt (Abgleich über Titel/Jahr).

Optionen (Environment):
  SERPAPI_KEY           API-Key für SerpAPI (optional)
  SCHOLAR_USER_ID       Scholar-ID (Default: Lnac2sAAAAAJ)
  SCHOLAR_HTML          Pfad zu einer lokal gespeicherten Scholar-Seite (Offline-Test)
  OPENALEX_AUTHOR_ID    OpenAlex-Autoren-ID (Default: A5002380550)
  OPENALEX_FALLBACK     "1" aktiviert den OpenAlex-Merge-Fallback
"""

import difflib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict

SCHOLAR_USER_ID = os.environ.get("SCHOLAR_USER_ID", "Lnac2sAAAAAJ")
OPENALEX_AUTHOR_ID = os.environ.get("OPENALEX_AUTHOR_ID", "A5002380550")
DATEN_DATEI = os.path.join(os.path.dirname(__file__), "..", "data", "publikationen.json")
OHNE_JAHR = "ohne Jahr"
SEITENGROESSE = 100
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0"
)


class ScholarNichtErreichbar(Exception):
    pass


# ---------------------------------------------------------------- Scholar

def lade_scholar_seite(cstart):
    url = (
        "https://scholar.google.com/citations?user=%s&hl=de&cstart=%d&pagesize=%d&view_op=list_works"
        % (SCHOLAR_USER_ID, cstart, SEITENGROESSE)
    )
    anfrage = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "de-DE,de;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            return antwort.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as fehler:
        raise ScholarNichtErreichbar(
            "Google Scholar antwortet mit HTTP %s (%s)." % (fehler.code, fehler.reason)
        ) from fehler
    except OSError as fehler:
        raise ScholarNichtErreichbar("Google Scholar nicht erreichbar: %s" % fehler) from fehler


def hole_scholar_html():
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
                raise ScholarNichtErreichbar(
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


def parse_scholar_seite(seite):
    eintraege = []
    for zeile in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', seite, re.S):
        anker = re.search(r'<a[^>]*class="gsc_a_at"[^>]*>(.*?)</a>', zeile, re.S)
        if not anker:
            continue
        href = re.search(r'href="([^"]+)"', anker.group(0))
        titel = text(anker.group(1))
        grau = re.findall(r'<div class="gs_gray">(.*?)</div>', zeile, re.S)
        autoren = text(grau[0]) if len(grau) > 0 else ""
        quelle = text(grau[1]) if len(grau) > 1 else ""

        jahr_treffer = re.search(r'<td class="gsc_a_y"><span[^>]*>(\d{4})</span>', zeile)
        jahr = jahr_treffer.group(1) if jahr_treffer else ""

        if jahr:
            quelle = re.sub(r",\s*" + jahr + r"\s*$", "", quelle).strip()
        quelle = re.sub(r",\s*0\s*$", "", quelle).strip().rstrip(",").strip()

        scholar_link = ""
        if href:
            scholar_link = "https://scholar.google.com" + html.unescape(href.group(1))

        eintraege.append(
            {
                "jahr": jahr or OHNE_JAHR,
                "autoren": autoren,
                "titel": titel,
                "quelle": quelle,
                "scholar": scholar_link,
            }
        )
    return eintraege


# ---------------------------------------------------------------- SerpAPI

def hole_serpapi(api_key):
    eintraege = []
    start = 0
    while True:
        parameter = urllib.parse.urlencode(
            {
                "engine": "google_scholar_author",
                "author_id": SCHOLAR_USER_ID,
                "hl": "de",
                "num": SEITENGROESSE,
                "start": start,
                "api_key": api_key,
            }
        )
        anfrage = urllib.request.Request(
            "https://serpapi.com/search.json?" + parameter,
            headers={"User-Agent": USER_AGENT},
        )
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                daten = json.load(antwort)
        except (OSError, ValueError) as fehler:
            raise ScholarNichtErreichbar("SerpAPI-Abruf fehlgeschlagen: %s" % fehler) from fehler

        if daten.get("error"):
            raise ScholarNichtErreichbar("SerpAPI-Fehler: %s" % daten["error"])

        artikel = daten.get("articles") or []
        if not artikel:
            break

        for artikel_daten in artikel:
            jahr = str(artikel_daten.get("year") or "")
            quelle = (artikel_daten.get("publication") or "").strip()
            if jahr:
                quelle = re.sub(r",\s*" + jahr + r"\s*$", "", quelle).strip()
            eintraege.append(
                {
                    "jahr": jahr or OHNE_JAHR,
                    "autoren": (artikel_daten.get("authors") or "").strip(),
                    "titel": (artikel_daten.get("title") or "").strip(),
                    "quelle": quelle,
                    "scholar": artikel_daten.get("link") or "",
                }
            )

        if len(artikel) < SEITENGROESSE:
            break
        start += SEITENGROESSE
        time.sleep(1.0)

    if not eintraege:
        raise ScholarNichtErreichbar("SerpAPI lieferte keine Artikel.")
    return eintraege


# ---------------------------------------------------------------- Hilfen

def norm(titel):
    titel = (titel or "").lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        titel = titel.replace(alt, neu)
    return re.sub(r"[^a-z0-9]", "", titel)


def lade_bestehende_liste():
    try:
        with open(DATEN_DATEI, encoding="utf-8") as f:
            daten = json.load(f)
    except (OSError, ValueError):
        return []
    return [p for p in daten if p.get("titel")]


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


def quelle_url(eintrag, bestehende_map):
    alt = bestehende_map.get(norm(eintrag["titel"]))
    if alt and alt.get("url"):
        return alt["url"]

    arxiv = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})", eintrag["quelle"])
    if arxiv:
        return "https://arxiv.org/abs/" + arxiv.group(1)

    url = openalex_url(eintrag["titel"], eintrag["jahr"])
    if url:
        return url

    return eintrag["scholar"] or None


# ---------------------------------------------------------------- OpenAlex-Fallback

def kurzname(name):
    teile = name.split()
    if not teile:
        return ""
    partikeln = {"von", "van", "de", "der", "den", "zu", "zur", "zum", "del", "della", "da", "di", "la", "le"}
    schnitt = 1
    for index, teil in enumerate(teile[1:], start=1):
        if teil.lower() in partikeln:
            schnitt = index
            break
    vornamen = teile[:schnitt]
    nachname = " ".join(teile[schnitt:])
    initialen = "".join(stueck[0] for token in vornamen for stueck in token.split("-") if stueck)
    return (initialen + " " + nachname).strip()


def openalex_eintraege():
    url = (
        "https://api.openalex.org/works?filter=author.id:%s&per-page=200"
        "&sort=publication_year:desc"
        "&select=id,doi,title,publication_year,authorships,primary_location,biblio"
        % OPENALEX_AUTHOR_ID
    )
    anfrage = urllib.request.Request(
        url, headers={"User-Agent": "labp-website/1.0 (mailto:info@labp.de)"}
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=30) as antwort:
            werken = json.load(antwort).get("results", [])
    except (OSError, ValueError) as fehler:
        raise SystemExit("OpenAlex-Abruf fehlgeschlagen: %s" % fehler) from fehler

    eintraege = []
    for werk in werken:
        titel = (werk.get("title") or "").strip()
        if not titel:
            continue
        quellen_name = ((werk.get("primary_location") or {}).get("source") or {}).get(
            "display_name"
        ) or ""
        biblio = werk.get("biblio") or {}
        quelle = quellen_name
        if biblio.get("volume"):
            quelle = (quelle + " " + biblio["volume"]).strip()
        if biblio.get("issue"):
            quelle += " (%s)" % biblio["issue"]
        seiten = ""
        if biblio.get("first_page"):
            seiten = biblio["first_page"]
            if biblio.get("last_page") and biblio["last_page"] != biblio["first_page"]:
                seiten += "-" + biblio["last_page"]
        if seiten:
            quelle += ", " + seiten

        autoren = ", ".join(
            kurzname(a["author"]["display_name"])
            for a in werk.get("authorships") or []
            if a.get("author", {}).get("display_name")
        )
        jahr = str(werk.get("publication_year") or "")
        url = werk.get("doi") or (werk.get("primary_location") or {}).get(
            "landing_page_url"
        )

        eintraege.append(
            OrderedDict(
                [
                    ("jahr", jahr or OHNE_JAHR),
                    ("autoren", autoren),
                    ("titel", titel),
                    ("quelle", quelle.strip()),
                    ("url", url or ""),
                ]
            )
        )
    return eintraege


def ergaenze_per_openalex(bestehende):
    vorhandene = [(norm(p["titel"]), p) for p in bestehende]
    ergaenzt = []
    for kandidat in openalex_eintraege():
        kandidat_norm = norm(kandidat["titel"])
        if any(kandidat_norm == bestand_norm for bestand_norm, _ in vorhandene):
            continue
        bester_wert = 0.0
        bester_jahr = ""
        for bestand_norm, bestand in vorhandene:
            wert = difflib.SequenceMatcher(None, kandidat_norm, bestand_norm).ratio()
            if wert > bester_wert:
                bester_wert = wert
                bester_jahr = bestand["jahr"]
        if bester_wert >= 0.93 and (
            kandidat["jahr"] == bester_jahr or not kandidat["jahr"].isdigit()
        ):
            continue
        ergaenzt.append(kandidat)
        vorhandene.append((kandidat_norm, kandidat))
    return bestehende + ergaenzt


# ---------------------------------------------------------------- Ausgabe

def sortiere(eintraege):
    eintraege.sort(key=lambda p: (0, -int(p["jahr"])) if p["jahr"].isdigit() else (1, 0))
    return eintraege


def schreibe(eintraege):
    with open(DATEN_DATEI, "w", encoding="utf-8") as f:
        json.dump(eintraege, f, ensure_ascii=False, indent=2)
        f.write("\n")


def main():
    bestehende = lade_bestehende_liste()
    bestehende_map = {norm(p["titel"]): p for p in bestehende}

    api_key = os.environ.get("SERPAPI_KEY", "").strip()
    rohdaten = None
    quelle = ""

    if api_key:
        try:
            rohdaten = hole_serpapi(api_key)
            quelle = "SerpAPI"
        except ScholarNichtErreichbar as fehler:
            print("Hinweis: %s" % fehler, file=sys.stderr)

    if rohdaten is None:
        try:
            rohdaten = parse_scholar_seite(hole_scholar_html())
            quelle = "Google Scholar (direkt)"
        except ScholarNichtErreichbar as fehler:
            print("Hinweis: %s" % fehler, file=sys.stderr)

    if rohdaten:
        ergebnis = []
        neu = 0
        for eintrag in rohdaten:
            alt = bestehende_map.get(norm(eintrag["titel"]))
            autoren = eintrag["autoren"]
            if alt and ("..." in autoren or "\u2026" in autoren):
                if alt.get("autoren") and len(alt["autoren"]) > len(autoren):
                    autoren = alt["autoren"]

            url = quelle_url(eintrag, bestehende_map)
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
        print("%d Publikationen aus %s übernommen (%d neu)." % (len(ergebnis), quelle, neu))
    else:
        if os.environ.get("OPENALEX_FALLBACK", "0") != "1":
            print(
                "Warnung: Google Scholar ist nicht erreichbar (GitHub-Runner werden oft "
                "blockiert). data/publikationen.json bleibt unverändert.\n"
                "Für automatische Updates ein Repo-Secret SERPAPI_KEY anlegen "
                "(SerpAPI, kostenloses Kontingent reicht für den Monatslauf).\n"
                "Alternativ lokal ausführen oder OPENALEX_FALLBACK=1 aktivieren.",
                file=sys.stderr,
            )
            return 0
        if not bestehende:
            raise SystemExit(
                "Google Scholar nicht erreichbar und keine bestehende Datei für den "
                "OpenAlex-Fallback vorhanden."
            )
        ergebnis = ergaenze_per_openalex(bestehende)
        print(
            "Google Scholar nicht erreichbar – OpenAlex-Fallback: bestehende Einträge "
            "behalten, %d neue ergänzt." % (len(ergebnis) - len(bestehende))
        )

    schreibe(sortiere(ergebnis))
    return 0


if __name__ == "__main__":
    sys.exit(main())
