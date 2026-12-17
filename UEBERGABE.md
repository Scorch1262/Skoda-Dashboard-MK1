# Übergabe (Stand v1.1.0)

- `app.py` Start, Demo, Selbsttest
- `skoda/api.py` eine GET-Anfrage · `skoda/abfrage.py` Zeitplan, Kontingent, Verlauf
- `skoda/ansicht.py` Aufbereitung · `skoda/web.py` Webserver · `skoda/demo.py` erfundene Daten
- `skoda/mqtt.py` Client und Themenliste
- Version steht in `skoda/__init__.py`.

## Offen / ungetestet
- Noch nie mit einem echten Fahrzeug oder dem echten Škoda-Server getestet. Feldnamen stammen aus der
  API-Bibliothek `mobility-lab-vsb/skoda-public-api`; welche Abschnitte der Epiq liefert, zeigt erst der
  Reiter „Alle Werte“.
- Windows-Build und `.bat`-Dateien wurden nicht unter Windows ausgeführt.
- MQTT nur gegen `tests/fake_broker.py` getestet.
- Nicht enthalten: MQTT-TLS, Fernbefehle (Laden, Klima).
