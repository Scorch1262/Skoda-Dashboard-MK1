"""Nur lesender Zugriff auf die offizielle MyŠkoda Public API.

Doku: https://public.api.connect.skoda-auto.cz/docs
Es gibt genau eine Anfrage: GET /api/v1/vehicles/{vin}.
"""

import email.utils
import json
import time
import urllib.error
import urllib.request
from datetime import datetime

BASIS = "https://public.api.connect.skoda-auto.cz"
ZEITLIMIT = 30


class ApiFehler(Exception):
    """art: auth | limit | fahrzeug | netz | antwort"""

    def __init__(self, art, text, kopf=None):
        super().__init__(text)
        self.art = art
        self.kopf = kopf or {}


class _KeineUmleitung(urllib.request.HTTPRedirectHandler):
    # Der Zugriffsschlüssel darf nie an eine andere Adresse weitergereicht werden.
    def redirect_request(self, *args, **kwargs):
        return None


def _zahl(wert):
    try:
        zahl = int(wert)
    except (TypeError, ValueError):
        return None
    return zahl if zahl >= 0 else None


def zeitstempel(text):
    """ISO- oder HTTP-Datum in Unix-Sekunden, sonst None."""
    if not isinstance(text, str) or not text:
        return None
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            zeit = email.utils.parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    return zeit.timestamp() if zeit.tzinfo else None


def kontingent(kopf, jetzt):
    """Wertet die Kontingent-Kopfzeilen aus (Namen in Kleinbuchstaben)."""
    reset = _zahl(kopf.get("ratelimit-reset"))
    warten = _zahl(kopf.get("retry-after"))
    if warten is None and (bis := zeitstempel(kopf.get("retry-after"))):
        warten = max(0, int(bis - jetzt) + 1)
    return {
        "limit": _zahl(kopf.get("ratelimit-limit")),
        "rest": _zahl(kopf.get("ratelimit-remaining")),
        "reset_um": jetzt + reset if reset is not None else None,
        "warten": warten,
        "ablauf": zeitstempel(kopf.get("x-api-key-expires-at")),
    }


def _problem(inhalt):
    try:
        return str(json.loads(inhalt)["type"]).rsplit("/", 1)[-1][:60]
    except (ValueError, KeyError, TypeError):
        return ""


def abrufen(vin, schluessel, basis=BASIS):
    """Gibt (antwort_dict, kontingent_dict) zurück oder löst ApiFehler aus."""
    anfrage = urllib.request.Request(
        f"{basis}/api/v1/vehicles/{vin}",
        headers={"X-API-Key": schluessel, "Accept": "application/json",
                 "User-Agent": "Skoda-Dashboard-MK1"})
    oeffner = urllib.request.build_opener(_KeineUmleitung)
    try:
        with oeffner.open(anfrage, timeout=ZEITLIMIT) as antwort:
            kopf = {k.lower(): v for k, v in antwort.headers.items()}
            inhalt = antwort.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as fehler:
        kopf = {k.lower(): v for k, v in fehler.headers.items()}
        try:
            problem = _problem(fehler.read(65536))
        except OSError:
            problem = ""
        info = kontingent(kopf, time.time())
        code = fehler.code
        if code == 401:
            text = ("Der Zugriffsschlüssel ist abgelaufen." if problem == "api-key-expired"
                    else "Der Zugriffsschlüssel wird nicht angenommen.")
            raise ApiFehler("auth", text + " Bitte in der MyŠkoda-App einen neuen erstellen.", info)
        if code == 403:
            raise ApiFehler("auth", "Der Schlüssel gilt nicht für diese Fahrgestellnummer (VIN).", info)
        if code == 404:
            raise ApiFehler("auth", "Zu dieser VIN wurde kein Fahrzeug gefunden.", info)
        if code == 429:
            if problem == "vehicle-not-accepting-requests":
                raise ApiFehler("fahrzeug", "Das Fahrzeug nimmt gerade keine Anfragen an.", info)
            raise ApiFehler("limit", "Abfragekontingent bei Škoda aufgebraucht.", info)
        raise ApiFehler("netz" if code >= 500 else "antwort",
                        f"Škoda-Server antwortet mit Fehler {code}.", info)
    except (urllib.error.URLError, OSError) as fehler:
        grund = getattr(fehler, "reason", fehler)
        raise ApiFehler("netz", f"Keine Verbindung zu Škoda ({grund}).") from None

    info = kontingent(kopf, time.time())
    try:
        daten = json.loads(inhalt)
        fahrzeug = daten["vehicle"]
        assert isinstance(fahrzeug, dict)
    except (ValueError, KeyError, TypeError, AssertionError):
        raise ApiFehler("antwort", "Unerwartete Antwort von Škoda.", info) from None
    if fahrzeug.get("vin") not in (None, vin):
        raise ApiFehler("antwort", "Antwort gehört zu einem anderen Fahrzeug.", info)
    return daten, info
