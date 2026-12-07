#!/usr/bin/env python3
"""check_orcid.py: list CV publications missing from ORCID and write a BibTeX file for them.

Compares the DOIs in assets/includes/publications.md with the works on the ORCID
record (public read API, no login needed). For each missing DOI it fetches CSL
JSON from doi.org and writes a plain BibTeX entry that ORCID's
"Add works > Import BibTeX" accepts (every value in braces, no month field,
DOI kept so ORCID links and de-duplicates the work).

Usage (from anywhere):  python3 static/files/check_orcid.py [out.bib]
Default output: orcid-missing.bib in the current directory. Nothing is written
when every CV paper is already on ORCID.
"""

import json
import re
import sys
import time
import urllib.request
from pathlib import Path

ORCID = "0000-0002-1642-628X"
REPO_ROOT = Path(__file__).resolve().parents[2]
PUBS = REPO_ROOT / "assets" / "includes" / "publications.md"
UA = "labnotebook-cv-orcid-check/1.0"


def get(url, accept):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8")


def orcid_dois():
    works = json.loads(get(f"https://pub.orcid.org/v3.0/{ORCID}/works", "application/json"))
    dois = {
        e["external-id-value"].strip().lower()
        for g in works["group"]
        for e in g["external-ids"]["external-id"]
        if e["external-id-type"] == "doi"
    }
    return len(works["group"]), dois


def cv_entries():
    text = PUBS.read_text()
    for block in re.split(r"\n(?=- \d+\\\.)", text):
        m = re.match(r"- (\d+)", block)
        if m:
            yield "A" + m.group(1), re.findall(r"doi\.org/([^)\s]+)", block)


def clean(s):
    return str(s).replace("‐", "-").replace("‑", "-").replace("{", "").replace("}", "")


TYPES = {"article-journal": "article", "journal-article": "article", "chapter": "incollection",
         "book-chapter": "incollection", "book": "book", "monograph": "book",
         "paper-conference": "inproceedings", "proceedings-article": "inproceedings"}


def bibtex(doi, csl, key):
    kind = TYPES.get(csl.get("type"), "misc")
    names = []
    for a in csl.get("author", []):
        name = a.get("family") or a.get("literal", "")
        if a.get("given"):
            name += ", " + a["given"]
        names.append(clean(name))
    fields = {"title": clean(csl.get("title", "")), "author": " and ".join(names)}
    container = csl.get("container-title")
    if isinstance(container, list):
        container = container[0] if container else None
    if container:
        fields["booktitle" if kind == "incollection" else "journal"] = clean(container)
    year = (csl.get("issued", {}).get("date-parts") or [[None]])[0][0]
    if year:
        fields["year"] = str(year)
    for src, dst in [("volume", "volume"), ("issue", "number"), ("page", "pages"),
                     ("publisher", "publisher")]:
        if csl.get(src):
            fields[dst] = clean(csl[src])
    fields["doi"] = doi
    body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields.items() if v)
    return f"@{kind}{{{key},\n{body}\n}}\n"


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "orcid-missing.bib")
    n_works, have = orcid_dois()
    missing, no_doi = [], []
    for label, dois in cv_entries():
        if not dois:
            no_doi.append(label)
        elif not any(d.lower() in have for d in dois):
            missing.append((label, dois[0]))

    print(f"ORCID {ORCID}: {n_works} works")
    for label in no_doi:
        print(f"  {label}: no DOI in the CV, check by hand")
    if not missing:
        print("Every CV paper with a DOI is on ORCID.")
        return
    print(f"{len(missing)} CV papers missing from ORCID:")
    entries = []
    for label, doi in missing:
        print(f"  {label}  {doi}")
        try:
            csl = json.loads(get(f"https://doi.org/{doi}", "application/vnd.citationstyles.csl+json"))
            entries.append(bibtex(doi, csl, label))
        except Exception as e:  # keep going; report what failed
            print(f"    could not fetch metadata: {e}")
        time.sleep(0.5)
    out.write_text("\n".join(entries))
    print(f"Wrote {len(entries)} entries to {out}; upload it at orcid.org: Works > Add > Import BibTeX.")


if __name__ == "__main__":
    main()
