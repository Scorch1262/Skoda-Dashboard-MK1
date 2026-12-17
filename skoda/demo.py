"""Erfundene Fahrzeugdaten im Format der API (Demo, Tests, Selbsttest)."""

import time
from datetime import datetime, timezone

DEMO_VIN = "TMBDEMO0000000001"


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def antwort(soc=62, laedt=True, t=None, vin=DEMO_VIN):
    t = t or time.time()
    km = round(soc * 3.9)
    stempel = iso(t)
    return {"errors": [], "vehicle": {
        "vin": vin, "name": "Epiq (Demo)", "licensePlate": "XX-DE 123",
        "odometer": {"mileageInKm": 4821, "carCapturedTimestamp": stempel},
        "charging": {
            "isVehicleInSavedLocation": True, "carCapturedTimestamp": stempel,
            "status": {
                "state": "CHARGING" if laedt else "CONNECT_CABLE",
                "chargePowerInKw": 10.8 if laedt else 0, "chargeType": "AC" if laedt else "OFF",
                "chargingRateInKilometersPerHour": 62 if laedt else 0,
                "remainingTimeToFullyChargedInMinutes": max(0, (80 - soc) * 3) if laedt else 0,
                "plugConnectionState": "CONNECTED" if laedt else "DISCONNECTED",
                "battery": {"stateOfChargeInPercent": soc, "remainingCruisingRangeInMeters": km * 1000},
            },
            "settings": {"targetStateOfChargeInPercent": 80, "chargingCareMode": "ACTIVATED"},
        },
        "status": {
            "carCapturedTimestamp": stempel,
            "overall": {"doorsLocked": "YES", "locked": "YES", "doors": "CLOSED",
                        "windows": "CLOSED", "lights": "OFF"},
            "detail": {"sunroof": "UNSUPPORTED", "trunk": "CLOSED", "bonnet": "CLOSED"},
        },
        "airConditioning": {
            "state": "OFF", "carCapturedTimestamp": stempel,
            "targetTemperature": {"value": 21.5, "unit": "CELSIUS"},
            "windowHeating": {"front": "OFF", "rear": "OFF"},
        },
        "parkingPosition": {
            "state": "PARKED", "formattedAddress": "Musterstraße 1, 12345 Musterstadt",
            "gpsCoordinates": {"latitude": 51.0, "longitude": 10.0},
        },
    }}


def verlauf(jetzt=None):
    """Sieben erfundene Tage: tagsüber fahren, nachts laden."""
    jetzt = jetzt or time.time()
    punkte, soc, odo = [], 70.0, 4500
    for i in range(7 * 24 * 4, 0, -1):
        t = jetzt - i * 900
        stunde = datetime.fromtimestamp(t).hour
        laedt = stunde < 5 and soc < 80
        if laedt:
            soc = min(80, soc + 4.5)
        elif stunde in (7, 17):
            soc -= 2.6
            odo += 9
        punkte.append({"t": round(t), "soc": round(soc), "km": round(soc * 3.9), "odo": odo,
                       "kw": 10.8 if laedt else 0, "z": "CHARGING" if laedt else "CONNECT_CABLE"})
    return punkte


def holen(_vin, _schluessel):
    jetzt = time.time()
    return antwort(t=jetzt), {"rest": 19, "limit": 20, "reset_um": jetzt + 3600}
