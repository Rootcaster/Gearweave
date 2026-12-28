<p align="center"><img src="gearweave/gearweave.svg" width="96" alt=""></p>

# Gearweave

[English](README.md) · [Français](README.fr.md) · **Deutsch**

[Website](https://rootcaster.github.io/Gearweave/) · [Herunterladen](https://github.com/Rootcaster/Gearweave/releases)

Gearweave passt die **Kleidung aus Final Fantasy XIV selbst** an den Körper an, den du installiert hast, männlich oder weiblich, und erstellt ein Penumbra-Paket (`.pmp`). Du kannst auch Stücke entfernen: eine Tasche, einen Kragen, einen Ärmel, den unteren Teil eines Mantels. Blender oder 3D-Kenntnisse brauchst du nicht.

> [!WARNING]
> **Noch in Entwicklung, mit vielen Fehlern.** Sieh dir das Ergebnis in Bewegung an, bevor du es benutzt.
>
> Wenn sich ein Kleidungsstück schlecht umwandeln lässt, [nenn mir seinen Namen](https://github.com/Rootcaster/Gearweave/issues/new?template=mod.yml).

## Körper

| Für | Körper |
|---|---|
| Frauen aller Völker außer Lalafell | Tre+, Bibo+, YAB+, Rue+, LavaBod+ |
| Männer der Wiesländer, Hochländer, Elezen, Miqo’te, Au Ra und Viera | TBSE |
| Männer der Roegadyn und Hrothgar | HR3 |

Du brauchst Final Fantasy XIV, [Penumbra](https://github.com/xivdev/Penumbra) und **mindestens einen** dieser Körper. Installiere ihn in Penumbra oder füge seine Datei in Gearweave hinzu. Gearweave enthält keinen Körper, keinen Mod und keine Spieldatei.

## Installieren

Lade die neueste Version von der [Release-Seite](https://github.com/Rootcaster/Gearweave/releases) herunter:

| System | Datei |
|---|---|
| Windows | `Gearweave.exe` |
| Linux | `Gearweave-x86_64.AppImage` oder `Gearweave.flatpak` |

Das Windows-Programm ist nicht signiert, SmartScreen kann daher warnen.

## Aus dem Quellcode oder über die Befehlszeile starten

Python 3.12 oder neuer:

```bash
pip install -r requirements.txt
python -m gearweave
```

Ohne Fenster:

```bash
python -m gearweave --prepare --mods "Pfad/zu/Penumbra-Mods" --game "Pfad/zu/FINAL FANTASY XIV"
python -m gearweave --lang de --search "magitek"
python -m gearweave --lang de --convert "Magitek-Jacke" "Magitek-Hose" --body "YAB+" --chest "Small,Large" --output "Magitek YAB.pmp"
```

## Ein Outfit umwandeln

1. **Erster Start.** Prüfe die beiden Ordner, die Gearweave gefunden hat (Penumbra-Mods und Spiel), und klicke auf **Körper einlesen**.
2. **Wähle die Kleidung.** Suche nach Namen und nimm ein Kleidungsstück pro Platz. **Passendes Set nehmen** füllt die leeren Plätze.
3. **Wähle den Körper** und kreuze eine oder mehrere Größen an.
4. **Umwandeln.** Links das Spiel, rechts dein Outfit.
5. **Exportiere das Paket** und importiere es in Penumbra. Der Körper muss dort ebenfalls aktiviert sein, in derselben Größe.

## Stücke entfernen

In der Werkstatt listet das Feld **Stücke entfernen** links die Teile des Outfits auf. Zeige mit der Maus auf ein Stück, um es rot zu sehen, entferne das Häkchen, um es wegzunehmen, und setze es wieder, um es zurückzuholen.

Du kannst auch direkt am Outfit arbeiten:

- **Stück entfernen**: Klicke darauf, es wird rot, bevor du bestätigst. Die kleinen Teile, die es berühren, etwa Knöpfe und Schnallen, können mit verschwinden.
- **Radierer**: Reibe weg, was verschwinden soll.

Darunter kommt die Haut deines Körpers zurück. Die übrigen 28 Werkzeuge verschieben, skalieren, glätten und formen den Stoff. Alles lässt sich rückgängig machen. Deine Anpassungen gelten für alle Größen, außer du setzt das Häkchen „Nur …“ für die angezeigte Größe.

## Grenzen

- Viele Kleidungsstücke des Spiels teilen sich ein Modell: Das Paket ändert sie alle. Gearweave sagt dir, wie viele.
- Lalafell behalten die Kleidung des Spiels.
- Hüte und Schmuck werden nicht umgewandelt.
- Der Rand, den der Radierer hinterlässt, folgt den Dreiecken des Modells und kann gezackt sein.
- Die Vorschau kann einige Animationen des Spiels abspielen, lange Stoffe schwingen dort aber nicht mit. Prüfe das Ergebnis auch im Spiel.

Ein vorhandenes Paket wird nie überschrieben. Alles läuft auf deinem Computer. Keine deiner Dateien verlässt ihn. Einmal am Tag fragt Gearweave bei GitHub nach, ob es eine neue Version gibt: Das lässt sich in den Einstellungen abschalten. Das Flatpak hat keinen Internetzugang und fragt deshalb nie nach.

## Respekt vor den Autoren

Die Körper gehören ihren Autoren: Lade sie von deren Seiten herunter und prüfe ihre Regeln, bevor du ein Paket teilst, denn es enthält die Haut des Körpers.

## Transparenz

Gearweave entsteht per Vibe Coding, mit Claude und Codex.

## Lizenz

[MIT](LICENSE), © 2026 RootCaster. Python, NumPy, PyOpenGL, Pillow und Qt for Python (LGPL) haben jeweils ihre eigene Lizenz.

Fanprojekt, nicht verbunden mit Square Enix, Penumbra oder den Autoren der Körper. FINAL FANTASY XIV © SQUARE ENIX.
