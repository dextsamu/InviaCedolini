import pytest

from modules.splitter import PDFSplitter, archive_folder, detect_doc_type, period_label
from tests.test_core import BIANCHI, EMPLOYER, ROSSI, make_pdf


@pytest.mark.parametrize("text,expected", [
    ("Periodo di retribuzione: 13/2025", ("TREDICESIMA", "2025")),
    ("Mensilità: TREDICESIMA 2025", ("TREDICESIMA", "2025")),
    ("13a mensilità 2025", ("TREDICESIMA", "2025")),
    ("Periodo: 14/2025", ("QUATTORDICESIMA", "2025")),
    ("CERTIFICAZIONE UNICA 2026", ("CU", "2026")),
    # Monthly payslips: accrual lines and plain periods are not special documents
    ("Rateo tredicesima 2025  123,00", (None, None)),
    ("Ratei 13a mensilità maturati", (None, None)),
    ("Periodo: DICEMBRE 2025", (None, None)),
])
def test_detect_doc_type(text, expected):
    assert detect_doc_type(text) == expected


def test_labels_and_archive(tmp_path):
    assert period_label("TREDICESIMA", "DICEMBRE 2025", None) == "TREDICESIMA 2025"
    assert period_label("MENSILE", "MARZO 2025", None) == "MARZO 2025"
    assert archive_folder("TREDICESIMA 2025", "o").replace("\\", "/").endswith("2025/Tredicesima")
    assert archive_folder("CU 2026", "o").replace("\\", "/").endswith("2026/CU")


def _thirteenth_page(cf):
    return [f"Datore C.F. {EMPLOYER}", f"Dipendente C.F. {cf}",
            "Periodo di retribuzione: DICEMBRE 2025", "Mensilita': TREDICESIMA 2025",
            "Rateo quattordicesima 2025 10,00"]


def test_thirteenth_does_not_collide_with_december(tmp_path):
    pdf = tmp_path / "13.pdf"
    make_pdf(pdf, [_thirteenth_page(ROSSI), _thirteenth_page(BIANCHI)])
    sp = PDFSplitter(str(pdf))
    results = sp.split_by_cf(str(tmp_path / "out"))
    assert sp.detected_type == "TREDICESIMA"
    assert all(r["periodo"] == "TREDICESIMA 2025" and r["tipo"] == "TREDICESIMA" for r in results)
    assert all(r["file"].endswith("_TREDICESIMA_2025.pdf") for r in results)


def test_manual_override(tmp_path):
    pdf = tmp_path / "x.pdf"
    make_pdf(pdf, [[f"C.F. {ROSSI}", "Periodo: DICEMBRE 2025"]])
    r = PDFSplitter(str(pdf)).split_by_cf(str(tmp_path / "out"), doc_type="TREDICESIMA")[0]
    assert r["periodo"] == "TREDICESIMA 2025"
