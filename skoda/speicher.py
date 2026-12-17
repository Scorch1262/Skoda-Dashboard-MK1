"""Einstellungen, letzter Stand und Verlauf als JSON-Dateien im Ordner daten."""

import json
import os
import re
import threading
from pathlib import Path

VIN_MUSTER = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
INTERVALLE = (4, 5, 10, 15, 30, 60)   # Minuten; Škoda erlaubt 20 Abfragen je Stunde
VERLAUF_TAGE = 90


class EingabeFehler(Exception):
    pass


class Speicher:
    def __init__(self, ordner):
        self.ordner = Path(ordner)
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.sperre = threading.RLock()
        self.konfig = {"vin": "", "schluessel": "", "intervall": 5}
        geladen = self.lesen("konfig.json", {})
        if isinstance(geladen, dict):
            self.konfig.update({k: v for k, v in geladen.items() if k in self.konfig})
        if self.konfig["intervall"] not in INTERVALLE:
            self.konfig["intervall"] = 5

    def lesen(self, name, ersatz):
        try:
            return json.loads((self.ordner / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ersatz

    def schreiben(self, name, inhalt):
        ziel = self.ordner / name
        neu = ziel.with_suffix(".tmp")
        with self.sperre:
            try:
                zugriff = os.open(neu, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(zugriff, "w", encoding="utf-8") as datei:
                    json.dump(inhalt, datei, ensure_ascii=False)
                os.replace(neu, ziel)
            except OSError as fehler:
                print(f"[WARNUNG] {name} konnte nicht gespeichert werden: {fehler}")

    def aendern(self, vin, schluessel, intervall):
        """Leerer Schlüssel = bisherigen behalten. Gibt True zurück, wenn sich die VIN ändert."""
        vin = str(vin or "").replace(" ", "").upper()
        schluessel = str(schluessel or "").strip()
        if not VIN_MUSTER.fullmatch(vin):
            raise EingabeFehler("Die VIN hat 17 Zeichen (ohne I, O und Q).")
        if schluessel and not re.fullmatch(r"[!-~]{8,512}", schluessel):
            raise EingabeFehler("Der Zugriffsschlüssel enthält ungültige Zeichen oder ist zu kurz.")
        if intervall not in INTERVALLE:
            raise EingabeFehler("Ungültiges Abfrageintervall.")
        andere_vin = vin != self.konfig["vin"]
        if not schluessel and (andere_vin or not self.konfig["schluessel"]):
            raise EingabeFehler("Bitte den Zugriffsschlüssel eingeben.")
        with self.sperre:
            self.konfig = {"vin": vin, "schluessel": schluessel or self.konfig["schluessel"],
                           "intervall": intervall}
            self.schreiben("konfig.json", self.konfig)
        return andere_vin
