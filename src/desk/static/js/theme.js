// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#18222A", simulation: "#0072B2", measured: "#D55E00", ghost: "#0E6475",
  raw: "rgba(213,94,0,0.35)", other: "rgba(213,94,0,0.5)",
  second: "#7A5A00",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the status colours (petrol primary, green ok, amber warning, red danger) and from
  // the encoding above; joints that do not move are grey.
  joints: ["#7B3FA0", "#0B8A7A", "#B03A7A", "#4E5BB8", "#7A6A1E", "#6D4C41"], jointIdle: "#A3AEB4",
  mark: "#0E6475",                  // the numbered points of the data list
  time: "#0E6475",                  // the instant the 3D view shows
  limit: "#18222A",
  paper: "#FFFFFF",                 // the ground the curves are drawn on, inside open squares
  text: "#46535C", grid: "#E6EBED", tick: "#C3CCD1", frame: "#B4BFC5", band: "#EEF3F4", bandText: "#5B6871",
  bars: { theory: "#46535C", simulation: "#0072B2", measured: "#D55E00" },
};

/** The 3D view: materials, light and ground. */
export const SCENE = {
  arm: {},                          // {part: colour} instead of the colours of the backend
  armEdge: 0x67757e, armEdgeOpacity: 0.32, baseEdge: 0x4b5563, baseEdgeOpacity: 0.28,
  sensor: 0x36434b, sensorEdge: 0x1c272e,
  traces: { theory: 0x18222a, simulation: 0x0072b2, measured: 0xd55e00, ghost: 0x0e6475 }, traceEnd: 0xffffff,
  axes: { x: 0xc8483e, y: 0x2e8b57, z: 0x2f62b3 }, jointAxis: 0x5f717b, jointAxisActive: 0x0e6475,
  point: 0x0e6475, pointHalo: 0xffffff,
  sky: 0xffffff, ground: 0xaebcc4, fill: 1.35, key: 0xffffff, keyLight: 1.9, rim: 0xdfecf0, rimLight: 0.8,
  shadow: 0.16, contact: "24,42,52", contactOpacity: 0.30,
  gridCross: 0xb4c1c8, gridLine: 0xd2dade, gridOpacity: 0.55,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0xb9c5cc, adapter: 0x58676f, edge: 0x47555d, weight: 0xc2a36b, wanted: 0x14788c, system: 0x0e6475, resultant: 0x7a1fa2,
  pushPlate: 0xa9b8c0, sand: 0xd9c49e, wall: 0x8fa8b2, wallEdge: 0x5f757f, wallOpacity: 0.2,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 217, 196, 158], [0.12, 176, 203, 187], [0.42, 62, 152, 186], [0.8, 27, 78, 140], [1, 19, 45, 96]],
};

/** The product mark. */
export const MARK = { ground: "#0E6475", line: "#FFFFFF", axes: "#8CC7D1" };
