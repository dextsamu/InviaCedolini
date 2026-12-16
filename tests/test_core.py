import os

import pytest
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from modules.checker import AnomalyDetector
from modules.data_manager import DataManager
from modules.mailer import EmailSender
from modules.reporter import generate_report
from modules.splitter import PDFSplitter, extract_period, find_cfs, is_valid_cf, _ODD, _EVEN


def with_check(cf15):
    total = sum(_ODD[c] if i % 2 == 0 else _EVEN[c] for i, c in enumerate(cf15))
    return cf15 + chr(ord("A") + total % 26)


EMPLOYER = with_check("TTTMRA60A01H501")  # ditta individuale: alphanumeric CF in header
ROSSI = with_check("RSSMRA80A01H501")
BIANCHI = with_check("BNCLGU85M41F205")
OMOCODE = with_check("VRDGPP7MT10L21Q")  # "omocodia": digits replaced by letters
UNKNOWN = with_check("NRELCU90C15D612")


def make_pdf(path, pages):
    c = canvas.Canvas(str(path), pagesize=A4)
    for lines in pages:
        y = 800
        for line in lines:
            c.drawString(50, y, line)
            y -= 20
        c.showPage()
    c.save()


def write_csv(path, rows):
    path.write_text("CODICEFISCALE,EMAIL,NOME,COGNOME\n" + "\n".join(rows) + "\n", encoding="utf-8")


@pytest.fixture
def dm(tmp_path):
    csv = tmp_path / "dipendenti.csv"
    write_csv(csv, [
        f"{ROSSI},rossi@example.com,Mario,Rossi",
        f"{BIANCHI},bianchi@example.com,Luigia,Bianchi",
        f"{OMOCODE},,Giuseppe,",  # missing email and surname
    ])
    d = DataManager(str(csv))
    d.load_data()
    return d


def header(cf):
    return [f"Datore di lavoro C.F. {EMPLOYER}", f"Dipendente C.F. {cf}",
            "Data di nascita 01/1980", "Periodo di retribuzione: GENNAIO 2025"]


def test_checksum():
    assert is_valid_cf(ROSSI) and is_valid_cf(OMOCODE)
    wrong = ROSSI[:15] + ("A" if ROSSI[15] != "A" else "B")
    assert not is_valid_cf(wrong)
    assert find_cfs(f"xx {wrong} yy {ROSSI}") == [ROSSI]


def test_omocodia_recognized():
    assert find_cfs(f"C.F. {OMOCODE}") == [OMOCODE]


def test_period_detection():
    assert extract_period("Nato il 05/1980 Periodo: Marzo 2025") == "MARZO 2025"
    assert extract_period("Data assunzione 03/2019") is None
    assert extract_period("Mese di competenza: 04/2025") == "APRILE 2025"


def test_employer_cf_ignored_and_pages_grouped(tmp_path, dm):
    pdf = tmp_path / "buste.pdf"
    make_pdf(pdf, [
        ["Copertina senza codice fiscale"],          # orphan page
        header(ROSSI),
        header(BIANCHI),
        ["Pagina 2 della busta, nessun CF"],          # continuation of BIANCHI
        header(OMOCODE),
        header(ROSSI),                                # same CF again, non contiguous
    ])
    sp = PDFSplitter(str(pdf))
    results = sp.split_by_cf(str(tmp_path / "out"), dm)
    by_cf = {r["cf"]: r for r in results}

    assert EMPLOYER not in by_cf
    assert set(by_cf) == {ROSSI, BIANCHI, OMOCODE}
    assert by_cf[ROSSI]["pages"] == 2 and any("non consecutive" in w for w in by_cf[ROSSI]["warnings"])
    assert by_cf[BIANCHI]["pages"] == 2 and any("senza codice fiscale" in w for w in by_cf[BIANCHI]["warnings"])
    assert by_cf[OMOCODE]["email"] is None
    assert by_cf[ROSSI]["periodo"] == "GENNAIO 2025"
    assert any("[1]" in w for w in sp.global_warnings)

    # Every page text of a file contains only its own employee's CF
    for r in results:
        for page in PdfReader(r["path"]).pages:
            found = set(find_cfs(page.extract_text())) - {EMPLOYER}
            assert found <= {r["cf"]}
    assert len({r["path"] for r in results}) == len(results)


def test_employer_ignored_without_csv(tmp_path):
    pdf = tmp_path / "buste.pdf"
    make_pdf(pdf, [header(ROSSI), header(BIANCHI), header(UNKNOWN)])
    results = PDFSplitter(str(pdf)).split_by_cf(str(tmp_path / "out"))
    assert [r["cf"] for r in results] == [ROSSI, BIANCHI, UNKNOWN]
    assert all(not r["warnings"] for r in results)


def test_unknown_employee_kept_without_email(tmp_path, dm):
    pdf = tmp_path / "buste.pdf"
    make_pdf(pdf, [header(ROSSI), header(UNKNOWN)])
    results = PDFSplitter(str(pdf)).split_by_cf(str(tmp_path / "out"), dm)
    assert {r["cf"]: r["email"] for r in results} == {ROSSI: "rossi@example.com", UNKNOWN: None}


def test_csv_empty_cells_are_not_nan(dm):
    info = dm.get_employee_info(OMOCODE)
    assert info["EMAIL"] == "" and info["COGNOME"] == ""
    assert dm.get_email_by_cf(OMOCODE) is None


def test_checker_flags_missing_email_and_warnings():
    issues = AnomalyDetector().check([
        {"cf": ROSSI, "nome": "M", "cognome": "R", "pages": 1, "path": "", "email": None, "warnings": ["x"]},
    ])
    assert any("Email Mancante" in i for i in issues)
    assert any("Verifica Divisione" in i for i in issues)


def test_mailer_refuses_missing_attachment(tmp_path):
    sender = EmailSender("127.0.0.1", 1, "a@example.com", "pw")
    # Would raise/timeout on connection if it tried to send; must fail before
    assert sender.send_email("b@example.com", "s", "b", [str(tmp_path / "nope.pdf")]) is False


def test_report_handles_special_chars(tmp_path):
    out = tmp_path / "r.pdf"
    generate_report([{"cf": "X (Rossi & Figli <srl>)", "email": "a&b@example.com",
                      "status": "OK", "timestamp": "10:00"}], str(out))
    assert out.stat().st_size > 0
