// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#000000", simulation: "#0072B2", measured: "#D55E00", ghost: "#1F3A5F",
  raw: "rgba(213,94,0,0.35)", other: "rgba(213,94,0,0.5)",
  second: "#7A5A00",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the status colours (navy primary, green ok, amber warning, red danger) and from
  // the encoding above; joints that do not move are grey.
  joints: ["#7B3FA0", "#0E7C86", "#B03A7A", "#4E5BB8", "#7A6A1E", "#6D4C41"], jointIdle: "#A3ADBA",
  mark: "#7A1FA2",                  // the numbered points of the data list
  time: "#1F3A5F",                  // the instant the 3D view shows
  limit: "#000000",
  paper: "#FFFFFF",                 // the ground the curves are drawn on, inside open squares
  text: "#4A5566", grid: "#E3E8EE", tick: "#C5CDD8", frame: "#AEB8C5", band: "#EEF1F5", bandText: "#5E6775",
  bars: { theory: "#4C5563", simulation: "#0072B2", measured: "#D55E00" },
};

/** The 3D view: materials, light and ground. */
export const SCENE = {
  arm: {},                          // {part: colour} instead of the colours of the backend
  armEdge: 0x6b7684, armEdgeOpacity: 0.32, baseEdge: 0x4b5563, baseEdgeOpacity: 0.28,
  sensor: 0x3a4250, sensorEdge: 0x1f2630,
  traces: { theory: 0x18212f, simulation: 0x0072b2, measured: 0xd55e00, ghost: 0x1f3a5f }, traceEnd: 0xffffff,
  axes: { x: 0xc8483e, y: 0x2e8b57, z: 0x2f62b3 }, jointAxis: 0x5b6b82, jointAxisActive: 0x1f3a5f,
  point: 0x1f3a5f, pointHalo: 0xffffff,
  sky: 0xffffff, ground: 0xaeb8c6, fill: 1.35, key: 0xffffff, keyLight: 1.9, rim: 0xdfe8f5, rimLight: 0.8,
  shadow: 0.16, contact: "30,40,55", contactOpacity: 0.30,
  gridCross: 0xb7c1cd, gridLine: 0xd3d9e1, gridOpacity: 0.55,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0xb9c3cf, adapter: 0x5b6674, edge: 0x4b5563, weight: 0xc2a36b, wanted: 0x3d6fa8, system: 0x1f3a5f, resultant: 0x7a1fa2,
  pushPlate: 0xaab6c4, sand: 0xd9c49e, wall: 0x8fa3b8, wallEdge: 0x64748b, wallOpacity: 0.2,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 217, 196, 158], [0.12, 176, 203, 187], [0.42, 62, 152, 186], [0.8, 27, 78, 140], [1, 19, 45, 96]],
};

/** The product mark. */
export const MARK = { ground: "#1F3A5F", line: "#FFFFFF", axes: "#8DB0D9" };
