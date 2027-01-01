# Third-Party Code 📦

Every file in this repository that comes from another project, whole or in part, is listed here with its origin and license.
Each of these licenses allows changing the file, passing it on, and using it commercially.

| File | Adapted from | What it reuses | License |
|---|---|---|---|
| `src/animonio/stages/compose/static/fonts/noto-sans-regular.ttf` | `fonts/NotoSans/unhinted/ttf/NotoSans-Regular.ttf` of Noto Sans 2.015 in [notofonts/notofonts.github.io](https://github.com/notofonts/notofonts.github.io), commit `28b15b4` | The font file unchanged, with its license next to it in `fonts/ofl.txt` | [SIL Open Font License 1.1](https://openfontlicense.org) |
| `src/animonio/stages/compose/static/pixi/pixi.min.js` | `dist/pixi.min.js` of the npm package [pixi.js](https://www.npmjs.com/package/pixi.js) 8.23.0, whose archive matched the registry's SHA-512 integrity | The browser bundle unchanged, with its license next to it in `pixi/mit.txt` | [MIT](https://github.com/pixijs/pixijs/blob/dev/LICENSE) |
| `src/animonio/stages/compose/static/three/three.module.js` and `three.core.js` | `build/three.module.js` and `build/three.core.js` of the npm package [three](https://www.npmjs.com/package/three) 0.188.0, whose archive matched the registry's SHA-512 integrity | Both modules unchanged, with their license next to them in `three/mit.txt` | [MIT](https://github.com/mrdoob/three.js/blob/dev/LICENSE) |
| `src/animonio/stages/compose/static/three/gltf-loader.js`, `buffer-geometry-utils.js`, `skeleton-utils.js`, and `outline-effect.js` | `GLTFLoader.js`, `BufferGeometryUtils.js`, `SkeletonUtils.js`, and `OutlineEffect.js` under `examples/jsm/` of the same package | The four modules unchanged but for their file names | [MIT](https://github.com/mrdoob/three.js/blob/dev/LICENSE) |

## Used but Not Included 🧰

The work on Animonio also relies on these projects, of which the repository holds no file.

| Project | Used for | License |
|---|---|---|
| [kevinveenbirkenbach/skills](https://github.com/kevinveenbirkenbach/skills) by Kevin Veen-Birkenbach | The agent skills that [AGENTS.md](AGENTS.md#skills-) asks for; whoever works with an agent installs them into folders that git ignores | [MIT](https://github.com/kevinveenbirkenbach/skills/blob/master/LICENSE); the skills by others that it installs keep their own licenses |
| [Zensical](https://github.com/zensical/zensical) | The theme, the search, and the scripts of the documentation website that `make website` builds | [MIT](https://github.com/zensical/zensical/blob/master/LICENSE.md) |
