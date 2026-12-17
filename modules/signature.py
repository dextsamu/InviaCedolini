"""Email signature imported from a file (.htm/.html/.txt) or from classic Outlook.

The HTML is rebuilt through an allowlist (no scripts, event handlers, forms or remote CSS).
Images are copied next to the signature and sent inline (cid:), like a mail client does.
"""
import base64
import binascii
import html
import os
import re
import shutil
from html.parser import HTMLParser

SIG_FILE = "firma.html"
SIG_DIR = "firma_files"
MAX_HTML = 300_000
MAX_IMAGE = 1_000_000
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif"}
DATA_URI = re.compile(r"data:image/(png|jpeg|gif);base64,([A-Za-z0-9+/=\s]+)", re.I)

ALLOWED_TAGS = {
    "a", "b", "big", "blockquote", "br", "center", "div", "em", "font", "h1", "h2", "h3", "h4", "hr", "i",
    "img", "li", "ol", "p", "small", "span", "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th",
    "thead", "tr", "u", "ul",
}
VOID_TAGS = {"br", "hr", "img"}
DROP_CONTENT = {"script", "style", "head", "title", "xml", "object", "iframe", "embed", "noscript",
                "template", "svg", "math", "form", "select", "textarea", "button"}
ALLOWED_ATTRS = {
    "align", "alt", "bgcolor", "border", "cellpadding", "cellspacing", "color", "colspan", "face", "height",
    "rowspan", "size", "style", "title", "valign", "width",
}
BAD_STYLE = re.compile(r"url\s*\(|expression|javascript|behavior|@import|-moz-binding", re.I)
SAFE_HREF = re.compile(r"(https?:|mailto:|tel:)", re.I)


class _Cleaner(HTMLParser):
    def __init__(self, add_image):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0  # depth inside a dropped element
        self.add_image = add_image  # src -> stored name or None

    def handle_starttag(self, tag, attrs):
        if tag in DROP_CONTENT:
            self.skip += 1
            return
        if self.skip or tag not in ALLOWED_TAGS:
            return
        kept = []
        for name, value in attrs:
            value = value or ""
            if name in ALLOWED_ATTRS and not (name == "style" and BAD_STYLE.search(value)):
                kept.append((name, value))
            elif name == "href" and tag == "a" and SAFE_HREF.match(value.strip()):
                kept.append(("href", value.strip()))
        if tag == "img":
            src = self.add_image(dict(attrs).get("src") or "")
            if not src:
                return
            kept.append(("src", src))
        if tag == "a":
            kept += [("target", "_blank"), ("rel", "noopener noreferrer")]
        rendered = "".join(f' {n}="{html.escape(v, quote=True)}"' for n, v in kept)
        self.out.append(f"<{tag}{rendered}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag in DROP_CONTENT:
            self.skip -= 1

    def handle_endtag(self, tag):
        if tag in DROP_CONTENT:
            self.skip = max(0, self.skip - 1)
            return
        if not self.skip and tag in ALLOWED_TAGS and tag not in VOID_TAGS:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(html.escape(data, quote=False))


def _decode(raw):
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    m = re.search(rb"charset\s*=\s*[\"']?([A-Za-z0-9_-]+)", raw[:4000])
    for enc in ([m.group(1).decode()] if m else []) + ["utf-8", "cp1252"]:
        try:
            return raw.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def _text_to_html(text):
    lines = html.escape(text.strip()).splitlines()
    return "<br>".join(lines)


def sanitize(markup, base_dir=None, image_dir=None):
    """Returns clean HTML. Images (data: URIs, files under base_dir) are copied into image_dir
    and referenced as firma_files/<name>; remote http(s) images are kept as they are."""
    counter = [0]

    def store(data, ext):
        if image_dir is None or len(data) > MAX_IMAGE:
            return None
        os.makedirs(image_dir, exist_ok=True)
        counter[0] += 1
        name = f"img{counter[0]}{ext}"
        with open(os.path.join(image_dir, name), "wb") as f:
            f.write(data)
        return f"{SIG_DIR}/{name}"

    def add_image(src):
        src = src.strip()
        m = DATA_URI.fullmatch(src)
        if m:
            try:
                data = base64.b64decode(re.sub(r"\s", "", m.group(2)), validate=True)
            except (binascii.Error, ValueError):
                return None
            return store(data, ".jpg" if m.group(1).lower() == "jpeg" else f".{m.group(1).lower()}")
        if re.match(r"https?://", src, re.I):
            return src
        if not base_dir or not src or ":" in src or src.startswith(("/", "\\")):
            return None
        from urllib.parse import unquote
        path = os.path.realpath(os.path.join(base_dir, unquote(src)))
        root = os.path.realpath(base_dir)
        ext = os.path.splitext(path)[1].lower()
        if not path.startswith(root + os.sep) or ext not in IMAGE_TYPES or not os.path.isfile(path):
            return None
        with open(path, "rb") as f:
            return store(f.read(MAX_IMAGE + 1), ext)

    cleaner = _Cleaner(add_image)
    cleaner.feed(markup[:MAX_HTML])
    cleaner.close()
    return "".join(cleaner.out).strip()


def save(company_dir, raw, filename, base_dir=None):
    """Imports a signature file, replacing the current one. Returns the clean HTML."""
    ext = os.path.splitext(filename or "")[1].lower()
    if ext not in (".htm", ".html", ".txt"):
        raise ValueError("Formato non supportato: usa un file .htm, .html o .txt")
    if len(raw) > MAX_HTML * 4:
        raise ValueError("File della firma troppo grande.")
    text = _decode(raw)
    delete(company_dir)
    image_dir = os.path.join(company_dir, SIG_DIR)
    clean = _text_to_html(text) if ext == ".txt" else sanitize(text, base_dir, image_dir)
    if not re.sub(r"<[^>]+>|&nbsp;|\s", "", clean) and "<img" not in clean:
        delete(company_dir)
        raise ValueError("La firma è vuota.")
    with open(os.path.join(company_dir, SIG_FILE), "w", encoding="utf-8") as f:
        f.write(clean)
    return clean


def delete(company_dir):
    path = os.path.join(company_dir, SIG_FILE)
    if os.path.exists(path):
        os.remove(path)
    shutil.rmtree(os.path.join(company_dir, SIG_DIR), ignore_errors=True)


def exists(company_dir):
    return os.path.exists(os.path.join(company_dir, SIG_FILE))


def load(company_dir, data_uri=False):
    """Returns (html, inline images). Images become cid: references, or data: URIs for previews."""
    path = os.path.join(company_dir, SIG_FILE)
    if not os.path.exists(path):
        return "", []
    with open(path, encoding="utf-8") as f:
        markup = f.read()
    inline = []

    def resolve(m):
        name = m.group(1)
        file = os.path.join(company_dir, SIG_DIR, name)
        if not os.path.isfile(file):
            return 'src=""'
        if data_uri:
            mime = IMAGE_TYPES.get(os.path.splitext(name)[1].lower(), "image/png")
            with open(file, "rb") as f:
                return f'src="data:{mime};base64,{base64.b64encode(f.read()).decode()}"'
        cid = f"firma-{os.path.splitext(name)[0]}"
        inline.append((cid, file))
        return f'src="cid:{cid}"'

    markup = re.sub(rf'src="{SIG_DIR}/(img\d+\.(?:png|jpg|jpeg|gif))"', resolve, markup)
    return markup, inline


def outlook_dir():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Microsoft", "Signatures")


def outlook_signatures():
    """Names of the signatures of classic Outlook on this PC."""
    folder = outlook_dir()
    if not os.path.isdir(folder):
        return []
    return sorted(os.path.splitext(n)[0] for n in os.listdir(folder) if n.lower().endswith(".htm"))


def import_outlook(company_dir, name):
    if name not in outlook_signatures():
        raise ValueError("Firma di Outlook non trovata.")
    path = os.path.join(outlook_dir(), name + ".htm")
    with open(path, "rb") as f:
        raw = f.read()
    return save(company_dir, raw, path, base_dir=outlook_dir())
