"""Regelmäßige Abfrage, Kontingent-Schutz und Verlauf."""

import threading
import time

from . import api
from .ansicht import ansicht, zusammenfuehren
from .speicher import VERLAUF_TAGE

MINDESTABSTAND = 60      # Sekunden zwischen zwei Anfragen, auch beim Knopf


class Abfrage:
    def __init__(self, speicher, holen=api.abrufen, uhr=time.time):
        self.speicher, self.holen, self.uhr = speicher, holen, uhr
        self.sperre = threading.RLock()
        self.wecker = threading.Event()
        self.ende = False
        self.faden = None
        self.generation = 0
        self.jetzt_gewuenscht = False
        self.laeuft = False
        self._laden()

    # ---------------------------------------------------------------- Zustand
    def _leer(self):
        return {"vin": self.speicher.konfig["vin"], "fahrzeug": None, "veraltet": [], "fehlerliste": [],
                "abruf": None, "versuch": None, "gesperrt_bis": None, "rest": None, "limit": None,
                "reset_um": None, "ablauf": None, "fehler": None, "fehlerart": None}

    def _laden(self):
        self.stand = self._leer()
        alt = self.speicher.lesen("stand.json", {})
        if isinstance(alt, dict) and alt.get("vin") == self.stand["vin"]:
            self.stand.update({k: v for k, v in alt.items() if k in self.stand})
        verlauf = self.speicher.lesen("verlauf.json", {})
        passt = isinstance(verlauf, dict) and verlauf.get("vin") == self.stand["vin"]
        self.verlauf = verlauf.get("punkte", []) if passt else []

    def eingerichtet(self):
        k = self.speicher.konfig
        return bool(k["vin"] and k["schluessel"])

    def neu_einrichten(self, andere_vin):
        with self.sperre:
            self.generation += 1
            if andere_vin:
                self.stand, self.verlauf = self._leer(), []
            else:  # neuer Schlüssel: Kontingent gilt je VIN und bleibt bestehen
                if self.stand["fehlerart"] == "auth":
                    self.stand.update(fehler=None, fehlerart=None, versuch=None)
                self.stand["ablauf"] = None
            self.speicher.schreiben("stand.json", self.stand)
        self.wecker.set()

    # ---------------------------------------------------------------- Planung
    def _sperrzeit(self):
        """Frühester Zeitpunkt, den Kontingent und 429-Antworten erlauben."""
        s, jetzt = self.stand, self.uhr()
        bis = s["gesperrt_bis"] or 0
        if s["rest"] == 0 and s["reset_um"] and s["reset_um"] > jetzt:
            bis = max(bis, s["reset_um"] + 5)
        return bis

    def naechste(self):
        """Zeitpunkt der nächsten Abfrage oder None (nicht eingerichtet / Schlüssel abgelehnt)."""
        with self.sperre:
            if not self.eingerichtet() or self.stand["fehlerart"] == "auth":
                return None
            versuch = self.stand["versuch"]
            faellig = self.uhr()
            if versuch and versuch <= faellig + MINDESTABSTAND:   # Uhr nicht zurückgestellt
                abstand = MINDESTABSTAND if self.jetzt_gewuenscht else self.speicher.konfig["intervall"] * 60
                faellig = versuch + abstand
            return max(faellig, self._sperrzeit())

    def anfordern(self):
        """Knopf „Jetzt abfragen“. Gibt einen Hinweistext zurück."""
        with self.sperre:
            if not self.eingerichtet():
                return "Bitte zuerst unter Einstellungen VIN und Schlüssel eintragen."
            if self.stand["fehlerart"] == "auth":
                return self.stand["fehler"]
            self.jetzt_gewuenscht = True
            warten = int((self.naechste() or 0) - self.uhr())
        self.wecker.set()
        if warten > 1:
            return f"Vorgemerkt – Abfrage in {warten} s (Schutz des Kontingents)."
        return "Abfrage läuft …"

    # ---------------------------------------------------------------- Abfrage
    def einmal(self):
        with self.sperre:
            if not self.eingerichtet():
                return
            generation = self.generation
            vin, schluessel = self.speicher.konfig["vin"], self.speicher.konfig["schluessel"]
            self.stand["versuch"] = self.uhr()
            self.jetzt_gewuenscht = False
            self.laeuft = True
            # Vorher sichern: auch nach einem Neustart zählt dieser Versuch.
            self.speicher.schreiben("stand.json", self.stand)
        antwort = fehler = None
        info = {}
        try:
            antwort, info = self.holen(vin, schluessel)
        except api.ApiFehler as exc:
            fehler, info = exc, exc.kopf
        except Exception as exc:   # der Abfragefaden darf nie sterben
            fehler = api.ApiFehler("antwort", f"Unerwarteter Fehler: {type(exc).__name__}")
        with self.sperre:
            self.laeuft = False
            if generation != self.generation:
                return             # Einstellungen wurden währenddessen geändert
            s = self.stand
            for name in ("rest", "limit", "reset_um", "ablauf"):
                if info.get(name) is not None:
                    s[name] = info[name]
            if fehler:
                s["fehler"], s["fehlerart"] = str(fehler), fehler.art
                if fehler.art == "limit":
                    warten = info.get("warten")
                    if warten is None:
                        warten = max(0, (s["reset_um"] or 0) - self.uhr()) or 900
                    s["gesperrt_bis"] = self.uhr() + warten + 5
                elif fehler.art == "fahrzeug":
                    s["gesperrt_bis"] = self.uhr() + (info.get("warten") or 900)
            else:
                liste = [e for e in antwort.get("errors") or [] if isinstance(e, dict)]
                fahrzeug, veraltet = zusammenfuehren(antwort["vehicle"], liste, s["fahrzeug"])
                s.update(fahrzeug=fahrzeug, veraltet=veraltet, abruf=self.uhr(), fehler=None,
                         fehlerart=None, gesperrt_bis=None,
                         fehlerliste=[str(e.get("type", ""))[:80] for e in liste])
                self._merken(ansicht(fahrzeug), veraltet)
            self.speicher.schreiben("stand.json", s)

    def _merken(self, a, veraltet):
        if a["soc"] is None or "charging" in veraltet:
            return
        zeit = a["stand_fahrzeug"] or self.uhr()
        punkt = {"t": round(zeit), "soc": a["soc"], "km": a["reichweite_km"],
                 "kw": a["laden"]["leistung_kw"], "z": a["laden"]["zustand_roh"], "odo": a["km_stand"]}
        if self.verlauf:
            letzter = self.verlauf[-1]
            if punkt["t"] <= letzter["t"]:
                return
        grenze = self.uhr() - VERLAUF_TAGE * 86400
        self.verlauf = [p for p in self.verlauf if p["t"] >= grenze] + [punkt]
        self.speicher.schreiben("verlauf.json", {"vin": self.stand["vin"], "punkte": self.verlauf})

    # ---------------------------------------------------------------- Faden
    def _schleife(self):
        while not self.ende:
            faellig = self.naechste()
            if faellig is not None and faellig <= self.uhr():
                self.einmal()
                continue
            self.wecker.wait(None if faellig is None else min(faellig - self.uhr(), 30))
            self.wecker.clear()

    def start(self):
        self.faden = threading.Thread(target=self._schleife, daemon=True)
        self.faden.start()

    def stopp(self):
        self.ende = True
        self.wecker.set()
        if self.faden:
            self.faden.join(timeout=3)


def ladevorgaenge(punkte):
    """Zusammenhängende „CHARGING“-Punkte zu Ladevorgängen bündeln (neueste zuerst)."""
    fertig, offen = [], None
    for p in punkte:
        if offen and p["t"] - offen["ende"] > 3 * 3600:
            fertig.append(offen)
            offen = None
        if p["z"] == "CHARGING":
            if offen is None:
                offen = {"start": p["t"], "ende": p["t"], "von": p["soc"], "bis": p["soc"], "max_kw": p["kw"]}
            offen.update(ende=p["t"], bis=p["soc"], max_kw=max(offen["max_kw"] or 0, p["kw"] or 0))
        elif offen:
            offen.update(ende=p["t"], bis=max(offen["bis"], p["soc"]))
            fertig.append(offen)
            offen = None
    if offen:
        fertig.append(offen)
    return fertig[::-1]
