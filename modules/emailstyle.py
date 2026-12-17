"""Email bodies: plain (text-like) or branded HTML with the company logo."""
import html
import os
import re

from PIL import Image

LOGO_CID = "logo-azienda"
LOGO_MAX = (480, 160)
COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")


def _paragraphs(text):
    """Plain text -> escaped HTML paragraphs, keeping single line breaks."""
    blocks = [b for b in re.split(r"\n\s*\n", (text or "").strip()) if b.strip()]
    return "".join(
        f'<p style="margin:0 0 14px 0">{html.escape(b).replace(chr(10), "<br>")}</p>' for b in blocks
    )


def render_body(text, settings, has_logo=False, note=None, logo_src=f"cid:{LOGO_CID}", signature=""):
    """Returns the HTML of an email. `note` is an extra paragraph (e.g. protected PDF password hint);
    `signature` is already-sanitized HTML placed under the text."""
    if note:
        text = f"{text}\n\n{note}"
    sig = f'<div style="margin-top:18px">{signature}</div>' if signature else ""
    if settings.get("email_style") != "html":
        return f"<html><body><p>{html.escape(text).replace(chr(10), '<br>')}</p>{sig}</body></html>"

    color = settings.get("brand_color") if COLOR_RE.fullmatch(settings.get("brand_color") or "") else "#1f4e79"
    sender = html.escape(settings.get("sender_name") or "")
    footer = _paragraphs(settings.get("email_footer") or "")
    logo = (f'<img src="{logo_src}" alt="{sender}" style="display:block;max-height:64px;max-width:240px;border:0">'
            if has_logo else f'<span style="font-size:18px;font-weight:600;color:#ffffff">{sender}</span>')
    return f"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:0;background:#f3f4f6">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:24px 0">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:8px;overflow:hidden;font-family:Segoe UI,Arial,sans-serif;font-size:15px;line-height:1.5;color:#1f2937">
<tr><td style="background:{color if not has_logo else '#ffffff'};padding:20px 28px;border-bottom:4px solid {color}">{logo}</td></tr>
<tr><td style="padding:28px">{_paragraphs(text)}{sig}</td></tr>
{f'<tr><td style="padding:16px 28px;background:#f9fafb;color:#6b7280;font-size:13px;border-top:1px solid #e5e7eb">{footer}</td></tr>' if footer else ''}
</table>
<p style="font-family:Segoe UI,Arial,sans-serif;font-size:11px;color:#9ca3af;margin:12px 0 0">Messaggio inviato automaticamente: il documento è riservato al destinatario.</p>
</td></tr></table>
</body></html>"""


def save_logo(src_path, dest_path):
    """Normalizes an uploaded image to a small PNG (keeps transparency)."""
    with Image.open(src_path) as img:
        img.load()
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        img.thumbnail(LOGO_MAX)
        img.save(dest_path, format="PNG", optimize=True)
    return dest_path


def logo_path(company_dir):
    path = os.path.join(company_dir, "logo.png")
    return path if os.path.exists(path) else None
