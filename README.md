<p align="center"><img src="gearweave/gearweave.svg" width="96" alt=""></p>

# Gearweave

**English** · [Français](README.fr.md) · [Deutsch](README.de.md)

[Website](https://rootcaster.github.io/Gearweave/) · [Download](https://github.com/Rootcaster/Gearweave/releases)

Gearweave fits the **clothes of Final Fantasy XIV itself** to the body you installed, for men or for women, and creates a Penumbra pack (`.pmp`). You can also take pieces off: a pouch, a collar, a sleeve, the bottom of a coat. You do not need Blender or any 3D knowledge.

> [!WARNING]
> **Still in development, with many bugs.** Look at the result in motion before using it.
>
> If a garment converts badly, [tell me its name](https://github.com/Rootcaster/Gearweave/issues/new?template=mod.yml).

## Bodies

| For | Bodies |
|---|---|
| Women of every race except Lalafell | Tre+, Bibo+, YAB+, Rue+, LavaBod+ |
| Midlander, Highlander, Elezen, Miqo’te, Au Ra and Viera men | TBSE |
| Roegadyn and Hrothgar men | HR3 |

You need Final Fantasy XIV, [Penumbra](https://github.com/xivdev/Penumbra) and **at least one** of these bodies. Install it in Penumbra, or add its file in Gearweave. Gearweave contains no body, no mod and no game file.

## Install

Download the latest version from the [releases page](https://github.com/Rootcaster/Gearweave/releases):

| System | File |
|---|---|
| Windows | `Gearweave.exe` |
| Linux | `Gearweave-x86_64.AppImage` or `Gearweave.flatpak` |

The Windows program is not signed, so SmartScreen may warn you.

## Run from source, or from the command line

Python 3.12 or newer:

```bash
pip install -r requirements.txt
python -m gearweave
```

Without a window:

```bash
python -m gearweave --prepare --mods "path/to/penumbra mods" --game "path/to/FINAL FANTASY XIV"
python -m gearweave --search "magitek"
python -m gearweave --convert "Magitek Jacket" "Magitek Bottoms" --body "YAB+" --chest "Small,Large" --output "Magitek YAB.pmp"
```

## Convert an outfit

1. **First start.** Check the two folders Gearweave found (Penumbra mods and the game), then click **Read the bodies**.
2. **Choose the clothes.** Search by name and take one garment per place. **Take the matching set** fills the empty places.
3. **Choose the body** and tick one or more sizes.
4. **Convert.** The game is on the left, your outfit on the right.
5. **Export the pack** and import it into Penumbra. The body must be enabled there too, in the same size.

## Take pieces off

In the workshop, the **Remove pieces** panel on the left lists the pieces of the outfit. Point at a piece to see it in red, uncheck it to take it off, check it again to put it back.

You can also work directly on the outfit:

- **Remove a piece**: click it, and it turns red before you confirm. The small pieces that touch it, such as buttons and buckles, can go with it.
- **Eraser**: rub what must go.

The skin of your body comes back below. The other 28 tools move, resize, smooth and sculpt the fabric. You can undo everything. Your corrections apply to every size, unless you tick “Only …” for the size you are looking at.

## Limits

- Many garments of the game share one model: the pack changes all of them. Gearweave tells you how many.
- Lalafell keep the clothes of the game.
- Hats and jewellery are not converted.
- The edge left by the eraser follows the triangles of the model: it can be jagged.
- The preview can play some of the game’s animations, but long fabrics do not swing there. Check the result in game too.

An existing pack is never overwritten. Everything runs on your computer. None of your files leave it. Once a day, Gearweave asks GitHub whether there is a new version: you can turn this off in the settings. The Flatpak has no internet access, so it never asks.

## Respect the authors

The bodies belong to their authors: download them from their pages, and check their rules before sharing a pack, since it contains the skin of the body.

## Transparency

Gearweave is made by vibe coding, with Claude and Codex.

## Licence

[MIT](LICENSE), © 2026 RootCaster. Python, NumPy, PyOpenGL, Pillow and Qt for Python (LGPL) each have their own licence.

Fan project, not affiliated with Square Enix, Penumbra or the authors of the bodies. FINAL FANTASY XIV © SQUARE ENIX.
