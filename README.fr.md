<p align="center"><img src="gearweave/gearweave.svg" width="96" alt=""></p>

# Gearweave

[English](README.md) · **Français** · [Deutsch](README.de.md)

[Site](https://rootcaster.github.io/Gearweave/) · [Télécharger](https://github.com/Rootcaster/Gearweave/releases)

Gearweave adapte les **vêtements de Final Fantasy XIV lui-même** au corps que tu as installé, masculin ou féminin, et crée un pack Penumbra (`.pmp`). Tu peux aussi enlever des morceaux : une sacoche, un col, une manche, le bas d’un manteau. Pas besoin de Blender ni de connaissances en 3D.

> [!WARNING]
> **Encore en développement, avec beaucoup de bugs.** Regarde le résultat en mouvement avant de l’utiliser.
>
> Si un vêtement se convertit mal, [donne-moi son nom](https://github.com/Rootcaster/Gearweave/issues/new?template=mod.yml).

## Corps

| Pour | Corps |
|---|---|
| Femmes de toutes les races, sauf les Lalafells | Tre+, Bibo+, YAB+, Rue+, LavaBod+ |
| Hommes Hyurois, Hyurgoths, Élézens, Miqo’te, Ao Ra et Viéras | TBSE |
| Hommes Roegadyns et Hrothgars | HR3 |

Il te faut Final Fantasy XIV, [Penumbra](https://github.com/xivdev/Penumbra) et **au moins un** de ces corps. Installe-le dans Penumbra, ou ajoute son fichier dans Gearweave. Gearweave ne contient aucun corps, aucun mod et aucun fichier du jeu.

## Installer

Télécharge la dernière version sur la [page des versions](https://github.com/Rootcaster/Gearweave/releases) :

| Système | Fichier |
|---|---|
| Windows | `Gearweave.exe` |
| Linux | `Gearweave-x86_64.AppImage` ou `Gearweave.flatpak` |

Le programme Windows n’est pas signé : SmartScreen peut afficher un avertissement.

## Lancer depuis le code source, ou en ligne de commande

Python 3.12 ou plus récent :

```bash
pip install -r requirements.txt
python -m gearweave
```

Sans fenêtre :

```bash
python -m gearweave --prepare --mods "chemin/des/mods penumbra" --game "chemin/de/FINAL FANTASY XIV"
python -m gearweave --lang fr --search "magitek"
python -m gearweave --lang fr --convert "Jaque magitek" "Bas-de-corps magitek" --body "YAB+" --chest "Small,Large" --output "Magitek YAB.pmp"
```

## Convertir une tenue

1. **Premier lancement.** Vérifie les deux dossiers trouvés par Gearweave (mods Penumbra et jeu), puis clique sur **Lire les corps**.
2. **Choisis les vêtements.** Cherche par nom et prends un vêtement par emplacement. **Prendre l’ensemble assorti** remplit les emplacements vides.
3. **Choisis le corps** et coche une ou plusieurs tailles.
4. **Convertis.** Le jeu est à gauche, ta tenue à droite.
5. **Exporte le pack** et importe-le dans Penumbra. Le corps doit y être activé aussi, dans la même taille.

## Enlever des morceaux

Dans l’atelier, le panneau **Enlever des morceaux**, à gauche, liste les morceaux de la tenue. Passe la souris sur un morceau pour le voir en rouge, décoche-le pour l’enlever, recoche-le pour le remettre.

Tu peux aussi agir directement sur la tenue :

- **Enlever un morceau** : clique dessus, il devient rouge avant que tu confirmes. Les petits éléments qui le touchent, comme les boutons et les boucles, peuvent partir avec lui.
- **Gomme** : frotte ce qui doit disparaître.

La peau de ton corps revient dessous. Les 27 autres outils déplacent, redimensionnent, lissent et sculptent le tissu. Tu peux tout annuler. Tes retouches valent pour toutes les tailles, sauf si tu coches « … seulement » pour la taille affichée.

## Limites

- Beaucoup de vêtements du jeu partagent un même modèle : le pack les modifie tous. Gearweave t’indique combien.
- Les Lalafells gardent les vêtements du jeu.
- Les chapeaux et les bijoux ne sont pas convertis.
- Le bord laissé par la gomme suit les triangles du modèle : il peut être en dents de scie.
- L’aperçu peut jouer des animations du jeu, mais les tissus longs n’y balancent pas. Vérifie aussi le résultat en jeu.

Un pack existant n’est jamais écrasé. Tout se passe sur ton ordinateur. Aucun de tes fichiers n’en sort. Une fois par jour, Gearweave demande à GitHub s’il existe une nouvelle version : tu peux le désactiver dans les réglages. Le Flatpak n’a pas accès à internet, il ne le demande donc jamais.

## Respecter les auteurs

Les corps appartiennent à leurs auteurs : télécharge-les sur leurs pages, et vérifie leurs règles avant de partager un pack, puisqu’il contient la peau du corps.

## Transparence

Gearweave est fait en vibe coding, avec Claude et Codex.

## Licence

[MIT](LICENSE), © 2026 RootCaster. Python, NumPy, PyOpenGL, Pillow et Qt for Python (LGPL) ont chacun leur licence.

Projet de fan, sans lien avec Square Enix, Penumbra ou les auteurs des corps. FINAL FANTASY XIV © SQUARE ENIX.
