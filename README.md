# Skoda-Dashboard-MK1

Version **1.1.0** – zeigt die Daten eines Škoda (z. B. Epiq) auf einer Webseite im eigenen Netzwerk.
Privates Projekt, kein Produkt von Škoda.

## Woher die Daten kommen

Das Auto lässt sich nach heutigem Stand **nicht direkt per WLAN** auslesen. Es meldet seine Daten an Škoda,
und das Programm holt sie von dort über die offizielle
[MyŠkoda Public API](https://public.api.connect.skoda-auto.cz/docs):

```
Auto ──Mobilfunk──▶ Škoda-Server ◀──Internet (HTTPS)── Dashboard ◀──Heimnetz── Handy / iPad / PC
```

Der Rechner mit dem Dashboard braucht also Internet. Die Anzeige, die Einstellungen und der Verlauf bleiben bei dir.

## Voraussetzungen

- Škoda Connect in der MyŠkoda-App aktiv, Fahrzeug im eigenen Konto
- MyŠkoda-App ab Version 8.16
- Zugriffsschlüssel: in der App unter **Profil → Smart Home** erstellen (wird nur einmal angezeigt)
- Fahrgestellnummer (VIN)

## Start

1. exe aus dem Release bzw. den GitHub-Actions-Artefakten entpacken und starten.
2. Windows-Firewall: Zugriff im **privaten** Netzwerk erlauben.
3. Im Browser unter **Einstellungen** VIN und Schlüssel eintragen.
4. Andere Geräte: `http://<IP-des-PCs>:8110` (die Adresse steht im Programmfenster).
   Auf dem iPad über *Teilen → Zum Home-Bildschirm* als Web-App ablegen.

| Option | Wirkung |
|---|---|
| `--demo` | erfundene Daten, ohne Auto und Internet |
| `--port 8111` | anderer Port (Standard 8110) |
| `--host 127.0.0.1` | nur auf diesem PC erreichbar |
| `--daten <Ordner>` | anderer Speicherort |
| `--kein-browser` | Browser nicht öffnen |

Mit Python 3.11 oder neuer läuft es auch ohne exe (`python app.py`), keine Zusatzpakete nötig.

## Anzeige

Akkustand, Reichweite, Ladeziel, Ladeleistung und Restzeit, Verriegelung, Türen, Fenster, Kofferraum,
Haube, Licht, Klimatisierung, Kilometerstand, Parkposition, Verlauf (90 Tage), Ladevorgänge und alle
empfangenen Rohwerte. Was dein Auto wirklich liefert, hängt von Modell und gebuchten Diensten ab.

Das Programm **liest nur** und sendet keine Befehle ans Auto.

## MQTT

Reiter **MQTT**: Broker eintragen, Haken bei *Werte an den Broker senden*, speichern. Jeder Wert hat ein
eigenes Thema, z. B. `skoda/akku/ladestand` oder `skoda/laden/leistung_kw`; Ja/Nein wird als `1`/`0` gesendet.

- Pro Wert wählbar, ob er gesendet wird. Die Parkposition ist anfangs abgewählt.
- Basis-Thema frei wählbar oder leer.
- `<basis>/status` meldet `online` / `offline` (auch beim Absturz, per Last Will).
- Geänderte Werte gehen sofort raus, alle zusätzlich jede Minute. Neue Werte vom Auto gibt es nur im Abfrageintervall.
- `<basis>/abfrage/ok` ist `0`, wenn die letzte Abfrage bei Škoda fehlschlug.
- Nur Senden, ohne TLS. Das Passwort steht unverschlüsselt in `daten/mqtt.json`.

## iPad-Web-App

Seite in Safari öffnen, dann *Teilen → Zum Home-Bildschirm*. Das eigene Symbol (Akkuring, Blitz, Auto)
wird automatisch übernommen.

![Symbol](web/icon-192.png)

## Abfragelimit

Škoda erlaubt derzeit 20 Abfragen je Stunde und Fahrzeug, gemeinsam für alle Programme (auch evcc oder
Home Assistant). Standard ist eine Abfrage alle 5 Minuten. Bei Überschreitung wartet das Programm.

## Sicherheit

- Der Schlüssel liegt **unverschlüsselt** in `daten/konfig.json`. Er erlaubt bei Škoda auch Fernbefehle:
  nicht weitergeben und nicht ins Repo legen. In der App lässt er sich widerrufen.
- Die Weboberfläche hat **kein Passwort**. Wer im Heimnetz ist, sieht auch Parkposition und VIN und kann
  die Einstellungen ändern. Keine Portfreigabe ins Internet einrichten.

## Bauen

- **GitHub Actions:** Push auf `main` baut die exe; ein Tag `v1.0.0` legt ein Release an.
- **Ohne Internet:** siehe [offline_build_kit/ANLEITUNG.md](offline_build_kit/ANLEITUNG.md).

## Bilder (Demo-Daten)

![Übersicht](docs/screenshot-uebersicht.png)
![Verlauf](docs/screenshot-verlauf.png)
![Einstellungen](docs/screenshot-einstellungen.png)
![MQTT](docs/screenshot-mqtt.png)
