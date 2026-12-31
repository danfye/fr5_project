// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#F1F2F3", simulation: "#4FA9EC", measured: "#FF8B42", ghost: "#C4C7CC",
  raw: "rgba(255,139,66,0.4)", other: "rgba(255,139,66,0.55)",
  second: "#D9C46C",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the accent and from the encoding above; joints that do not move are grey.
  joints: ["#C08DEB", "#5CC3DB", "#F07DB4", "#8F9DF7", "#C9BC54", "#CF9C86"], jointIdle: "#6E7176",
  mark: "#D2A8F2",                  // the numbered points of the data list
  time: "#3FCFBE",                  // the instant the 3D view shows
  limit: "#F1F2F3",
  paper: "#1A1B1D",                 // the ground the curves are drawn on, inside open squares
  text: "#B6B8BC", grid: "#2C2E31", tick: "#4A4D52", frame: "#46494E", band: "#232528", bandText: "#A3A6AB",
  bars: { theory: "#C4C7CC", simulation: "#4FA9EC", measured: "#FF8B42" },
};

/** The 3D view: materials, light and ground. */
export const SCENE = {
  arm: { base: 0x7c8086, child7: 0x8e9298, link: 0xd3d6da },   // {part: colour} instead of the colours of the backend
  armEdge: 0x0f1011, armEdgeOpacity: 0.35, baseEdge: 0x0f1011, baseEdgeOpacity: 0.4,
  sensor: 0x4a4d52, sensorEdge: 0xc6c9cd,
  traces: { theory: 0xf1f2f3, simulation: 0x4fa9ec, measured: 0xff8b42, ghost: 0xd8dadd }, traceEnd: 0x0f1011,
  axes: { x: 0xff6a5e, y: 0x4fbf78, z: 0x5b9df0 }, jointAxis: 0x9a9da3, jointAxisActive: 0x3fcfbe,
  point: 0x3fcfbe, pointHalo: 0x0f1011,
  sky: 0xdfe3e8, ground: 0x17181a, fill: 0.5, key: 0xfffaf2, keyLight: 2.4, rim: 0xeaf2ff, rimLight: 2.4,
  shadow: 0.36, contact: "0,0,0", contactOpacity: 0.55,
  pool: "255,248,236", poolOpacity: 0.42,        // the light that falls on the floor
  gridCross: 0xb8bbc0, gridLine: 0x8d9095, gridOpacity: 0.34,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0x9ea2a8, adapter: 0x5c5f65, edge: 0x0f1011, weight: 0xc9a25c, wanted: 0x3fcfbe, system: 0xf1f2f3, resultant: 0xd2a8f2,
  pushPlate: 0xb4b8be, sand: 0xbfa678, wall: 0x9fb0bd, wallEdge: 0x8a959e, wallOpacity: 0.13,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 150, 130, 95], [0.12, 122, 148, 122], [0.42, 58, 158, 196], [0.8, 132, 208, 240], [1, 236, 248, 255]],
};

/** Around the sheet of the results. */
export const PAPER = { ground: "#121314", scroll: "#4A4D52" };

/** The product mark. */
export const MARK = { ground: "#26282B", line: "#ECEDEE", axes: "#3FCFBE" };
