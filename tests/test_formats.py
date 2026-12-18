"""PDF layouts seen in payroll programs, rebuilt with fake data: the text a program writes
can differ a lot from what is printed (letters placed one by one, wrapped codes, short months)."""
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from modules.splitter import PDFSplitter, extract_period, find_cfs
from tests.test_core import BIANCHI, EMPLOYER, ROSSI


def build(path, pages):
    """pages: list of callables drawing on a reportlab canvas."""
    c = canvas.Canvas(str(path), pagesize=A4)
    for draw in pages:
        draw(c)
        c.showPage()
    c.save()
    return str(path)


def letter_by_letter(cf, period="GEN 2026"):
    """Each character drawn at its own position, as some programs do for boxed fields."""
    def draw(c):
        c.drawString(50, 800, f"Datore di lavoro C.F. {EMPLOYER}")
        c.drawString(50, 780, "Codice fiscale")
        for i, ch in enumerate(cf):
            c.drawString(150 + i * 14, 780, ch)
        c.drawString(50, 760, f"Periodo {period}")
    return draw


def wrapped(cf, period="Mese: 2  Anno: 2026"):
    """The code split over two lines of a narrow column."""
    def draw(c):
        c.drawString(50, 800, f"Datore di lavoro C.F. {EMPLOYER}")
        c.drawString(50, 780, f"C.F. {cf[:11]}")
        c.drawString(50, 766, cf[11:])
        c.drawString(50, 740, period)
    return draw


def scanned(c):
    c.rect(40, 400, 500, 400, fill=1)  # an image of a payslip: no text at all


def split(tmp_path, pages):
    sp = PDFSplitter(build(tmp_path / "buste.pdf", pages))
    return sp, sp.split_by_cf(str(tmp_path / "out"))


def test_letter_by_letter_codes(tmp_path):
    sp, results = split(tmp_path, [letter_by_letter(ROSSI), letter_by_letter(BIANCHI)])
    assert [r["cf"] for r in results] == [ROSSI, BIANCHI]
    assert {r["periodo"] for r in results} == {"GENNAIO 2026"}
    assert not any(r["warnings"] for r in results)


def test_wrapped_codes(tmp_path):
    sp, results = split(tmp_path, [wrapped(ROSSI), wrapped(BIANCHI)])
    assert [r["cf"] for r in results] == [ROSSI, BIANCHI]
    assert {r["periodo"] for r in results} == {"FEBBRAIO 2026"}


def test_scanned_pdf_is_explained(tmp_path):
    sp, results = split(tmp_path, [scanned, scanned])
    assert results == []
    assert any("scansione" in w for w in sp.global_warnings)


def test_pdf_without_codes_is_explained(tmp_path):
    sp, results = split(tmp_path, [lambda c: c.drawString(50, 800, "Fattura n. 12 del 2026")])
    assert results == [] and any("Nessun codice fiscale" in w for w in sp.global_warnings)


def test_split_code_forms():
    spaced = " ".join(ROSSI)
    assert find_cfs(spaced) == [ROSSI]
    assert find_cfs(f"{ROSSI[:6]} {ROSSI[6:11]} {ROSSI[11:]}") == [ROSSI]
    assert find_cfs(f"CF:{ROSSI[:8]}-{ROSSI[8:]}") == [ROSSI]
    # A wrong control character is never accepted, however the pieces are joined
    wrong = ROSSI[:15] + ("A" if ROSSI[15] != "A" else "B")
    assert find_cfs(" ".join(wrong)) == []


def test_period_forms():
    cases = {
        "Periodo: Gennaio/2026": "GENNAIO 2026",
        "GENNAIO-2026": "GENNAIO 2026",
        "Retribuzione GEN 2026": "GENNAIO 2026",
        "Mar. 2026": "MARZO 2026",
        "Competenza: dic-25": "DICEMBRE 2025",
        "MESE 01 ANNO 2026": "GENNAIO 2026",
        "Periodo di paga 03.2026": "MARZO 2026",
    }
    for text, expected in cases.items():
        assert extract_period(text) == expected, text
    for text in ("MAGGIORAZIONE 2026", "ore 26 set", "Livello 3 ANNO 2026"):
        assert extract_period(text) is None, text
