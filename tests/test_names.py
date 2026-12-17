"""Employee names read from the payslip and added to the employee list from the review step."""
from modules.splitter import find_name
from tests.test_api import client, configure, upload  # noqa: F401 - fixture
from tests.test_core import EMPLOYER, UNKNOWN, ROSSI, header, with_check

DE_LUCA = with_check("DLCMGR75D50F205")  # De Luca Maria Grazia


def test_name_matches_cf_letters():
    assert find_name(f"Dipendente {ROSSI}\nROSSI MARIO", ROSSI) == ("Mario", "Rossi")
    assert find_name(f"MARIO ROSSI {ROSSI}", ROSSI) == ("Mario", "Rossi")
    assert find_name(f"Cognome e nome: DE LUCA MARIA GRAZIA\nC.F. {DE_LUCA}", DE_LUCA) == ("Maria Grazia", "De Luca")
    assert find_name(f"NERI LUCA\n{UNKNOWN}", UNKNOWN) == ("Luca", "Neri")


def test_no_guess_when_letters_do_not_match():
    assert find_name(f"Dipendente {ROSSI}\nBIANCHI LUIGIA", ROSSI) == ("", "")
    assert find_name(f"ROSSI MARIO\n{EMPLOYER}", ROSSI) == ("", "")  # CF not on the page
    far = "\n".join([f"ROSSI MARIO"] + ["riga"] * 10 + [ROSSI])
    assert find_name(far, ROSSI) == ("", "")  # too far from the CF


def test_unknown_employee_named_and_added(client, tmp_path):
    configure(client)
    b = upload(client, tmp_path, [header(ROSSI), header(UNKNOWN) + ["NERI LUCA"]])
    new = next(r for r in b["results"] if r["cf"] == UNKNOWN)
    assert (new["nome"], new["cognome"], new["known"], new["email"]) == ("Luca", "Neri", False, None)
    assert "Neri" in new["file"]
    assert next(r for r in b["results"] if r["cf"] == ROSSI)["known"]

    bad = client.post(f"/api/batches/{b['id']}/employees",
                      json={"rows": [{"cf": UNKNOWN, "email": "non-valida", "nome": "Luca", "cognome": "Neri"}]})
    assert bad.status_code == 400 and "Email non valida" in bad.json()["detail"]
    missing = client.post(f"/api/batches/{b['id']}/employees",
                          json={"rows": [{"cf": EMPLOYER, "email": "x@example.com"}]})
    assert missing.status_code == 404

    r = client.post(f"/api/batches/{b['id']}/employees",
                    json={"rows": [{"cf": UNKNOWN, "email": "neri@example.com", "nome": "Luca", "cognome": "Neri"}]})
    assert r.status_code == 200, r.text
    row = next(x for x in r.json()["results"] if x["cf"] == UNKNOWN)
    assert (row["email"], row["stato"], row["known"]) == ("neri@example.com", "", True)
    saved = {e["CODICEFISCALE"]: e for e in client.get("/api/employees").json()["rows"]}
    assert saved[UNKNOWN]["EMAIL"] == "neri@example.com" and saved[ROSSI]["EMAIL"] == "rossi@example.com"
