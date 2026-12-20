# Vendored front-end libraries

Shipped with the repository so the desktop software works without internet access
(classroom networks may block CDNs). Files are copied unchanged from the npm registry
tarballs; do not edit them. To update, run `npm pack <package>@<version>` in a temporary
directory, copy the same files, and refresh the hashes below (`sha256sum`).

| Package | Version | Source | Licence |
| --- | --- | --- | --- |
| three | 0.187.0 | <https://registry.npmjs.org/three/-/three-0.187.0.tgz> | MIT (`three/LICENSE`) |
| uplot | 1.6.32 | <https://registry.npmjs.org/uplot/-/uplot-1.6.32.tgz> | MIT (`uplot/LICENSE`) |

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

`index.html` maps the bare specifiers with an import map: `three` →
`/static/vendor/three/three.module.js`, `three/addons/` → `/static/vendor/three/addons/`
(the add-ons import `three`), `uplot` → `/static/vendor/uplot/uPlot.esm.js`. The `lines/`
add-ons draw the screen-space-width dashed lines (joint axes, J4 paths) that plain WebGL
lines cannot (their width is fixed at 1 px).
