"""Erzeugt die Programmsymbole (nur beim Ändern des Logos nötig; braucht Pillow).

Motiv: Akkuring mit Blitz über einem Auto. Kein Herstellerlogo.
"""

from pathlib import Path

from PIL import Image, ImageDraw

WURZEL = Path(__file__).resolve().parent.parent
BG, AMBER, TEAL, LINIE = (11, 14, 17), (245, 165, 36), (45, 212, 191), (38, 49, 59)


def zeichnen(n=1024):
    bild = Image.new("RGB", (n, n), BG)
    d = ImageDraw.Draw(bild)
    k = n / 1024
    p = lambda *w: [v * k for v in w]
    d.arc(p(162, 62, 862, 762), 0, 360, fill=LINIE, width=int(62 * k))
    d.arc(p(162, 62, 862, 762), 150, 390, fill=AMBER, width=int(62 * k))
    d.polygon([(x * k, y * k) for x, y in
               ((560, 170), (410, 420), (505, 420), (455, 600), (625, 340), (525, 340))], fill=TEAL)
    # Auto von der Seite
    d.polygon([(x * k, y * k) for x, y in
               ((200, 850), (215, 770), (330, 745), (420, 665), (660, 665), (760, 750), (825, 775),
                (830, 850))], fill=AMBER)
    for x in (335, 690):
        d.ellipse(p(x - 78, 780, x + 78, 936), fill=BG)
        d.ellipse(p(x - 52, 806, x + 52, 910), fill=TEAL)
    return bild


def main():
    gross = zeichnen()
    for name, n in (("icon.png", 64), ("icon-192.png", 192), ("icon-512.png", 512),
                    ("apple-touch-icon.png", 180)):
        gross.resize((n, n), Image.LANCZOS).save(WURZEL / "web" / name)
    gross.resize((256, 256), Image.LANCZOS).save(
        WURZEL / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()
