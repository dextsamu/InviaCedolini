from pypdf import PdfReader, PdfWriter
from collections import Counter
import re
import os
import unicodedata
from datetime import datetime

MONTHS = ["GENNAIO", "FEBBRAIO", "MARZO", "APRILE", "MAGGIO", "GIUGNO", "LUGLIO",
          "AGOSTO", "SETTEMBRE", "OTTOBRE", "NOVEMBRE", "DICEMBRE"]

# Codice fiscale, including "omocodia" variants where digits are replaced by LMNPQRSTUV
_OMO = "[0-9LMNPQRSTUV]"
CF_REGEX = re.compile(
    rf"(?<![A-Z0-9])[A-Z]{{6}}{_OMO}{{2}}[ABCDEHLMPRST]{_OMO}{{2}}[A-Z]{_OMO}{{3}}[A-Z](?![A-Z0-9])"
)

_ODD = {
    **dict(zip("0123456789", [1, 0, 5, 7, 9, 13, 15, 17, 19, 21])),
    **dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
               [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23])),
}
_EVEN = {
    **{str(d): d for d in range(10)},
    **{c: i for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ")},
}


def is_valid_cf(cf):
    """Checks the codice fiscale control character."""
    if len(cf) != 16:
        return False
    total = sum(_ODD[c] if i % 2 == 0 else _EVEN[c] for i, c in enumerate(cf[:15]))
    return chr(ord("A") + total % 26) == cf[15]


_CF_FULL = re.compile(rf"[A-Z]{{6}}{_OMO}{{2}}[ABCDEHLMPRST]{_OMO}{{2}}[A-Z]{_OMO}{{3}}[A-Z]")
_TOKEN_RE = re.compile(r"[A-Z0-9]+")


def _split_cfs(text):
    """Fiscal codes broken into pieces by the PDF text: letter-spaced ("R S S M R A ...", from
    programs that place each character on its own), grouped ("RSSMRA 80A01 H501U") or wrapped
    onto the next line. Joins up to 16 neighbouring pieces; the control character rules out
    accidental matches."""
    tokens = _TOKEN_RE.findall(text)
    found = []
    for i in range(len(tokens)):
        acc = tokens[i]
        for j in range(i + 1, min(len(tokens), i + 16)):
            acc += tokens[j]
            if len(acc) > 16:
                break
            if len(acc) == 16 and _CF_FULL.fullmatch(acc) and is_valid_cf(acc):
                found.append(acc)
                break
    return found


def find_cfs(text):
    """Returns the valid fiscal codes found in text, unique, in order of appearance."""
    text = (text or "").upper()
    found = []
    for cf in CF_REGEX.findall(text) + _split_cfs(text):
        if is_valid_cf(cf) and cf not in found:
            found.append(cf)
    return found


# --- employee name read from the payslip, accepted only if it matches the CF ---
_VOWELS = "AEIOU"
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ']{2,}")
_LABELS = {"COGNOME", "NOME", "CODICE", "FISCALE", "DATA", "NASCITA", "DIPENDENTE", "MATRICOLA", "QUALIFICA",
           "LIVELLO", "DATORE", "LAVORO", "AZIENDA", "PERIODO", "MESE", "INDIRIZZO", "COMUNE", "VIA", "CAP"}


def _letters(text):
    plain = unicodedata.normalize("NFD", text.upper())
    return [c for c in plain if "A" <= c <= "Z"]


def _surname_code(text):
    letters = _letters(text)
    cons = [c for c in letters if c not in _VOWELS]
    return ("".join(cons + [c for c in letters if c in _VOWELS]) + "XXX")[:3]


def _name_code(text):
    letters = _letters(text)
    cons = [c for c in letters if c not in _VOWELS]
    if len(cons) >= 4:
        return cons[0] + cons[2] + cons[3]
    return ("".join(cons + [c for c in letters if c in _VOWELS]) + "XXX")[:3]


def find_name(text, cf, window=4):
    """(nome, cognome) printed near the CF, or ("", "") if none matches the CF letters.

    The first six letters of a codice fiscale encode surname and first name, so a
    candidate is accepted only when both codes match: no guessing from the layout.
    """
    lines = (text or "").splitlines()
    anchors = [i for i, line in enumerate(lines) if cf in line.upper()]
    if not anchors:
        return "", ""
    near = sorted({j for i in anchors for j in range(max(0, i - window), min(len(lines), i + window + 1))},
                  key=lambda j: min(abs(j - i) for i in anchors))
    for j in near:
        words = [w for w in _WORD_RE.findall(lines[j]) if w.upper() not in _LABELS]
        for start in range(len(words)):
            for end in range(start + 2, min(start + 5, len(words)) + 1):
                seq = words[start:end]
                for k in range(1, len(seq)):
                    for surname, name in ((seq[:k], seq[k:]), (seq[k:], seq[:k])):
                        s, n = " ".join(surname), " ".join(name)
                        if _surname_code(s) == cf[:3] and _name_code(n) == cf[3:6]:
                            return n.title(), s.title()
    return "", ""


# "GENNAIO 2026", "Gennaio/2026", "GENNAIO-2026"
_MONTH_RE = re.compile(rf"\b({'|'.join(MONTHS)})[\s/.-]{{1,3}}(\d{{4}})\b", re.IGNORECASE)
# "GEN 2026", "Gen.2026", "GEN-26", "gen/26": a two-digit year only after - / . or '
_ABBR = [m[:3] for m in MONTHS]
_ABBR_RE = re.compile(rf"\b({'|'.join(_ABBR)})\.?(?:[\s/.-]{{0,2}}(\d{{4}})|[-/.']\s?(\d{{2}}))\b", re.IGNORECASE)
# Numeric period only when introduced by a keyword, to avoid catching birth/hire dates
_NUMERIC_RE = re.compile(
    r"(?:PERIODO|MESE|COMPETENZA|RETRIBUZIONE)[^\n\d]{0,30}\b(\d{1,2})[/.-](\d{4})\b", re.IGNORECASE
)
# "MESE 01 ANNO 2026", "Mese: 1  Anno: 2026"
_MESE_ANNO_RE = re.compile(r"\bMESE\W{0,5}(\d{1,2})\b.{0,30}?\bANNO\W{0,5}(\d{4})\b", re.IGNORECASE)


def extract_period(text):
    """Attempts to find a reference period, normalized as 'MESE YYYY'."""
    text = text or ""
    m = _MONTH_RE.search(text)
    if m:
        return f"{m.group(1).upper()} {m.group(2)}"
    m = _ABBR_RE.search(text)
    if m:
        year = m.group(2) or f"20{m.group(3)}"
        return f"{MONTHS[_ABBR.index(m.group(1).upper())]} {year}"
    for regex in (_NUMERIC_RE, _MESE_ANNO_RE):
        m = regex.search(text)
        if m and 1 <= int(m.group(1)) <= 12:
            return f"{MONTHS[int(m.group(1)) - 1]} {m.group(2)}"
    return None


# DOCUMENTO = any other per-employee document (letters, contracts...) with a user-given name
DOC_TYPES = ["MENSILE", "TREDICESIMA", "QUATTORDICESIMA", "CU", "DOCUMENTO"]
PAYROLL_TYPES = DOC_TYPES[1:4]

_SPECIAL = {
    "TREDICESIMA": r"TREDICESIMA|\b13\s*[ªA°^]?\s*MENSILIT|\b13\s*MA\b|\bXIII\s+MENSILIT",
    "QUATTORDICESIMA": r"QUATTORDICESIMA|\b14\s*[ªA°^]?\s*MENSILIT|\b14\s*MA\b|\bXIV\s+MENSILIT",
}
# Monthly payslips mention the 13th/14th in accrual lines: those lines must not count
_ACCRUAL = re.compile(r"RATE[IO]|ACCANTON|MATURAT|RESIDU|GODUT|SPETTANT")
_PERIOD_KW = re.compile(r"PERIODO|MENSILIT|COMPETENZA|RETRIBUZIONE|CEDOLINO")
_YEAR = re.compile(r"\b(20\d{2})\b")


def detect_doc_type(text):
    """Returns (type, year) for special documents, (None, None) for an ordinary payslip."""
    t = (text or "").upper()
    m = re.search(r"CERTIFICAZIONE\s+UNICA(?:\s+(20\d{2}))?", t)
    if m:
        return "CU", m.group(1)
    m = _NUMERIC_RE.search(t)
    if m and m.group(1) in ("13", "14"):
        return ("TREDICESIMA" if m.group(1) == "13" else "QUATTORDICESIMA"), m.group(2)
    for line in t.splitlines():
        if _ACCRUAL.search(line):
            continue
        for kind, pattern in _SPECIAL.items():
            if re.search(pattern, line) and (_PERIOD_KW.search(line) or _YEAR.search(line)):
                y = _YEAR.search(line)
                return kind, y.group(1) if y else None
    return None, None


def safe_name(text):
    return re.sub(r"[^\w\-]+", "_", (text or "").strip()).strip("_")[:60]


def period_label(doc_type, period, year, doc_label=None):
    """Human label used in file names, email subject and archive: 'DICEMBRE 2025', 'TREDICESIMA 2025', 'CU 2026'."""
    if doc_type == "DOCUMENTO":
        return (doc_label or "").strip() or "Documento"
    if doc_type == "MENSILE":
        return period
    if not year and period:
        year = period.split()[-1]
    return f"{doc_type} {year}" if year else doc_type


def archive_folder(label, base, now=None, doc_type=None):
    """'GENNAIO 2025' -> base/Archivio/2025/Gennaio; 'TREDICESIMA 2025' -> .../2025/Tredicesima; else Non_Datati.
    Generic documents go to base/Archivio/<anno>/Documenti/<nome documento>."""
    if doc_type == "DOCUMENTO":
        year = (now or datetime.now()).strftime("%Y")
        return os.path.join(base, "Archivio", year, "Documenti", safe_name(label) or "Documento")
    m = re.fullmatch(rf"({'|'.join(MONTHS + PAYROLL_TYPES)}) (\d{{4}})", label or "")
    if m:
        folder = "CU" if m.group(1) == "CU" else m.group(1).capitalize()
        return os.path.join(base, "Archivio", m.group(2), folder)
    year = (now or datetime.now()).strftime("%Y")
    return os.path.join(base, "Archivio", year, "Non_Datati")


class PDFSplitter:
    def __init__(self, pdf_path):
        self.pdf_path = pdf_path
        self.global_warnings = []
        self.detected_type = "MENSILE"

    def _choose_cf(self, cands, known, ubiquitous):
        """Picks the employee CF among the candidates of a page. Returns (cf, ambiguous)."""
        if not cands:
            return None, False
        known_c = [c for c in cands if c in known]
        if len(known_c) == 1:
            return known_c[0], False
        if len(known_c) > 1:
            narrowed = [c for c in known_c if c not in ubiquitous]
            return (narrowed or known_c)[0], len(narrowed) != 1
        non_ubiq = [c for c in cands if c not in ubiquitous]
        if len(non_ubiq) == 1:
            return non_ubiq[0], False
        if not non_ubiq and len(cands) == 1:
            return cands[0], False
        return (non_ubiq or cands)[0], True

    def split_by_cf(self, output_dir, data_manager=None, doc_type=None, doc_label=None):
        """
        Splits the PDF by CF and saves one file per employee.
        If data_manager is provided, it is used both to match emails and to
        disambiguate pages carrying more than one fiscal code (e.g. employer's).
        """
        os.makedirs(output_dir, exist_ok=True)
        self.global_warnings = []

        reader = PdfReader(self.pdf_path)
        texts = [page.extract_text() or "" for page in reader.pages]
        page_cfs = [find_cfs(t) for t in texts]

        known = set(data_manager.data["CODICEFISCALE"]) if data_manager is not None else set()

        # A CF printed on (almost) every page is the employer's, not an employee's
        pages_with_cf = sum(1 for c in page_cfs if c)
        counts = Counter(cf for cfs in page_cfs for cf in cfs)
        ubiquitous = set()
        if len(counts) > 1:
            ubiquitous = {cf for cf, n in counts.items() if n >= max(2, 0.8 * pages_with_cf)}

        groups = {}  # cf -> {'pages': [idx], 'warnings': []}
        current_cf = None
        orphan_pages = []
        for i, cands in enumerate(page_cfs):
            cf, ambiguous = self._choose_cf(cands, known, ubiquitous)
            if cf is None:
                if current_cf is None:
                    orphan_pages.append(i + 1)
                    continue
                cf = current_cf
                groups[cf]["warnings"].append(f"Pagina {i + 1} senza codice fiscale, attribuita per continuità")
            g = groups.setdefault(cf, {"pages": [], "warnings": []})
            if ambiguous:
                g["warnings"].append(f"Pagina {i + 1}: più codici fiscali possibili ({', '.join(cands)})")
            if g["pages"] and g["pages"][-1] != i - 1:
                g["warnings"].append(f"Pagine non consecutive (pagina {i + 1}): unite nello stesso file")
            g["pages"].append(i)
            current_cf = cf

        if not any(t.strip() for t in texts):
            self.global_warnings.append(
                "Il PDF non contiene testo: probabilmente è una scansione o un'immagine. "
                "Serve il PDF originale prodotto dal programma paghe, non una copia scansionata."
            )
        elif not pages_with_cf:
            self.global_warnings.append(
                "Nessun codice fiscale trovato nel testo del PDF: controlla che sia il file delle buste paga."
            )
        if orphan_pages:
            self.global_warnings.append(
                f"Pagine senza codice fiscale prima della prima busta, NON incluse: {orphan_pages}"
            )

        periods = [p for p in (extract_period(t) for t in texts) if p]
        global_period = Counter(periods).most_common(1)[0][0] if periods else None

        # Document type: majority of pages carrying a recognisable 13th/14th/CU marker
        detections = [detect_doc_type(t) for t in texts]
        kinds = Counter(k for k, _ in detections if k)
        if kinds:
            kind, n = kinds.most_common(1)[0]
            if n * 2 >= pages_with_cf:
                self.detected_type = kind
        doc_type = doc_type if doc_type in DOC_TYPES else self.detected_type
        years = [y for k, y in detections if k == doc_type and y]
        doc_year = Counter(years).most_common(1)[0][0] if years else None

        results = []
        for cf, g in groups.items():
            own = [p for p in (extract_period(texts[i]) for i in g["pages"]) if p]
            period = Counter(own).most_common(1)[0][0] if own else global_period
            label = period_label(doc_type, period, doc_year, doc_label)
            results.append(self._save_payslip(cf, g, reader, output_dir, data_manager, label, doc_type, texts))
        return results

    def _save_payslip(self, cf, group, reader, output_dir, dm, period, doc_type="MENSILE", texts=None):
        writer = PdfWriter()
        for i in group["pages"]:
            writer.add_page(reader.pages[i])

        email, name, surname, known = None, "", "", False
        if dm is not None:
            emp = dm.get_employee_info(cf)
            if emp:
                known = True
                email = emp.get("EMAIL") or None
                name = emp.get("NOME", "") or ""
                surname = emp.get("COGNOME", "") or ""
        if not (name or surname) and texts:
            # Not in the employee list (or no name there): read it from the payslip itself
            for i in group["pages"]:
                name, surname = find_name(texts[i], cf)
                if name:
                    break

        period_suffix = f"_{period.replace(' ', '_')}" if period else ""
        prefix = "CU" if doc_type == "CU" else "Busta"
        if doc_type == "DOCUMENTO":
            prefix, period_suffix = safe_name(period) or "Documento", ""
        filename = f"{prefix}_{name.replace(' ', '_')}_{surname.replace(' ', '_')}_{cf}{period_suffix}.pdf"
        filename = re.sub(r"[^\w\-. ]", "", filename)
        output_path = os.path.join(output_dir, filename)

        with open(output_path, "wb") as f:
            writer.write(f)

        return {
            "cf": cf,
            "file": filename,
            "email": email,
            "pages": len(group["pages"]),
            "path": output_path,
            "nome": name,
            "cognome": surname,
            "known": known,
            "periodo": period or "N/D",
            "tipo": doc_type,
            "warnings": group["warnings"],
        }
