import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))

from skoda import api, demo                                   # noqa: E402
from skoda.abfrage import Abfrage, ladevorgaenge              # noqa: E402
from skoda.ansicht import ansicht, zusammenfuehren            # noqa: E402
from skoda.speicher import EingabeFehler, Speicher            # noqa: E402
from skoda.web import Server, handler_bauen                   # noqa: E402

VIN = "TMBJJ7NX0RY000000"
KEY = "test-schluessel-123"


class FalscheSkoda(BaseHTTPRequestHandler):
    status, kopf, inhalt, gesehen = 200, {}, {}, []

    def log_message(self, *a):
        pass

    def do_GET(self):
        type(self).gesehen.append((self.path, self.headers.get("X-API-Key")))
        roh = json.dumps(type(self).inhalt).encode()
        self.send_response(type(self).status)
        for n, w in type(self).kopf.items():
            self.send_header(n, w)
        self.send_header("Content-Length", str(len(roh)))
        self.end_headers()
        self.wfile.write(roh)


def starten(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}"


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FalscheSkoda)
        cls.basis = starten(cls.server)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setze(self, status=200, inhalt=None, kopf=None):
        FalscheSkoda.status, FalscheSkoda.kopf, FalscheSkoda.gesehen = status, kopf or {}, []
        FalscheSkoda.inhalt = inhalt if inhalt is not None else demo.antwort(vin=VIN)

    def test_abruf(self):
        self.setze(kopf={"RateLimit-Remaining": "17", "RateLimit-Limit": "20", "RateLimit-Reset": "60",
                         "X-API-Key-Expires-At": "2027-01-01T00:00:00Z"})
        daten, info = api.abrufen(VIN, KEY, self.basis)
        self.assertEqual(FalscheSkoda.gesehen, [(f"/api/v1/vehicles/{VIN}", KEY)])
        self.assertEqual((info["rest"], info["limit"]), (17, 20))
        self.assertIsNotNone(info["ablauf"])
        self.assertEqual(ansicht(daten["vehicle"])["soc"], 62)

    def test_fehlerarten(self):
        limit = {"type": "https://x/errors/rate-limit-exceeded"}
        busy = {"type": "https://x/errors/vehicle-not-accepting-requests"}
        for status, inhalt, art in ((401, {}, "auth"), (403, {}, "auth"), (429, limit, "limit"),
                                    (429, busy, "fahrzeug"), (500, {}, "netz"), (200, {"x": 1}, "antwort")):
            self.setze(status, inhalt, {"Retry-After": "120"})
            with self.assertRaises(api.ApiFehler) as e:
                api.abrufen(VIN, KEY, self.basis)
            self.assertEqual(e.exception.art, art, status)

    def test_keine_umleitung(self):
        self.setze(302, {}, {"Location": self.basis + "/anderswo"})
        with self.assertRaises(api.ApiFehler):
            api.abrufen(VIN, KEY, self.basis)
        self.assertEqual(len(FalscheSkoda.gesehen), 1)


class AbfrageTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.speicher = Speicher(self.ordner.name)
        self.speicher.aendern(VIN, KEY, 5)
        self.t = 1_800_000_000.0
        self.ergebnis = None

    def tearDown(self):
        self.ordner.cleanup()

    def holen(self, *_):
        if isinstance(self.ergebnis, api.ApiFehler):
            raise self.ergebnis
        return self.ergebnis or (demo.antwort(t=self.t, vin=VIN), {"rest": 19, "limit": 20})

    def neu(self):
        return Abfrage(self.speicher, holen=self.holen, uhr=lambda: self.t)

    def test_intervall_und_neustart(self):
        a = self.neu()
        a.einmal()
        self.assertEqual(a.naechste(), self.t + 300)
        self.assertEqual(self.neu().naechste(), self.t + 300)   # Neustart verbraucht nichts
        a.anfordern()
        self.assertEqual(a.naechste(), self.t + 60)

    def test_limit_sperrt_auch_den_knopf(self):
        a = self.neu()
        self.ergebnis = api.ApiFehler("limit", "voll", {"warten": 1000, "rest": 0})
        a.einmal()
        a.anfordern()
        self.assertEqual(a.naechste(), self.t + 1005)

    def test_abgelehnter_schluessel_stoppt(self):
        a = self.neu()
        self.ergebnis = api.ApiFehler("auth", "abgelehnt")
        a.einmal()
        self.assertIsNone(a.naechste())
        a.neu_einrichten(self.speicher.aendern(VIN, "neuer-schluessel-1", 5))
        self.assertIsNotNone(a.naechste())

    def test_fehlender_abschnitt_bleibt(self):
        a = self.neu()
        a.einmal()
        ohne = demo.antwort(t=self.t + 300, vin=VIN)
        del ohne["vehicle"]["charging"]
        ohne["errors"] = [{"type": "CHARGING_UNAVAILABLE"}]
        self.ergebnis = (ohne, {})
        self.t += 300
        a.einmal()
        self.assertEqual(ansicht(a.stand["fahrzeug"])["soc"], 62)
        self.assertEqual(len(a.verlauf), 1)

    def test_andere_vin_loescht_daten(self):
        a = self.neu()
        a.einmal()
        a.neu_einrichten(self.speicher.aendern("TMBJJ7NX0RY000001", KEY, 5))
        self.assertIsNone(a.stand["fahrzeug"])
        self.assertEqual(a.verlauf, [])

    def test_eingaben(self):
        for vin, key, iv in (("kurz", KEY, 5), (VIN, "mit leer zeichen", 5), (VIN, KEY, 1),
                             ("TMBJJ7NX0RY000002", "", 5)):
            with self.assertRaises(EingabeFehler):
                self.speicher.aendern(vin, key, iv)


class AnsichtTest(unittest.TestCase):
    def test_leer_und_kaputt(self):
        for f in ({}, {"charging": None, "status": {"overall": None}}, {"fuelStatus": "x"}):
            self.assertIsNone(ansicht(f)["soc"])

    def test_zusammenfuehren_nur_voruebergehend(self):
        f, v = zusammenfuehren({}, [{"type": "CHARGING_UNSUPPORTED"}], {"charging": {"a": 1}})
        self.assertEqual((f, v), ({}, []))

    def test_ladevorgang(self):
        p = [{"t": i * 600, "soc": s, "kw": 11, "z": z} for i, (s, z) in enumerate(
            [(40, "CONNECT_CABLE"), (41, "CHARGING"), (50, "CHARGING"), (55, "CONNECT_CABLE")])]
        v = ladevorgaenge(p)
        self.assertEqual([(x["von"], x["bis"]) for x in v], [(41, 55)])


class WebTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        speicher = Speicher(self.ordner.name)
        speicher.aendern(VIN, KEY, 5)
        abfrage = Abfrage(speicher, holen=demo.holen)
        self.server = Server(("127.0.0.1", 0), handler_bauen(WURZEL / "web", abfrage, False))
        self.basis = starten(self.server)
        self.oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.ordner.cleanup()

    def status(self, pfad, kopf=None, daten=None):
        try:
            with self.oeffner.open(urllib.request.Request(self.basis + pfad, daten, kopf or {}), timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_schluessel_bleibt_geheim(self):
        for pfad in ("/api/konfig", "/api/data", "/api/werte", "/api/verlauf"):
            code, inhalt = self.status(pfad)
            self.assertEqual(code, 200)
            self.assertNotIn(KEY.encode(), inhalt)

    def test_schutz(self):
        koerper = json.dumps({"vin": VIN, "schluessel": "", "intervall": 10}).encode()
        self.assertEqual(self.status("/api/konfig", daten=koerper)[0], 403)
        self.assertEqual(self.status("/api/konfig", {"X-Skoda-Dashboard": "1"}, koerper)[0], 200)
        self.assertEqual(self.status("/api/data", {"Host": "boese.example.com"})[0], 403)
        self.assertEqual(self.status("/..%2Fapp.py")[0], 404)


if __name__ == "__main__":
    unittest.main()
