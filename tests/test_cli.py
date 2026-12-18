import io
import json

from modules import cli
from tests.test_api import FakeSMTP, all_sent, attachment_cfs, client, configure  # noqa: F401
from tests.test_core import BIANCHI, ROSSI, UNKNOWN, header, make_pdf


def run(c, *argv):
    out, err = io.StringIO(), io.StringIO()
    code = cli.run(list(argv), c.app.state.companies, "9.9.9", out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def pdf(tmp_path, *cfs, name="buste.pdf"):
    path = tmp_path / name
    make_pdf(path, [header(cf) for cf in cfs])
    return str(path)


def test_version_and_companies(client):
    assert run(client, "versione")[:2] == (0, "9.9.9\n")
    code, out, _ = run(client, "aziende", "--json")
    assert code == 0 and json.loads(out)[0]["active"] is True


def test_wrong_arguments(client):
    assert run(client)[0] == cli.EXIT_USAGE
    assert run(client, "invia")[0] == cli.EXIT_USAGE
    assert run(client, "analizza", "x.pdf", "--tipo", "BOH")[0] == cli.EXIT_USAGE


def test_analyze_does_not_send(client, tmp_path):
    configure(client)
    code, out, _ = run(client, "analizza", pdf(tmp_path, ROSSI, BIANCHI), "--json")
    data = json.loads(out)
    assert code == 0 and [b["cf"] for b in data["buste"]] == [ROSSI, BIANCHI]
    assert data["buste"][0]["email"] == "rossi@example.com"
    assert all_sent() == []


def test_send_without_confirmation_is_a_dry_run(client, tmp_path):
    configure(client)
    code, out, _ = run(client, "invia", pdf(tmp_path, ROSSI, BIANCHI))
    assert code == 0 and "Simulazione" in out
    assert all_sent() == []


def test_send_with_confirmation(client, tmp_path):
    configure(client)
    code, out, err = run(client, "invia", pdf(tmp_path, ROSSI, BIANCHI), "--conferma", "--json")
    data = json.loads(out)  # progress lines go to stderr: stdout stays valid JSON
    assert code == 0 and data["inviate"] == 2
    assert [line.split(":")[0] for line in err.splitlines()] == ["Invio 1/2", "Invio 2/2"]
    assert set().union(*(attachment_cfs(m)[0] for m in all_sent())) == {ROSSI, BIANCHI}
    history = client.get("/api/history").json()
    assert {h["cf"] for h in history["rows"] if h["stato"] == "OK"} == {ROSSI, BIANCHI}


def test_missing_email_blocks_unless_skipped(client, tmp_path):
    configure(client)
    path = pdf(tmp_path, ROSSI, UNKNOWN)
    code, _, err = run(client, "invia", path, "--conferma")
    assert code == cli.EXIT_BLOCKED and "senza email" in err and all_sent() == []
    code, _, _ = run(client, "invia", path, "--conferma", "--salta-senza-email")
    assert code == 0 and [m["To"] for m in all_sent()] == ["rossi@example.com"]


def test_anomalies_block_the_send(client, tmp_path):
    configure(client)
    path = tmp_path / "rotto.pdf"
    # Rossi's pages are not contiguous: a doubtful split must be checked in the app
    make_pdf(path, [header(ROSSI), header(BIANCHI), header(ROSSI)])
    code, _, err = run(client, "invia", str(path), "--conferma", "--salta-senza-email")
    assert code == cli.EXIT_BLOCKED and "anomalie" in err
    assert all_sent() == []


def test_test_send_goes_to_sender(client, tmp_path):
    configure(client)
    code, out, _ = run(client, "invia", pdf(tmp_path, ROSSI, BIANCHI), "--prova")
    sent = all_sent()
    assert code == 0 and len(sent) == 1 and sent[0]["To"] == "me@example.com"
    assert sent[0]["Subject"].startswith("[PROVA]")


def test_not_configured_and_bad_inputs(client, tmp_path):
    code, _, err = run(client, "invia", pdf(tmp_path, ROSSI), "--conferma")
    assert code == cli.EXIT_ERROR and "non configurato" in err
    assert run(client, "analizza", str(tmp_path / "manca.pdf"))[0] == cli.EXIT_ERROR
    (tmp_path / "finto.pdf").write_text("ciao")
    assert run(client, "analizza", str(tmp_path / "finto.pdf"))[0] == cli.EXIT_ERROR
    assert run(client, "analizza", pdf(tmp_path, ROSSI), "--azienda", "nessuna")[0] == cli.EXIT_ERROR


def test_cli_does_not_touch_the_app_batch(client, tmp_path):
    configure(client)
    from tests.test_api import upload
    batch = upload(client, tmp_path, [header(ROSSI)])
    run(client, "analizza", pdf(tmp_path, BIANCHI, name="altro.pdf"))
    assert client.get(f"/api/batches/{batch['id']}").status_code == 200


def test_second_run_does_not_send_again(client, tmp_path):
    configure(client)
    path = pdf(tmp_path, ROSSI, BIANCHI)
    assert run(client, "invia", path, "--conferma")[0] == 0
    code, _, err = run(client, "invia", path, "--conferma")
    assert code == cli.EXIT_BLOCKED and "già inviate" in err and len(all_sent()) == 2
    assert run(client, "invia", path, "--conferma", "--reinvia")[0] == 0
    assert len(all_sent()) == 4


def test_argument_errors_are_in_italian(client, capsys):
    import argparse
    original = argparse._
    assert run(client, "invia")[0] == cli.EXIT_USAGE
    err = capsys.readouterr().err  # argparse writes to the real stderr
    assert err.startswith("uso: ") and "errore: mancano questi argomenti: pdf" in err
    assert argparse._ is original  # only swapped while parsing
