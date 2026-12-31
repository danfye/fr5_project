// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#000000", simulation: "#0072B2", measured: "#D55E00", ghost: "#555555",
  raw: "rgba(213,94,0,0.35)", other: "rgba(213,94,0,0.5)",
  second: "#7A5A00",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the status colours (blue to press, green ok, amber warning, red danger) and from
  // the encoding above; joints that do not move are grey.
  joints: ["#7B3FA0", "#0E7C86", "#B03A7A", "#4E5BB8", "#7A6A1E", "#6D4C41"], jointIdle: "#A6A6A6",
  mark: "#444444",                  // the numbered points of the data list
  time: "#111111",                  // the instant the 3D view shows
  limit: "#000000",
  paper: "#FFFFFF",                 // the ground the curves are drawn on, inside open squares
  text: "#333333", grid: "#E2E2E2", tick: "#8C8C8C", frame: "#8C8C8C", band: "#F3F3F3", bandText: "#555555",
  bars: { theory: "#444444", simulation: "#0072B2", measured: "#D55E00" },
};

/** The 3D view: materials, light and ground. */
export const SCENE = {
  arm: {},                          // {part: colour} instead of the colours of the backend
  armEdge: 0x555555, armEdgeOpacity: 0.42, baseEdge: 0x444444, baseEdgeOpacity: 0.36,
  sensor: 0x3a4250, sensorEdge: 0x1f2630,
  traces: { theory: 0x111111, simulation: 0x0072b2, measured: 0xd55e00, ghost: 0x555555 }, traceEnd: 0xffffff,
  axes: { x: 0xc8483e, y: 0x2e8b57, z: 0x2f62b3 }, jointAxis: 0x6b6b6b, jointAxisActive: 0x111111,
  point: 0x111111, pointHalo: 0xffffff,
  sky: 0xffffff, ground: 0xb8b8b8, fill: 1.35, key: 0xffffff, keyLight: 1.9, rim: 0xececec, rimLight: 0.8,
  shadow: 0.16, contact: "40,40,40", contactOpacity: 0.24,
  gridCross: 0xc4c4c4, gridLine: 0xdedede, gridOpacity: 0.6,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0xb9c3cf, adapter: 0x5b6674, edge: 0x4b5563, weight: 0xc2a36b, wanted: 0x1557b0, system: 0x111111, resultant: 0x7a1fa2,
  pushPlate: 0xaab6c4, sand: 0xd9c49e, wall: 0x8fa3b8, wallEdge: 0x64748b, wallOpacity: 0.2,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 217, 196, 158], [0.12, 176, 203, 187], [0.42, 62, 152, 186], [0.8, 27, 78, 140], [1, 19, 45, 96]],
};

/** The product mark. */
export const MARK = { ground: "#FFFFFF", line: "#111111", axes: "#1557B0" };
