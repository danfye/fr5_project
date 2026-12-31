// The colours that are not in the stylesheet, because they are painted: curves, bar charts and the 3D view.
// Together with css/tokens.css they make up the look of the software; no other script holds a colour.

/** Curves and bar charts. Encoding of fr5lab.plotting: theory dashed, simulation solid, measured dashed. */
export const CHART = {
  theory: "#000000", simulation: "#0072B2", measured: "#D55E00", ghost: "#104E8B",
  raw: "rgba(213,94,0,0.35)", other: "rgba(213,94,0,0.5)",
  second: "#7A5A00",                // the theory of the second push of experiment 3
  // Joint hues kept apart from the status colours (ink blue, green ok, amber warning, red danger) and from
  // the encoding above; joints that do not move are grey.
  joints: ["#7B3FA0", "#0E7C86", "#B03A7A", "#4E5BB8", "#7A6A1E", "#6D4C41"], jointIdle: "#9DA9B3",
  mark: "#7A1FA2",                  // the numbered points of the data list
  time: "#104E8B",                  // the instant the 3D view shows
  limit: "#000000",
  paper: "#FCFDFE",                 // the ground the curves are drawn on, inside open squares
  text: "#41525F", grid: "#DCE4E9", tick: "#71828F", frame: "#17242F", band: "#EDF2F5", bandText: "#566570",
  // Bars as cut faces: theory left white, simulation filled, measured hatched.
  bars: {
    theory: { line: "#17242F", fill: "#FCFDFE" }, simulation: { line: "#0072B2", fill: "#0072B2" },
    measured: { line: "#D55E00", fill: "repeating-linear-gradient(135deg, #D55E00 0 1.4px, #FCFDFE 1.4px 5px)" },
  },
};

/** The 3D view, drawn like the main view of a drawing: white parts, ink outlines, ink-blue path. */
export const SCENE = {
  arm: 0xf4f7f9, sensor: 0xb4c0c9,
  ink: 0x17242f, edgeOpacity: 0.55, outline: 1.6,       // width of the visible outline in px
  traces: { theory: 0x17242f, simulation: 0x0072b2, measured: 0xd55e00, ghost: 0x104e8b }, traceEnd: 0xfcfdfe,
  axes: { x: 0xb5402f, y: 0x24734a, z: 0x2856a0 }, jointAxis: 0x41525f, jointAxisActive: 0x104e8b,
  point: 0x104e8b, pointHalo: 0xffffff,
  sky: 0xffffff, ground: 0xc3ced6, fill: 2.5, key: 0xffffff, keyLight: 1.1,
};

/** The plates below the sensor, the weights, the sand box and the arrows of the forces. */
export const PLATE = {
  plate: 0xe9eef2, adapter: 0x9aa8b3, edge: 0x17242f, weight: 0xd8c08f, wanted: 0x104e8b, system: 0x104e8b, resultant: 0x7a1fa2,
  pushPlate: 0xdde5ea, sand: 0xd9ccb2, wall: 0xb9c9d4, wallEdge: 0x41525f, wallOpacity: 0.18,
  // The particles, from sand at rest to the fastest: [share, r, g, b]. Also the bar of the legend.
  speed: [[0, 222, 203, 166], [0.12, 180, 205, 190], [0.42, 62, 152, 186], [0.8, 23, 82, 142], [1, 15, 45, 88]],
};

/** The product mark: a small drawing of the arm, with frame and title block. */
export const MARK = { paper: "#FCFDFE", ink: "#17242F", line: "#104E8B" };
