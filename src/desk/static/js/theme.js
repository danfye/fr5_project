// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#211F1B", simulation: "#0E67A3", measured: "#C4550A", ghost: "#1F5049",
  raw: "rgba(196,85,10,0.35)", other: "rgba(196,85,10,0.5)",
  second: "#8A6410",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the status colours (ink green, leaf green, amber, red) and from
  // the encoding above; joints that do not move are grey.
  joints: ["#74409A", "#0F7580", "#A93A72", "#4A57AC", "#756518", "#6D4C41"], jointIdle: "#A9A292",
  mark: "#7A2A6E",                  // the numbered points of the data list
  time: "#1F5049",                  // the instant the 3D view shows
  limit: "#211F1B",
  paper: "#FAF7F0",                 // the ground the curves are drawn on, inside open squares
  text: "#514C43", grid: "#E2DBCB", tick: "#A59D8B", frame: "#6C665B", band: "#F0EBDD", bandText: "#6C665B",
  bars: { theory: "#514C43", simulation: "#0E67A3", measured: "#C4550A" },
};

/** The 3D view: materials, light and ground. */
export const SCENE = {
  arm: {},                          // {part: colour} instead of the colours of the backend
  armEdge: 0x6a675e, armEdgeOpacity: 0.36, baseEdge: 0x4d4941, baseEdgeOpacity: 0.28,
  sensor: 0x403d36, sensorEdge: 0x211f1b,
  traces: { theory: 0x211f1b, simulation: 0x0e67a3, measured: 0xc4550a, ghost: 0x1f5049 }, traceEnd: 0xfaf7f0,
  axes: { x: 0xc8483e, y: 0x2e8b57, z: 0x2f62b3 }, jointAxis: 0x7e7768, jointAxisActive: 0x1f5049,
  point: 0x1f5049, pointHalo: 0xfaf7f0,
  sky: 0xfffdf8, ground: 0xb9b2a2, fill: 1.35, key: 0xfffaf0, keyLight: 1.9, rim: 0xf1ece0, rimLight: 0.8,
  shadow: 0.16, contact: "48,42,30", contactOpacity: 0.30,
  gridCross: 0xb5ac98, gridLine: 0xd6cebc, gridOpacity: 0.6,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0xc4c2b8, adapter: 0x66625a, edge: 0x4d4941, weight: 0xbd9f66, wanted: 0x2a6f66, system: 0x1f5049, resultant: 0x7a2a6e,
  pushPlate: 0xb4b3aa, sand: 0xd9c49e, wall: 0xa5a496, wallEdge: 0x75705f, wallOpacity: 0.2,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 217, 196, 158], [0.12, 176, 203, 187], [0.42, 62, 152, 186], [0.8, 27, 78, 140], [1, 19, 45, 96]],
};

/** The product mark. */
export const MARK = { ground: "#1F5049", line: "#FAF7F0", axes: "#D9B45C" };

/** The page of results inside the software: the paper around its white sheet, the edge of the sheet and the scroll bar. */
export const PAPER = { ground: "#FAF7F0", edge: "#D8D1C0", scroll: "#CFC7B5", scrollHover: "#A59D8B" };
