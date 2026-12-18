"""Describes how a payslip PDF is written, without personal data, so it can be attached to a
bug report when a payroll program's layout is not read correctly.

What it keeps: the producing software (PDF metadata), page count, how much text each page has,
how many fiscal codes are found and whether they are written whole or in pieces, the detected
period and document type, and a "skeleton" of the first pages: the layout of the text with
every letter turned into x/X and every digit into 9, except common payroll words (PERIODO,
CODICE, FISCALE...). Names, codes, amounts and addresses therefore never appear.
"""
import re
from collections import Counter

from pypdf import PdfReader

from modules.splitter import CF_REGEX, detect_doc_type, extract_period, find_cfs, is_valid_cf

# Words kept as they are in the skeleton: generic payroll terms, never personal data
KEYWORDS = {
    "AZIENDA", "DATORE", "LAVORO", "DIPENDENTE", "COGNOME", "NOME", "CODICE", "FISCALE", "C.F.", "CF",
    "MATRICOLA", "QUALIFICA", "LIVELLO", "MANSIONE", "CONTRATTO", "PERIODO", "RETRIBUZIONE", "MESE", "ANNO",
    "COMPETENZA", "CEDOLINO", "BUSTA", "PAGA", "MENSILITA", "TREDICESIMA", "QUATTORDICESIMA", "CERTIFICAZIONE",
    "UNICA", "VOCE", "VOCI", "DESCRIZIONE", "COMPETENZE", "TRATTENUTE", "IMPONIBILE", "IRPEF", "INPS", "INAIL",
    "NETTO", "LORDO", "TOTALE", "ORE", "GIORNI", "FERIE", "PERMESSI", "ROL", "TFR", "DATA", "NASCITA",
    "ASSUNZIONE", "PAGINA", "DI", "DEL", "AL", "IL", "LA", "E", "GENNAIO", "FEBBRAIO", "MARZO", "APRILE",
    "MAGGIO", "GIUGNO", "LUGLIO", "AGOSTO", "SETTEMBRE", "OTTOBRE", "NOVEMBRE", "DICEMBRE", "GEN", "FEB",
    "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC", "EURO", "EUR", "POSIZIONE", "SEDE",
}
_WORD = re.compile(r"[^\W\d_]+(?:\.[^\W\d_]+)*\.?|\d+")
_PATHLIKE = re.compile(r"[A-Za-z]:\\\S*|/\S+|\S+@\S+")
SKELETON_PAGES, SKELETON_LINES = 2, 60


def _mask(token):
    if token.upper() in KEYWORDS:
        return token
    return re.sub(r"\d", "9", re.sub(r"[^\W\d_]", lambda m: "X" if m.group().isupper() else "x", token))


def skeleton(text):
    """The text with its layout kept and its content hidden (see module docstring)."""
    lines = (text or "").splitlines()[:SKELETON_LINES]
    return [_WORD.sub(lambda m: _mask(m.group()), line) for line in lines]


def _software(meta):
    """Producer/Creator of the PDF: usually the payroll program. Paths and emails are removed."""
    parts = []
    for key in ("/Producer", "/Creator"):
        value = str((meta or {}).get(key) or "").strip()
        value = _PATHLIKE.sub("…", value)[:80]
        if value and value not in parts:
            parts.append(value)
    return parts


def diagnose(pdf_path):
    reader = PdfReader(pdf_path)
    texts = [page.extract_text() or "" for page in reader.pages]
    pages = []
    for i, text in enumerate(texts):
        whole = {cf for cf in CF_REGEX.findall(text.upper()) if is_valid_cf(cf)}
        found = find_cfs(text)
        kind, _ = detect_doc_type(text)
        pages.append({
            "pagina": i + 1,
            "caratteri": len(text.strip()),
            "righe": len(text.splitlines()),
            "codici_fiscali": len(found),
            "codici_spezzati": len([cf for cf in found if cf not in whole]),
            "periodo": extract_period(text),
            "tipo": kind,
        })
    cf_pages = Counter(cf for t in texts for cf in find_cfs(t))
    return {
        "software": _software(reader.metadata),
        "versione_pdf": reader.pdf_header.replace("%PDF-", ""),
        "pagine": len(texts),
        "pagine_senza_testo": sum(1 for p in pages if not p["caratteri"]),
        "codici_fiscali_diversi": len(cf_pages),
        "codici_su_ogni_pagina": sum(1 for n in cf_pages.values() if len(texts) > 1 and n == len(texts)),
        "dettaglio_pagine": pages,
        "scheletro": [{"pagina": i + 1, "righe": skeleton(texts[i])} for i in range(min(SKELETON_PAGES, len(texts)))],
    }


def format_text(d):
    out = [
        "Diagnosi PDF (senza dati personali: lettere e numeri sono nascosti, resta visibile solo la "
        "lunghezza delle parole; dai comunque un'occhiata prima di condividerla)",
        f"Software: {', '.join(d['software']) or 'non indicato'}",
        f"PDF {d['versione_pdf']}, pagine: {d['pagine']}, senza testo: {d['pagine_senza_testo']}",
        f"Codici fiscali diversi: {d['codici_fiscali_diversi']}, presenti su ogni pagina: {d['codici_su_ogni_pagina']}",
        "",
        "Pagina  Caratteri  Righe  CF  CF spezzati  Periodo          Tipo",
    ]
    for p in d["dettaglio_pagine"]:
        out.append(f"{p['pagina']:>6}  {p['caratteri']:>9}  {p['righe']:>5}  {p['codici_fiscali']:>2}  "
                   f"{p['codici_spezzati']:>11}  {p['periodo'] or '-':<15}  {p['tipo'] or '-'}")
    for s in d["scheletro"]:
        out += ["", f"--- Struttura del testo, pagina {s['pagina']} ---", *s["righe"]]
    return "\n".join(out)
