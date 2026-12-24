# Vendored front-end libraries

Shipped with the repository so the desktop software works without internet access
(classroom networks may block CDNs). Files are copied unchanged from the npm registry
tarballs; do not edit them. To update, run `npm pack <package>@<version>` in a temporary
directory, copy the same files, and refresh the hashes below (`sha256sum`).

| Package | Version | Source | Licence |
| --- | --- | --- | --- |
| three | 0.187.0 | <https://registry.npmjs.org/three/-/three-0.187.0.tgz> | MIT (`three/LICENSE`) |
| uplot | 1.6.32 | <https://registry.npmjs.org/uplot/-/uplot-1.6.32.tgz> | MIT (`uplot/LICENSE`) |
| katex | 0.19.1 | <https://registry.npmjs.org/katex/-/katex-0.19.1.tgz> | MIT (`katex/LICENSE`) |

## Files

| Copied file | From (inside the tarball) | sha256 |
| --- | --- | --- |
| `three/three.module.js` | `package/build/three.module.js` | `104f56145899722094556490d787aae0617cc2fc3382f31df02d724ea1aee341` |
| `three/three.core.js` | `package/build/three.core.js` | `613e370f76638fdef83926642bf256dc9615684922de1ce1f63a8583e5d78578` |
| `three/addons/controls/OrbitControls.js` | `package/examples/jsm/controls/OrbitControls.js` | `e7fca2fe9e7670a828af9b28084669a5909445b7f36f1f26cee9bf8f2961c32c` |
| `three/addons/loaders/STLLoader.js` | `package/examples/jsm/loaders/STLLoader.js` | `a07441b8cd812faf8049741fe5e95373b19547e4038694753dfec26fe230a7eb` |
| `three/addons/lines/Line2.js` | `package/examples/jsm/lines/Line2.js` | `69dd2120d4df14208796acf199f80a64d37e042cfa65dc2b98286694b2954194` |
| `three/addons/lines/LineGeometry.js` | `package/examples/jsm/lines/LineGeometry.js` | `b7ec6b0011e3b09dc72e17cfd8e8945295cb2bc8c8aa9aa19e47119680bdad7e` |
| `three/addons/lines/LineMaterial.js` | `package/examples/jsm/lines/LineMaterial.js` | `5f4ba22891c54d50a51e8bab6c648399e919e6832c0d03060fbe1ec7c771a93f` |
| `three/addons/lines/LineSegments2.js` | `package/examples/jsm/lines/LineSegments2.js` | `fcbc20f576e88343cea12131f49b7003d7ab44ede422fcb694e567456022f7a0` |
| `three/addons/lines/LineSegmentsGeometry.js` | `package/examples/jsm/lines/LineSegmentsGeometry.js` | `471f0a954a0c9c59d3d151392f424142a9164a722802f63b371971378a84a1b1` |
| `three/LICENSE` | `package/LICENSE` | `8b378ebe60e2fe500158cb0ac71cb5e8b7d92953c2abcc63a0eb90499653b5bc` |
| `uplot/uPlot.esm.js` | `package/dist/uPlot.esm.js` | `5dd9b3281aa64b461b42d9945f6adb2649d346502b12281a9ae0d46599a80eba` |
| `uplot/uPlot.min.css` | `package/dist/uPlot.min.css` | `df630c6a8d6f8eeaff264b50f73ce5b114f646ffd9a0bb74f049b0a00135fa04` |
| `uplot/LICENSE` | `package/LICENSE` | `8f989229699b4fe2f1a0432d0e9edc338a8a911e250e2d1b01ecd770a5f5b1bd` |
| `katex/katex.mjs` | `package/dist/katex.mjs` | `5f0c3749f8b28ce1a63b68de34d3950bb4aa1a9e0130865e4b09ecc9a250c8b7` |
| `katex/katex.min.css` | `package/dist/katex.min.css` | `00e0b094171b07f58422075f469b4feac2b2f7bce1aeec943c08da4d697f4dcf` |
| `katex/fonts/KaTeX_AMS-Regular.woff2` | `package/dist/fonts/KaTeX_AMS-Regular.woff2` | `0cdd387c9590a1a9f9794560022dbb59654a7d86f187aa0c81495ad42d3a7308` |
| `katex/fonts/KaTeX_Caligraphic-Bold.woff2` | `package/dist/fonts/KaTeX_Caligraphic-Bold.woff2` | `de7701e42cf1f4cf0b766c03fb27977207eee2f4fd5d76fa82188406da43ea4c` |
| `katex/fonts/KaTeX_Caligraphic-Regular.woff2` | `package/dist/fonts/KaTeX_Caligraphic-Regular.woff2` | `5d53e70ad607c2352162dec9e0923fb54ecdafaccbf604cd8dcf7d00facb989b` |
| `katex/fonts/KaTeX_Fraktur-Bold.woff2` | `package/dist/fonts/KaTeX_Fraktur-Bold.woff2` | `74444efd593c005e3f4573b44524704c0af0a937fe911cca9e94068d0d140d3f` |
| `katex/fonts/KaTeX_Fraktur-Regular.woff2` | `package/dist/fonts/KaTeX_Fraktur-Regular.woff2` | `51814d270d06ff0255dba0799994fa4d8c84d11f09951d47595f4abb1f3602dc` |
| `katex/fonts/KaTeX_Main-Bold.woff2` | `package/dist/fonts/KaTeX_Main-Bold.woff2` | `0f60d1b897938ec918c8ce073092411baf9438f6739465693ff18b0f9d20b021` |
| `katex/fonts/KaTeX_Main-BoldItalic.woff2` | `package/dist/fonts/KaTeX_Main-BoldItalic.woff2` | `99cd42a3c072d918f2f44984a807cf7aa16e13545fd0875fc07c6c65f99e715b` |
| `katex/fonts/KaTeX_Main-Italic.woff2` | `package/dist/fonts/KaTeX_Main-Italic.woff2` | `97479ca6cce906abc961ecac96faa5f9ca2e61b8e7670d475826bcdee9a7c267` |
| `katex/fonts/KaTeX_Main-Regular.woff2` | `package/dist/fonts/KaTeX_Main-Regular.woff2` | `c2342cd8b869e01752a9321dc17213fc40d4d04c79688c1d43f2cf316abd7866` |
| `katex/fonts/KaTeX_Math-BoldItalic.woff2` | `package/dist/fonts/KaTeX_Math-BoldItalic.woff2` | `dc47344dbb6cb5b655c8460d561f4df5f501b90c804ad3c6cec65fe322351ab1` |
| `katex/fonts/KaTeX_Math-Italic.woff2` | `package/dist/fonts/KaTeX_Math-Italic.woff2` | `7af58c5ec8f132a2ddde9027c6d7814decce4d3b822a11192a42a20e2e973264` |
| `katex/fonts/KaTeX_SansSerif-Bold.woff2` | `package/dist/fonts/KaTeX_SansSerif-Bold.woff2` | `e99ae51144bf1232efcc1bfe5add36262c6866b0faab24fa75740e1b98577a62` |
| `katex/fonts/KaTeX_SansSerif-Italic.woff2` | `package/dist/fonts/KaTeX_SansSerif-Italic.woff2` | `00b26ac825e2095056396e0553b8ac26d3f8ad158c3826e28b4c45b385c4714a` |
| `katex/fonts/KaTeX_SansSerif-Regular.woff2` | `package/dist/fonts/KaTeX_SansSerif-Regular.woff2` | `68e8c73ef42afd3ccec58bf0fba302cce448938e7fc020a5e31f8a952eee1342` |
| `katex/fonts/KaTeX_Script-Regular.woff2` | `package/dist/fonts/KaTeX_Script-Regular.woff2` | `036d4e95149b69ff9bcc0cd55771efeb25ffa3947293e69acd78d5ac328c684b` |
| `katex/fonts/KaTeX_Size1-Regular.woff2` | `package/dist/fonts/KaTeX_Size1-Regular.woff2` | `6b47c40166b6dbe21a5dfca7718413f2147fd2399be1ba605d8ad39cedf25dfe` |
| `katex/fonts/KaTeX_Size2-Regular.woff2` | `package/dist/fonts/KaTeX_Size2-Regular.woff2` | `d04c54219f9eaec6d4d4fd42dfb28785975a4794d6b2fc71e566b9cd6db842dd` |
| `katex/fonts/KaTeX_Size3-Regular.woff2` | `package/dist/fonts/KaTeX_Size3-Regular.woff2` | `73d591271b1604960cb10bb90fee021670af7297017e0e98480b332d11f51995` |
| `katex/fonts/KaTeX_Size4-Regular.woff2` | `package/dist/fonts/KaTeX_Size4-Regular.woff2` | `a4af7d414440a1c1790825cfb700cf9cf43b0f2c4b04f0ebc523011ad9853ec0` |
| `katex/fonts/KaTeX_Typewriter-Regular.woff2` | `package/dist/fonts/KaTeX_Typewriter-Regular.woff2` | `71d517d67827787cfabdf186914cc3358eda539e37931941f2b2fd4a21f68c0b` |
| `katex/LICENSE` | `package/LICENSE` | `766ccc1f306c885aa45542a9846bbd0a505b27a0374f146778171c2254ce18e3` |

`index.html` maps the bare specifiers with an import map: `three` →
`/static/vendor/three/three.module.js`, `three/addons/` → `/static/vendor/three/addons/`
(the add-ons import `three`), `uplot` → `/static/vendor/uplot/uPlot.esm.js`,
`katex` → `/static/vendor/katex/katex.mjs`.

The `lines/` add-ons draw the screen-space-width dashed lines (joint axes, J4 paths) that plain
WebGL lines cannot (their width is fixed at 1 px). KaTeX sets the formulas; only its woff2 fonts
are copied, because Chromium never asks for the woff and ttf fallbacks the style sheet also names.
