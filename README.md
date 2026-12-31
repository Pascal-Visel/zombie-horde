# Zombie Horde

Ein Android-Spiel, geschrieben in [Blood](https://github.com/anomalyco/blood): Halte die Barrikade,
ziele mit dem Finger, kaufe zwischen den Wellen Waffen, Söldner und Geschütztürme.

## Ausbruch (jede dritte Welle)

Keine Barrikade: Daumen irgendwo aufs Feld legen und ziehen, um zu laufen. Der Held schießt selbst.
Drei Kanister füllen (kurz daneben stehen bleiben), dann durch den Ausgang oben. Belohnung doppelt.
Wellen, die durch 5 teilbar sind, bleiben Bosswellen an der Barrikade.

## Spielen

Die neueste APK liegt unter **Releases**. Finger halten und ziehen zum Zielen; unten die Waffe wechseln.
Jede fünfte Welle kommt ein Boss (Schlächter, Brutmutter, Koloss). Nach jeder Welle wählst du einen
von drei Perks. Rechts liegen Granate, Luftschlag und Zeitlupe; rote Fässer und Versorgungskisten
kannst du abschießen. Alle drei Wellen wechselt der Ort, ab und zu gibt es Blutmond, Stromausfall
oder Gewitter.

## Aufbau

| Datei | Inhalt |
|---|---|
| `core.blood` | Spielregeln: Wellen, Zombies, Waffen, Helfer, Shop |
| `extras.blood` | Perks, Ereignisse, Fähigkeiten, Kisten, Blitz |
| `fx.blood` | Spiegelungen, Bloom, Nebel, Lichtkegel, Wetter, Farbkorrektur |
| `pak.blood` | Software-Renderer: Sprites, Licht, Leuchteffekte, Text |
| `view.blood` | Spielfeld, HUD, Menüs, Touch |
| `main.blood` | Android-Anbindung |
| `native/zombie_native.c` | Assets, Speicherstand, Soundeffekte (im Code erzeugt) |
| `tools/make_assets.py` | zeichnet alle Grafiken nach `assets/game.pak` |

Tests: `core_tests.blood` (`blood test`, ohne die C-Teile des Android-Pakets).

## Signaturschlüssel

CI erzeugt beim ersten Lauf einen Schlüssel und hält ihn im Actions-Cache, damit sich Updates über
die alte Version installieren lassen. GitHub löscht Caches nach 7 Tagen ohne Nutzung; dann muss die
App einmal deinstalliert werden (der Spielstand geht dabei verloren).

Die Schrift in den Grafiken ist Poppins (SIL Open Font License).
