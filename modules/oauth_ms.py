"""Microsoft 365 sign-in for SMTP (OAuth 2.0 device code flow, public client: no secret).

Each company registers its own app in Microsoft Entra ("Allow public client flows" enabled,
delegated permission SMTP.Send) and enters the Client ID in the settings.
The refresh token is kept in Windows Credential Manager; access tokens only in memory.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import keyring

from modules.store import read_secret, save_secret

KEYRING_SERVICE = "InviaBustePaga-OAuth"
SCOPE = "https://outlook.office.com/SMTP.Send offline_access"
AUTHORITY = "https://login.microsoftonline.com"


class OAuthError(Exception):
    pass


def _post(url, data, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with opener(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            raise OAuthError(f"Errore Microsoft ({e.code})") from e
    except OSError as e:
        raise OAuthError("Impossibile contattare Microsoft: controlla la connessione a internet.") from e


def _tenant(tenant):
    return (tenant or "organizations").strip() or "organizations"


def start_device_flow(client_id, tenant=None, post=_post):
    if not (client_id or "").strip():
        raise OAuthError("Inserisci prima il Client ID dell'app registrata su Microsoft Entra.")
    r = post(f"{AUTHORITY}/{_tenant(tenant)}/oauth2/v2.0/devicecode",
             {"client_id": client_id.strip(), "scope": SCOPE})
    if "device_code" not in r:
        raise OAuthError(_describe(r))
    return {
        "device_code": r["device_code"],
        "user_code": r["user_code"],
        "verification_uri": r.get("verification_uri", "https://microsoft.com/devicelogin"),
        "interval": int(r.get("interval", 5)),
        "expires_at": time.time() + int(r.get("expires_in", 900)),
    }


def poll_device_flow(client_id, tenant, device_code, post=_post):
    """Returns token dict when signed in, None while the user has not finished yet."""
    r = post(f"{AUTHORITY}/{_tenant(tenant)}/oauth2/v2.0/token", {
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        "client_id": client_id.strip(), "device_code": device_code,
    })
    if r.get("error") in ("authorization_pending", "slow_down"):
        return None
    if "access_token" not in r:
        raise OAuthError(_describe(r))
    return r


def refresh_access_token(client_id, tenant, refresh_token, post=_post):
    r = post(f"{AUTHORITY}/{_tenant(tenant)}/oauth2/v2.0/token", {
        "grant_type": "refresh_token", "client_id": client_id.strip(),
        "refresh_token": refresh_token, "scope": SCOPE,
    })
    if "access_token" not in r:
        raise OAuthError(_describe(r))
    return r


def _describe(r):
    code = r.get("error", "")
    if code == "expired_token":
        return "Il codice è scaduto: ripeti l'accesso."
    if code in ("authorization_declined", "access_denied"):
        return "Accesso annullato."
    if code == "invalid_grant":
        return "Accesso Microsoft scaduto o revocato: ripeti l'accesso dalle Impostazioni."
    if code == "unauthorized_client" or "AADSTS7000218" in r.get("error_description", ""):
        return "Nell'app Entra va attivata l'opzione 'Consenti flussi client pubblici'."
    if code == "invalid_client" or "AADSTS700016" in r.get("error_description", ""):
        return "Client ID non valido o app non trovata in questo tenant."
    desc = (r.get("error_description") or code or "errore sconosciuto").split("\r\n")[0]
    return f"Microsoft ha rifiutato l'accesso: {desc}"


class TokenProvider:
    """Gives SMTP a fresh access token, refreshing (and rotating the stored refresh token) as needed."""

    def __init__(self, client_id, tenant, email, post=_post):
        self.client_id, self.tenant, self.email, self.post = client_id, tenant, email, post
        self._token, self._expires = None, 0

    def __call__(self):
        if self._token and time.time() < self._expires - 120:
            return self._token
        refresh = read_secret(KEYRING_SERVICE, self.email)
        if not refresh:
            raise OAuthError("Account Microsoft non collegato: accedi dalle Impostazioni.")
        r = refresh_access_token(self.client_id, self.tenant, refresh, post=self.post)
        if r.get("refresh_token"):
            save_secret(KEYRING_SERVICE, self.email, r["refresh_token"])
        self._token, self._expires = r["access_token"], time.time() + int(r.get("expires_in", 3600))
        return self._token


def save_refresh_token(email, token_response):
    save_secret(KEYRING_SERVICE, email, token_response["refresh_token"])


def is_connected(email):
    return bool(email) and bool(read_secret(KEYRING_SERVICE, email))


def disconnect(email):
    try:
        keyring.delete_password(KEYRING_SERVICE, email)
    except Exception:
        pass
