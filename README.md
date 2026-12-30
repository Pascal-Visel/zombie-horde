# Zombie Horde

Ein Android-Spiel, geschrieben in [Blood](https://github.com/anomalyco/blood): Halte die Barrikade,
ziele mit dem Finger, kaufe zwischen den Wellen Waffen, Söldner und Geschütztürme.

## Spielen

Die neueste APK liegt unter **Releases**. Finger halten und ziehen zum Zielen; unten die Waffe wechseln.
Jede fünfte Welle kommt der Schlächter.

## Aufbau

| Datei | Inhalt |
|---|---|
| `core.blood` | Spielregeln: Wellen, Zombies, Waffen, Helfer, Shop |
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
