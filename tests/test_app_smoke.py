import sys

from streamlit.testing.v1 import AppTest


def test_app_renders_without_errors(tmp_path, monkeypatch):
    (tmp_path / "dipendenti.csv").write_text("CODICEFISCALE,EMAIL,NOME,COGNOME\nX,,,\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["app.py", "--data-dir", str(tmp_path)])
    at = AppTest.from_file("../app.py", default_timeout=60).run()
    assert not at.exception
    # Password is never pre-filled into the page
    pw = [t for t in at.text_input if "Password" in t.label][0]
    assert pw.value == ""
