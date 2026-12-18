import json

from modules import pdf_diagnosis
from tests.test_cli import client, run  # noqa: F401
from tests.test_core import BIANCHI, EMPLOYER, ROSSI, header, make_pdf

PERSONAL = [ROSSI, BIANCHI, EMPLOYER, "ROSSI", "Mario", "BIANCHI", "1.234,56", "1234", "Via Roma"]


def payslips(tmp_path):
    path = tmp_path / "buste.pdf"
    make_pdf(path, [header(cf) + ["Dipendente ROSSI Mario", "Via Roma 12", "NETTO IN BUSTA 1.234,56"]
                    for cf in (ROSSI, BIANCHI)])
    return str(path)


def test_diagnosis_has_no_personal_data(tmp_path):
    d = pdf_diagnosis.diagnose(payslips(tmp_path))
    text = pdf_diagnosis.format_text(d) + json.dumps(d)
    for value in PERSONAL:
        assert value not in text, value
    assert d["pagine"] == 2 and d["codici_fiscali_diversi"] == 3 and d["codici_su_ogni_pagina"] == 1
    assert [p["codici_fiscali"] for p in d["dettaglio_pagine"]] == [2, 2]
    assert d["dettaglio_pagine"][0]["periodo"] == "GENNAIO 2025"
    lines = d["scheletro"][0]["righe"]
    assert "Periodo di retribuzione: GENNAIO 9999" in lines  # layout and payroll words are kept
    assert "NETTO XX BUSTA 9.999,99" in lines and "Dipendente XXXXX Xxxxx" in lines


def test_diagnosis_command(client, tmp_path):
    code, out, _ = run(client, "diagnosi", payslips(tmp_path))
    assert code == 0 and out.startswith("InviaCedolini 9.9.9") and ROSSI not in out
    code, out, _ = run(client, "diagnosi", payslips(tmp_path), "--json")
    assert code == 0 and json.loads(out)["versione_programma"] == "9.9.9"
    not_pdf = tmp_path / "x.pdf"
    not_pdf.write_text("ciao")
    assert run(client, "diagnosi", str(not_pdf))[0] == 1
