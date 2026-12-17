"""API-Antwort in die Anzeige umrechnen. Jedes Feld darf fehlen."""

from .api import zeitstempel

# Fehlerkennung der API -> Abschnitt in der Antwort
ABSCHNITTE = {
    "VEHICLE_STATUS": "status", "ODOMETER": "odometer", "PARKING_POSITION": "parkingPosition",
    "CHARGING_PROFILES": "chargingProfiles", "CHARGING": "charging",
    "AIR_CONDITIONING": "airConditioning", "FUEL_STATUS": "fuelStatus",
    "ACTIVE_VENTILATION": "activeVentilation", "AUXILIARY_HEATING": "auxiliaryHeating",
}
NAMEN = {
    "status": "Verriegelung/Türen", "odometer": "Kilometerstand", "parkingPosition": "Parkposition",
    "chargingProfiles": "Ladeprofile", "charging": "Laden", "airConditioning": "Klimatisierung",
    "fuelStatus": "Reichweite", "activeVentilation": "Lüftung", "auxiliaryHeating": "Standheizung",
}
LADEN = {
    "CONNECT_CABLE": "Kein Ladekabel", "CHARGING": "Lädt", "CONSERVING": "Ladung wird gehalten",
    "READY_FOR_CHARGING": "Bereit zum Laden", "DISCHARGING": "Entlädt",
    "CHARGING_INTERRUPTED": "Laden unterbrochen", "CHARGING_ERROR": "Ladefehler",
}
KLIMA = {
    "OFF": "Aus", "COOLING": "Kühlt", "HEATING": "Heizt", "HEATING_AUXILIARY": "Heizt",
    "VENTILATION": "Lüftet", "COMPLETED": "Fertig",
}


def abschnitt_zu_fehler(art):
    for kennung in sorted(ABSCHNITTE, key=len, reverse=True):
        if art.startswith(kennung + "_"):
            return ABSCHNITTE[kennung]
    return None


def zusammenfuehren(neu, fehler, alt):
    """Vorübergehend fehlende Abschnitte aus dem letzten Stand behalten."""
    fahrzeug, veraltet = dict(neu), []
    for eintrag in fehler or []:
        art = str(eintrag.get("type", "")) if isinstance(eintrag, dict) else ""
        name = abschnitt_zu_fehler(art)
        if name and art.endswith("_UNAVAILABLE") and not fahrzeug.get(name) and (alt or {}).get(name):
            fahrzeug[name] = alt[name]
            veraltet.append(name)
    return fahrzeug, veraltet


def _d(wert):
    return wert if isinstance(wert, dict) else {}


def _n(wert):
    return wert if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None


def _erster(*werte):
    return next((w for w in werte if w is not None), None)


def _tri(wert, ja, nein):
    return True if wert == ja else False if wert == nein else None


def ansicht(fahrzeug):
    f = _d(fahrzeug)
    laden = _d(f.get("charging"))
    ls, le = _d(laden.get("status")), _d(laden.get("settings"))
    batterie = _d(ls.get("battery"))
    reich = _d(f.get("fuelStatus"))
    antrieb = _d(reich.get("primaryEngineRange"))
    meter = _n(batterie.get("remainingCruisingRangeInMeters"))
    status = _d(f.get("status"))
    gesamt, teile = _d(status.get("overall")), _d(status.get("detail"))
    klima = _d(f.get("airConditioning"))
    ziel = _d(klima.get("targetTemperature"))
    scheiben = _d(klima.get("windowHeating"))
    park = _d(f.get("parkingPosition"))
    gps = _d(park.get("gpsCoordinates"))

    tueren = _tri(gesamt.get("doors"), "CLOSED", "OPEN")
    if gesamt.get("doorsLocked") in ("OPENED", "TRUNK_OPENED"):
        tueren = False

    zeiten = [zeitstempel(_d(f.get(n)).get("carCapturedTimestamp"))
              for n in ("charging", "status", "odometer", "fuelStatus", "airConditioning")]
    bild = f.get("renderUrl")

    return {
        "name": f.get("name") or "Škoda",
        "kennzeichen": f.get("licensePlate"),
        "bild": bild if isinstance(bild, str) and bild.startswith("https://") else None,
        "stand_fahrzeug": max((z for z in zeiten if z), default=None),
        "soc": _erster(_n(batterie.get("stateOfChargeInPercent")), _n(antrieb.get("currentSoCInPercent"))),
        "reichweite_km": _erster(round(meter / 1000) if meter is not None else None,
                                 _n(reich.get("totalRangeInKm")), _n(antrieb.get("remainingRangeInKm"))),
        "km_stand": _n(_d(f.get("odometer")).get("mileageInKm")),
        "laden": {
            "zustand_roh": ls.get("state"),
            "zustand": LADEN.get(ls.get("state"), ls.get("state")),
            "leistung_kw": _n(ls.get("chargePowerInKw")),
            "tempo_kmh": _n(ls.get("chargingRateInKilometersPerHour")),
            "restzeit_min": _n(ls.get("remainingTimeToFullyChargedInMinutes")),
            "voll_um": zeitstempel(ls.get("fullyChargedAt")),
            "art": ls.get("chargeType") if ls.get("chargeType") in ("AC", "DC") else None,
            "stecker": _tri(ls.get("plugConnectionState"), "CONNECTED", "DISCONNECTED"),
            "ziel": _n(le.get("targetStateOfChargeInPercent")),
            "schonmodus": _tri(le.get("chargingCareMode"), "ACTIVATED", "DEACTIVATED"),
        },
        "schloss": {
            "verriegelt": _tri(gesamt.get("locked"), "YES", "NO"),
            "tueren_zu": tueren,
            "fenster_zu": _tri(gesamt.get("windows"), "CLOSED", "OPEN"),
            "licht_aus": _tri(gesamt.get("lights"), "OFF", "ON"),
            "kofferraum_zu": _tri(teile.get("trunk"), "CLOSED", "OPEN"),
            "haube_zu": _tri(teile.get("bonnet"), "CLOSED", "OPEN"),
        },
        "klima": {
            "zustand_roh": klima.get("state"),
            "zustand": KLIMA.get(klima.get("state")),
            "ziel": _n(ziel.get("value")),
            "einheit": "°F" if ziel.get("unit") == "FAHRENHEIT" else "°C",
            "front": _tri(scheiben.get("front"), "ON", "OFF"),
            "heck": _tri(scheiben.get("rear"), "ON", "OFF"),
        },
        "park": {
            "faehrt": park.get("state") == "IN_MOTION",
            "adresse": park.get("formattedAddress"),
            "lat": _n(gps.get("latitude")),
            "lon": _n(gps.get("longitude")),
        },
    }


def alle_werte(wert, pfad=""):
    """Flache Liste (Name, Wert) für den Reiter „Alle Werte“."""
    if isinstance(wert, dict):
        for name, inhalt in wert.items():
            yield from alle_werte(inhalt, f"{pfad}.{name}" if pfad else str(name))
    elif isinstance(wert, list):
        for nummer, inhalt in enumerate(wert):
            yield from alle_werte(inhalt, f"{pfad}[{nummer}]")
    elif pfad:
        yield pfad, wert
