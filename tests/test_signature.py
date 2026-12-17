import base64
import io

from PIL import Image

from modules import signature
from tests.test_api import FakeSMTP, all_sent, client, configure, upload, wait_job  # noqa: F401
from tests.test_core import ROSSI, header


def png_bytes(color="blue"):
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), color).save(buf, format="PNG")
    return buf.getvalue()


def test_sanitize_strips_active_content(tmp_path):
    dirty = """<html><head><style>p{color:red}</style><script>alert(1)</script></head>
    <body onload="x()"><p class="MsoNormal" style="color:#333">Mario <b>Rossi</b><o:p></o:p></p>
    <a href="javascript:alert(1)" onclick="y()">x</a> <a href="https://example.com">sito</a>
    <div style="background:url(http://evil/t.png)">z</div><iframe src="http://evil"></iframe>
    <img src="http://evil/track.png"><form><input name=a></form><!-- commento --></body></html>"""
    clean = signature.sanitize(dirty, image_dir=str(tmp_path))
    for bad in ("script", "alert", "onload", "onclick", "javascript", "iframe", "url(", "class=",
                "commento", "<form", "<input", "p{color"):
        assert bad not in clean, bad
    assert '<p style="color:#333">Mario <b>Rossi</b></p>' in clean
    assert '<a href="https://example.com" target="_blank" rel="noopener noreferrer">sito</a>' in clean
    assert '<img src="http://evil/track.png">' in clean  # remote images are kept, like any client


def test_images_from_data_uri_and_folder(tmp_path):
    base = tmp_path / "Signatures"
    (base / "Firma_files").mkdir(parents=True)
    (base / "Firma_files" / "image001.png").write_bytes(png_bytes())
    (tmp_path / "segreto.png").write_bytes(png_bytes("red"))
    data = base64.b64encode(png_bytes("green")).decode()
    markup = (f'<img src="Firma_files/image001.png"><img src="data:image/png;base64,{data}">'
              '<img src="../segreto.png"><img src="file:///C:/x.png"><img src="Firma_files/manca.png">')
    out = tmp_path / "out"
    clean = signature.sanitize(markup, base_dir=str(base), image_dir=str(out))
    assert clean == '<img src="firma_files/img1.png"><img src="firma_files/img2.png">'
    assert sorted(p.name for p in out.iterdir()) == ["img1.png", "img2.png"]


def test_txt_signature_is_escaped(tmp_path):
    signature.save(str(tmp_path), "Mario Rossi\n<Ufficio> & paghe".encode("cp1252"), "firma.txt")
    html, inline = signature.load(str(tmp_path))
    assert html == "Mario Rossi<br>&lt;Ufficio&gt; &amp; paghe" and inline == []


def test_outlook_import_cp1252(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    sigs = tmp_path / "roaming" / "Microsoft" / "Signatures"
    (sigs / "Ufficio_files").mkdir(parents=True)
    (sigs / "Ufficio_files" / "image001.png").write_bytes(png_bytes())
    (sigs / "Ufficio.htm").write_bytes(
        '<html><head><meta http-equiv=Content-Type content="text/html; charset=windows-1252"></head>'
        '<body><p>Città di Siena</p><img src="Ufficio_files/image001.png"></body></html>'.encode("cp1252"))
    assert signature.outlook_signatures() == ["Ufficio"]
    company = tmp_path / "company"
    company.mkdir()
    signature.import_outlook(str(company), "Ufficio")
    html, inline = signature.load(str(company))
    assert "Città di Siena" in html and 'src="cid:firma-img1"' in html
    assert inline == [("firma-img1", str(company / "firma_files" / "img1.png"))]
    try:
        signature.import_outlook(str(company), "../../altro")
        raise AssertionError("path outside the Signatures folder accepted")
    except ValueError:
        pass


def test_signature_api_and_send(client, tmp_path):
    configure(client)
    r = client.post("/api/signature", files={"file": ("firma.exe", b"x")})
    assert r.status_code == 400
    data = base64.b64encode(png_bytes()).decode()
    sig = f'<p>Ufficio <b>Paghe</b></p><img src="data:image/png;base64,{data}">'.encode()
    state = client.post("/api/signature", files={"file": ("firma.htm", sig)}).json()
    assert state["has_signature"] and "data:image/png;base64," in state["html"]

    preview = client.get("/api/email-preview").json()["html"]
    assert "Ufficio <b>Paghe</b>" in preview and "cid:" not in preview

    b = upload(client, tmp_path, [header(ROSSI)])
    client.post(f"/api/batches/{b['id']}/send")
    wait_job(client, b["id"])
    parts = list(all_sent()[0].walk())
    html = next(p for p in parts if p.get_content_type() == "text/html").get_payload(decode=True).decode()
    assert "Ufficio <b>Paghe</b>" in html and 'src="cid:firma-img1"' in html
    assert any(p.get("Content-ID") == "<firma-img1>" for p in parts)

    assert not client.delete("/api/signature").json()["has_signature"]
    assert "Paghe" not in client.get("/api/email-preview").json()["html"]

