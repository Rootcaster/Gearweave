# Changelog

Notable changes of each published version, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the numbers follow [Semantic Versioning](https://semver.org/): new features raise the middle number, fixes raise the last one.

Patch notes in English, French and German: [releases](https://github.com/Rootcaster/Gearweave/releases).

## [Unreleased]

## [0.3.3] - 2026-12-30

### Fixed

- On Linux, the window stayed black under Wayland with an NVIDIA graphics card: the program now asks for desktop OpenGL, not OpenGL ES.
- On Linux, when the graphics driver refuses OpenGL 3.3, the program tries OpenGL 3.0, X11, then software drawing. If nothing works, a message says so.

## [0.3.2] - 2026-12-30

### Fixed

- Leaving the outfit page during an animation, to create a pack for example, no longer leaves the outfit frozen in its last pose.
- The skin of the last correction is computed on the way back to the outfit page: the former skin stayed when the page was left too early.
- The brushes and the eraser used on a moving outfit act on the point under the mouse, and no longer elsewhere on the outfit.
- The light on a previewed part no longer turns at each picture of the animation.
- Models that hold two different addresses for their data are read like in the game, and no longer stop the program with an error (“index … is out of bounds”).
- A very dense garment takes less memory, with the same result.

## [0.3.1] - 2026-12-29

### Fixed

- Garments of the game whose path shares its index entry with another one (“type 27491”) are read correctly, without the peak of memory.
- Changing the language saves the open project first, then opens it again.

## [0.3.0] - 2026-12-29

### Added

- History, on the left of the workshop: click a step to go back to it, or to restore it.
- “Reuse values”: a tool can start from the values of its last correction on the same part.
- The mouse pointer becomes a brush while a brush is used.

### Changed

- Animations are prepared behind the window as soon as the outfit is open: they start at once, and go on while you correct. After a correction, the picture is brought to the exact shape of the pack within seconds.

## [0.2.0] - 2026-12-28

### Added

- “Duplicate” next to each project: a second project with the same corrections, to try others without changing the first one.
- Restore Brush, in the workshop: rub a spot to bring it back to the converted shape, without undoing the other corrections. Older versions refuse to open an outfit that uses it; a copy of the former file is kept in `projects/before`.

### Changed

- Shorter version numbers: 0.2.0 follows 0.1.0-alpha.8.

### Fixed

- French and German: garments whose names contain a hidden code of the game (long words, unbreakable spaces) are found by the search, and their names are shown without it.

## [0.1.0-alpha.8] - 2026-12-28

### Added

- Animations of the game in the 3D views (walking, running, sitting, emotes…), with pause.
- Corrections limited to the size on screen. Older versions apply them to every size; a copy of the former file is kept in `projects/before`.
- Tool “Move one layer”, for a panel that goes through another one of the same part.

### Fixed

- Clear message when GitHub limits the requests.
- A download no longer replaces a file that arrived in the meantime.

## [0.1.0-alpha.7] - 2026-12-28

### Changed

- More room for the name of the outfit.

### Fixed

- “Corrections made” opens again after a conversion or when an outfit is resumed.

## [0.1.0-alpha.6] - 2026-12-27

### Changed

- The fabric changes at once after “Apply”; the skin follows in the background.
- Outfits already converted open at once in the workshop.

## [0.1.0-alpha.5] - 2026-12-27

### Added

- Yellow bar and “Save again” button when the work cannot be saved.
- Question before leaving an outfit that is not saved.

### Fixed

- The message after an export says that the pack is ready even if the project could not be saved.
- Opening and exporting work when the settings cannot be written.

## [0.1.0-alpha.4] - 2026-12-27

### Added

- The chosen language is remembered.

### Changed

- Clear outline for empty boxes.
- Clearer messages when a file is damaged, missing or protected.

### Fixed

- Settings are better protected if the program stops while saving them.

## [0.1.0-alpha.2] - 2026-12-27

### Added

- Search for a new version on GitHub, once a day at most, and on demand in the settings. It can be turned off.

## [0.1.0-alpha.1] - 2026-12-27

### Added

- First version: the clothes of the game on Tre+, Bibo+, YAB+, Rue+, LavaBod+, TBSE and HR3.
- Search by name with icons, and matching set in one click.
- Removal of pieces, and eraser: the skin of the body comes back below.

[Unreleased]: https://github.com/Rootcaster/Gearweave/compare/v0.3.3...HEAD
[0.3.3]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.3.3
[0.3.2]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.3.2
[0.3.1]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.3.1
[0.3.0]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.3.0
[0.2.0]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.2.0
[0.1.0-alpha.8]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.8
[0.1.0-alpha.7]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.7
[0.1.0-alpha.6]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.6
[0.1.0-alpha.5]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.5
[0.1.0-alpha.4]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.4
[0.1.0-alpha.2]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.2
[0.1.0-alpha.1]: https://github.com/Rootcaster/Gearweave/releases/tag/v0.1.0-alpha.1
