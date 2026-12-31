// 3D view (three.js): the 8 STL meshes posed by the backend's matrices, the base frame,
// joint axes, the J4 point, the force sensor on the flange and J4 trajectory traces.
// Without WebGL the scene graph is still built (meshes loaded, poses applied) and a quiet
// note replaces the picture.

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { STLLoader } from "three/addons/loaders/STLLoader.js";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { SCENE } from "./theme.js";
import { h, icon, clear, segmented, SOURCES } from "./ui.js";
import { JointReadout, JOINT_LIMITS_DEG } from "./joints.js";
import { PlateModel } from "./plate3d.js";
import { PushModel } from "./push3d.js";

const J6_TO_FLANGE_M = 0.100; // fr5lab.model.J6_TO_FLANGE_MM
const TRACE_STYLE = {
  theory: { color: SCENE.traces.theory, width: 2.2, dashed: true, dash: 0.010, gap: 0.007, label: SOURCES.theory },
  simulation: { color: SCENE.traces.simulation, width: 3.0, dashed: false, label: SOURCES.simulation },
  measured: { color: SCENE.traces.measured, width: 3.0, dashed: true, dash: 0.018, gap: 0.008, label: SOURCES.measured },
  ghost: { color: SCENE.traces.ghost, width: 2.4, dashed: true, dash: 0.012, gap: 0.008, label: "J4 路径" },
};
const AXIS_COLORS = SCENE.axes;
const JOINT_AXIS = SCENE.jointAxis;
const JOINT_AXIS_ACTIVE = SCENE.jointAxisActive;

const VIEWS = [
  { value: "iso", label: "等轴" },
  { value: "front", label: "正视" },
  { value: "side", label: "侧视" },
  { value: "top", label: "俯视" },
];

/** Base-frame (z up) direction → CAD (y up) direction. */
function baseDir(x, y, z) {
  return new THREE.Vector3(-y, z, -x).normalize();
}

function matrixFrom(array) {
  return new THREE.Matrix4().fromArray(array);
}

function hasWebGL2() {
  return typeof window.WebGL2RenderingContext === "function";
}

export class Scene3D {
  constructor(container) {
    this.container = container;
    this.webgl = false;
    this.meshCount = 0;
    this.loaded = false;
    this.links = [];
    this.lineMaterials = [];
    this.labels = [];
    this.traces = {};
    this.traceVisible = { theory: true, simulation: true, measured: true, ghost: true };
    this.layerVisible = { frame: true, axes: true };
    this.activeJoints = new Set();
    this.view = "iso";
    this.follow = false;
    this.dirty = true;
    this.running = false;
    this.zeroAxes = null;
    this.zeroLinks = null;
    this.fitTimer = null;
    this.fitDeadline = 0;
    this.experiment = null;
    this.plate = null;              // what is on the sensor: PlateModel in experiment 1, PushModel in experiment 3
    this.closeUp = false;           // the pictures are framed on the plate, or on the sand box, instead of on the arm
    this.cut = false;               // the sand box is cut open along the middle of the push

    this.buildDom();
    this.buildScene();
  }

  // ------------------------------------------------------------------ DOM
  buildDom() {
    const c = this.container;
    clear(c);
    // The stage holds the picture and its overlays; the time scrubber is docked below it,
    // so nothing of the model is drawn behind or under the scrubber.
    this.stage = h("div.vp-stage");
    this.canvasHost = h("div.vp-canvas");
    this.labelLayer = h("div.vp-labels");
    this.toolbar = h("div.vp-toolbar");
    this.layers = h("div.vp-layers");
    this.foot = h("div.vp-foot", { hidden: true });
    this.note = h("div.vp-note", { hidden: true });
    this.emblem = h("img.vp-emblem", { src: "/static/assets/sjtu.png", alt: "上海交通大学", draggable: "false" });
    this.joints = new JointReadout();
    this.stage.append(this.canvasHost, this.labelLayer, this.emblem, this.joints.node, h("div.vp-tools", this.toolbar, this.layers), this.note);
    c.append(this.stage, this.foot);
    this.renderToolbar();
    this.renderLayers();
  }

  renderToolbar() {
    clear(this.toolbar);
    const toggle = (label, on, change) => h("button.vp-toggle", {
      type: "button", "aria-pressed": String(on), class: on ? "is-on" : "", on: { click: () => change(!on) },
    }, label);
    this.toolbar.append(
      segmented(VIEWS, this.follow ? null : this.view, (value) => this.setView(value), { size: "sm" }),
      ...{
        e1: () => [toggle("放大开孔板", this.closeUp, (on) => this.setCloseUp(on))],
        e2: () => [toggle("跟随 J4", this.follow, (on) => this.setFollow(on))],
        e3: () => [toggle("放大沙箱", this.closeUp, (on) => this.setCloseUp(on)), toggle("剖开沙箱", this.cut, (on) => this.setCut(on))],
      }[this.experiment || "e2"](),
    );
  }

  /** Experiment 1 looks at the plate below the sensor, experiment 3 at the sand box; experiment 2 watches J4. */
  setExperiment(key) {
    if (key === this.experiment) return;
    this.experiment = key;
    this.follow = false;
    this.closeUp = key !== "e2";
    this.setLayerVisible("axes", key === "e2");
    this.setLayerVisible("frame", key !== "e3");
    this.showPlate();
    this.renderToolbar();
    this.requestFit();
  }

  /** Another plate, or the same one turned on the sensor: `plate` and `shape` of GET /api/scene. */
  placePlate({ plate, shape }) {
    if (!this.links[6]) return;
    Object.assign(this.sceneJson, { plate, shape });
    this.plate?.dispose();
    this.plate = new (plate.kind === "push" ? PushModel : PlateModel)(this, shape);
    this.plate.attach(this.links[6], this.world);
    this.plate.setAxes?.(this.layerVisible.frame);
    this.showPlate();
    this.requestFit();
  }

  /** The model of what experiment `kind` has on the sensor, null while the other one is there. */
  plateOf(kind) {
    return this.plate?.kind === kind ? this.plate : null;
  }

  showPlate() {
    const on = this.experiment !== "e2" && this.experiment !== null;
    this.plate?.setVisible(this.plate.kind === { e1: "holes", e3: "push" }[this.experiment]);
    if (this.plate?.kind === "push") this.plate.setCut(this.cut);
    if (this.j4Label) {
      this.j4Label.el.textContent = on ? "J4" : "给定点 J4";
      this.j4Label.w = 0;
    }
    this.dirty = true;
  }

  /** The J4 point belongs to experiment 2; in the others J4 is one of the joints and shows with their axes. */
  get j4Shown() {
    return this.experiment === "e2" || this.experiment === null || this.layerVisible.axes;
  }

  setCloseUp(on) {
    if (on === this.closeUp) return;
    this.closeUp = on;
    this.renderToolbar();
    this.requestFit();
  }

  /** The section shows best from straight ahead. */
  setCut(on) {
    this.cut = on;
    this.plateOf("push")?.setCut(on);
    if (on) this.setView("front");
    this.renderToolbar();
    this.dirty = true;
  }

  renderLayers() {
    clear(this.layers);
    const toggle = (key, label, swatch, group) => {
      const on = group === "trace" ? this.traceVisible[key] : this.layerVisible[key];
      const btn = h("button.vp-layer", {
        type: "button", "aria-pressed": String(on), class: on ? "is-on" : "",
        on: { click: () => (group === "trace" ? this.setTraceVisible(key, !on) : this.setLayerVisible(key, !on)) },
      }, swatch, h("span", label));
      return btn;
    };
    const line = (cls) => h(`span.sw.${cls}`);
    const parts = [
      toggle("frame", "坐标系", h("span.sw.sw-frame", icon("axes", 13)), "layer"),
      toggle("axes", "关节轴", line("sw-axis"), "layer"),
    ];
    for (const key of ["ghost", "theory", "simulation", "measured"]) {
      if (this.traces[key]) parts.push(toggle(key, TRACE_STYLE[key].label, line(`sw-${key}`), "trace"));
    }
    this.layers.append(...parts);
  }

  /** A small key to the colours in the corner of the picture, null for none. */
  setLegend(node) {
    this.legend?.remove();
    this.legend = node;
    if (node) this.stage.append(node);
  }

  /** Bottom bar content (time scrubber) is owned by the experiment view. */
  setFoot(node) {
    clear(this.foot);
    if (node) this.foot.append(node);
    this.foot.hidden = !node;
    // The stage changes height; the resize observer refits the projection.
  }

  /** Free area of the stage in px: the toolbar row on top, the joint angles at the left, a small margin at the bottom. */
  safeArea() {
    const height = Math.max(1, this.stage.clientHeight);
    return { top: 56, bottom: 14, left: this.joints.reach, height, width: Math.max(1, this.stage.clientWidth) };
  }

  applyViewOffset() {
    if (!this.camera) return;
    const { top, bottom, left, height, width } = this.safeArea();
    this.camera.setViewOffset(width, height, Math.round(-left / 2), Math.round((bottom - top) / 2), width, height);
    this.dirty = true;
  }

  // ------------------------------------------------------------------ scene graph
  buildScene() {
    this.scene = new THREE.Scene();
    this.world = new THREE.Group();
    this.scene.add(this.world);

    this.camera = new THREE.PerspectiveCamera(32, 1, 0.01, 50);
    this.camera.position.set(2, 1.6, 2);
    this.target = new THREE.Vector3(0, 0.8, 0.3);

    if (hasWebGL2()) {
      try {
        this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
        this.renderer.setClearColor(0x000000, 0);
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.renderer.shadowMap.enabled = true;
        this.renderer.shadowMap.type = THREE.PCFShadowMap;
        this.renderer.localClippingEnabled = true;
        this.canvasHost.append(this.renderer.domElement);
        this.renderer.domElement.addEventListener("webglcontextrestored", () => {
          this.dirty = true;
        });
        this.webgl = true;
      } catch (error) {
        this.renderer = null;
        this.webgl = false;
      }
    }
    if (!this.webgl) {
      // Labels would be projected through a camera that never draws: keep them off.
      this.labelLayer.hidden = true;
      this.note.hidden = false;
      this.note.append(h("div.vp-note-card", icon("cube", 22),
        h("div", h("div.vp-note-title", "三维视图不可用"),
          h("div.vp-note-text", "这台电脑的显卡不支持三维显示，其他功能不受影响。"))));
    }

    this.controls = new OrbitControls(this.camera, this.renderer ? this.renderer.domElement : this.canvasHost);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.12;
    this.controls.rotateSpeed = 0.8;
    this.controls.zoomSpeed = 0.9;
    this.controls.screenSpacePanning = true;
    this.controls.minDistance = 0.3;
    this.controls.maxDistance = 8;
    this.controls.target.copy(this.target);
    this.controls.addEventListener("change", () => {
      this.dirty = true;
    });
    this.controls.addEventListener("start", () => {
      if (this.view !== "custom") {
        this.view = "custom";
        this.renderToolbar();
      }
    });

    // Lights: little fill, a key light with soft shadow, and two rim lights that stay behind the arm as seen from
    // the camera, so that its outline stands out from the dark in every view.
    this.scene.add(new THREE.HemisphereLight(SCENE.sky, SCENE.ground, SCENE.fill));
    const key = new THREE.DirectionalLight(SCENE.key, SCENE.keyLight);
    key.position.set(1.6, 3.2, 1.4);
    key.castShadow = true;
    key.shadow.mapSize.set(2048, 2048);
    key.shadow.camera.near = 0.5;
    key.shadow.camera.far = 8;
    key.shadow.camera.left = -1.4;
    key.shadow.camera.right = 1.4;
    key.shadow.camera.top = 1.4;
    key.shadow.camera.bottom = -1.4;
    key.shadow.radius = 3;
    key.shadow.bias = -0.0004;
    key.shadow.normalBias = 0.004;
    this.keyLight = key;
    this.scene.add(key, key.target);
    this.rims = [[-1.6, 0.8, -1], [1.8, 0.5, -1.2]].map((offset) => {
      const light = new THREE.DirectionalLight(SCENE.rim, SCENE.rimLight);
      light.userData.offset = new THREE.Vector3(...offset);
      this.scene.add(light);
      return light;
    });

    this.armRoot = new THREE.Group();
    this.overlay = new THREE.Group();
    this.traceRoot = new THREE.Group();
    this.world.add(this.armRoot, this.overlay, this.traceRoot);

    this.groundGroup = new THREE.Group();
    this.world.add(this.groundGroup);

    if (this.renderer) {
      // Deferred to the next frame so resizing the canvas cannot re-trigger the observer
      // within the same frame ("ResizeObserver loop completed with undelivered notifications").
      this.resizeFrame = 0;
      this.resizeObserver = new ResizeObserver(() => {
        if (this.resizeFrame) return;
        this.resizeFrame = requestAnimationFrame(() => {
          this.resizeFrame = 0;
          this.resize();
          // The stage changed size (timeline shown or hidden, window resized): keep a standard
          // view fitted; a view the student orbited stays as it is.
          if (this.loaded && this.home && !this.follow && !this.fitDeadline && VIEWS.some((v) => v.value === this.view)) {
            this.setView(this.view, false);
          }
        });
      });
      // In device pixels, so that enlarging the page (Ctrl + wheel, a larger window) counts too.
      this.resizeObserver.observe(this.stage, { box: "device-pixel-content-box" });
      this.resize();
    }
  }

  resize() {
    if (!this.renderer) return;
    const width = Math.max(1, this.stage.clientWidth);
    const height = Math.max(1, this.stage.clientHeight);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(width, height, false);
    this.renderer.domElement.style.width = `${width}px`;
    this.renderer.domElement.style.height = `${height}px`;
    this.camera.aspect = width / height;
    this.joints.fitInto(width, height);
    this.applyViewOffset();
    for (const material of this.lineMaterials) material.resolution.set(width, height);
    for (const label of this.labels) label.w = 0;
    this.dirty = true;
  }

  lineMaterial({ color, width, dashed, dash, gap, opacity = 1, onTop = false }) {
    const material = new LineMaterial({
      color, linewidth: width, dashed: !!dashed, dashSize: dash || 0.01, gapSize: gap || 0.006,
      transparent: opacity < 1 || onTop, opacity, depthTest: !onTop, worldUnits: false,
    });
    material.resolution.set(Math.max(1, this.stage.clientWidth), Math.max(1, this.stage.clientHeight));
    this.lineMaterials.push(material);
    return material;
  }

  fatLine(points, style) {
    const geometry = new LineGeometry();
    geometry.setPositions(points.flatMap((p) => [p.x ?? p[0], p.y ?? p[1], p.z ?? p[2]]));
    const line = new Line2(geometry, this.lineMaterial(style));
    line.computeLineDistances();
    if (style.onTop) line.renderOrder = 10;
    return line;
  }

  // ------------------------------------------------------------------ loading
  /** Load meshes and overlays from GET /api/scene. Never throws; failures leave a note. */
  async load(sceneJson) {
    this.sceneJson = sceneJson;
    const meshes = sceneJson.meshes || [];
    const loader = new STLLoader();

    this.baseGroup = new THREE.Group();
    this.baseGroup.matrixAutoUpdate = false;
    if (sceneJson.base_matrix) this.baseGroup.matrix.copy(matrixFrom(sceneJson.base_matrix));
    this.armRoot.add(this.baseGroup);

    this.zeroLinks = (sceneJson.zero_pose || []).map(matrixFrom);
    for (let k = 0; k < 7; k++) {
      const group = new THREE.Group();
      group.matrixAutoUpdate = false;
      if (this.zeroLinks[k]) group.matrix.copy(this.zeroLinks[k]);
      this.links.push(group);
      this.armRoot.add(group);
    }

    const results = await Promise.allSettled(meshes.map(async (spec) => {
      const geometry = await loader.loadAsync(spec.url);
      const scale = spec.scale ?? 0.001;
      geometry.scale(scale, scale, scale);
      smooth(geometry);
      return { spec, geometry };
    }));

    let failures = 0;
    for (const result of results) {
      if (result.status !== "fulfilled") {
        failures += 1;
        continue;
      }
      const { spec, geometry } = result.value;
      const isBase = spec.name === "base";
      const material = new THREE.MeshStandardMaterial({
        color: new THREE.Color(SCENE.arm[spec.name] ?? SCENE.arm.link ?? spec.color),
        metalness: isBase ? 0.25 : 0.08,
        roughness: isBase ? 0.6 : 0.42,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.name = spec.name;
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 32),
        new THREE.LineBasicMaterial({ color: isBase ? SCENE.baseEdge : SCENE.armEdge, transparent: true, opacity: isBase ? SCENE.baseEdgeOpacity : SCENE.armEdgeOpacity }));
      if (isBase) {
        this.baseGroup.add(mesh, edges);
      } else {
        const index = Number(String(spec.name).replace("child", "")) - 1;
        (this.links[index] || this.armRoot).add(mesh, edges);
      }
      this.meshCount += 1;
    }

    this.buildOverlays(sceneJson);
    this.posed(this.jointAngles());
    this.buildGround();
    this.frameAll();
    this.setView("iso", false);
    this.loaded = true;
    this.dirty = true;
    if (failures && this.webgl) {
      this.note.hidden = false;
      clear(this.note);
      this.note.append(h("div.vp-note-card", icon("warning", 20),
        h("div", h("div.vp-note-title", "机械臂模型没有完整载入"), h("div.vp-note-text", "请重新打开软件。"))));
    }
    this.start();
  }

  buildOverlays(sceneJson) {
    const axes = sceneJson.joint_axes || [];
    // Joint axes in the zero pose (q = 0). If the backend gives them at another pose,
    // `axes_pose` holds the 7 link matrices of that pose and we bring them back to zero.
    const axesPose = sceneJson.axes_pose ? sceneJson.axes_pose.map(matrixFrom) : null;
    this.zeroAxes = axes.map((axis, i) => {
      let origin = new THREE.Vector3(...axis.origin);
      let direction = new THREE.Vector3(...axis.direction).normalize();
      if (axesPose && axesPose[i] && this.zeroLinks[i]) {
        const back = this.zeroLinks[i].clone().multiply(axesPose[i].clone().invert());
        origin = origin.applyMatrix4(back);
        direction = direction.transformDirection(back);
      }
      return { joint: axis.joint || `J${i + 1}`, origin, direction };
    });

    // Base frame triad.
    this.frameGroup = new THREE.Group();
    const frame = sceneJson.frames?.base;
    if (frame) {
      const origin = new THREE.Vector3(...frame.origin);
      const names = ["x", "y", "z"];
      frame.axes.forEach((dir, i) => {
        const d = new THREE.Vector3(...dir).normalize();
        this.frameGroup.add(this.arrow(origin, d, 0.16, AXIS_COLORS[names[i]]));
        this.addLabel(`${names[i]}₀`, () => origin.clone().addScaledVector(d, 0.19), `lbl-axis lbl-${names[i]}`, () => this.layerVisible.frame, { priority: 1 });
      });
      this.addLabel("O₀", () => origin.clone(), "lbl-origin", () => this.layerVisible.frame, { priority: 3, offset: [-18, 14] });
    }
    this.frameGroup.visible = this.layerVisible.frame;
    this.overlay.add(this.frameGroup);

    // Joint axes (attached to the link they are fixed in), J4 point, sensor cylinder.
    this.axisLines = [];
    this.zeroAxes.forEach((axis, i) => {
      const link = this.links[i];
      if (!link || !this.zeroLinks[i]) return;
      const inv = this.zeroLinks[i].clone().invert();
      const o = axis.origin.clone().applyMatrix4(inv);
      const d = axis.direction.clone().transformDirection(inv);
      const a = o.clone().addScaledVector(d, -0.10);
      const b = o.clone().addScaledVector(d, 0.13);
      const line = this.fatLine([a, b], { color: JOINT_AXIS, width: 1.6, dashed: true, dash: 0.012, gap: 0.008, opacity: 0.9, onTop: true });
      line.userData.joint = i;
      line.userData.ends = [a, b];
      line.visible = this.layerVisible.axes;
      link.add(line);
      this.axisLines.push(line);
      // J1 is labelled at the base (its upper end would sit on the upper arm), the others at the axis tip.
      if (i === 3) return;    // J4 carries the 给定点 label below
      const tip = i === 0 ? o.clone().addScaledVector(d, -0.09) : o.clone().addScaledVector(d, 0.145);
      this.addLabel(axis.joint, () => tip.clone().applyMatrix4(link.matrixWorld), "lbl-joint", () => this.layerVisible.axes,
        { joint: i, offset: i === 0 ? [-30, 0] : [0, 0] });
    });

    // J4 point (joint centre of J4): drawn on top so it shows through the housing.
    const j4 = this.zeroAxes[3];
    if (j4 && this.links[3] && this.zeroLinks[3]) {
      const local = j4.origin.clone().applyMatrix4(this.zeroLinks[3].clone().invert());
      const marker = new THREE.Group();
      const core = new THREE.Mesh(new THREE.SphereGeometry(0.011, 24, 16),
        new THREE.MeshBasicMaterial({ color: SCENE.point, depthTest: false, transparent: true }));
      const halo = new THREE.Mesh(new THREE.SphereGeometry(0.019, 24, 16),
        new THREE.MeshBasicMaterial({ color: SCENE.pointHalo, depthTest: false, transparent: true, opacity: 0.85 }));
      core.renderOrder = 21;
      halo.renderOrder = 20;
      marker.add(halo, core);
      marker.position.copy(local);
      this.links[3].add(marker);
      marker.visible = this.j4Shown;
      this.j4Marker = marker;
      this.j4Label = this.addLabel("给定点 J4", () => this.j4World(), "lbl-j4", () => this.j4Shown, { priority: 0, offset: [50, -22], leader: true });
    }

    // Force sensor D82 × 28 mm on the flange (child7), as in docs/figures/make_formal_figures.py.
    const j6 = this.zeroAxes[5];
    const sensor = sceneJson.sensor || {};
    if (this.links[6] && this.zeroLinks[6] && (sensor.origin || j6)) {
      const dir = sensor.direction ? new THREE.Vector3(...sensor.direction).normalize() : j6.direction.clone();
      const flange = sensor.origin ? new THREE.Vector3(...sensor.origin) : j6.origin.clone().addScaledVector(dir, J6_TO_FLANGE_M);
      const thickness = sensor.thickness_m ?? 0.028;
      const radius = (sensor.diameter_m ?? 0.082) / 2;
      const body = new THREE.Mesh(new THREE.CylinderGeometry(radius, radius, thickness, 48),
        new THREE.MeshStandardMaterial({ color: SCENE.sensor, metalness: 0.35, roughness: 0.45 }));
      body.castShadow = true;
      const world = new THREE.Matrix4().compose(
        flange.clone().addScaledVector(dir, thickness / 2),
        new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir),
        new THREE.Vector3(1, 1, 1));
      body.matrixAutoUpdate = false;
      body.matrix.copy(this.zeroLinks[6].clone().invert().multiply(world));
      const ring = new THREE.LineSegments(new THREE.EdgesGeometry(body.geometry, 30),
        new THREE.LineBasicMaterial({ color: SCENE.sensorEdge, transparent: true, opacity: 0.5 }));
      body.add(ring);
      this.links[6].add(body);
    }
    if (sceneJson.shape) this.placePlate(sceneJson);
    this.showPlate();
    this.applyJointHighlight();
  }

  axisColor(name) {
    return AXIS_COLORS[name];
  }

  /** `heads`: two of them mark a moment. */
  arrow(origin, direction, length, color, heads = 1) {
    const group = new THREE.Group();
    const material = new THREE.MeshBasicMaterial({ color, depthTest: false, transparent: true });
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.0032, 0.0032, length - 0.03, 12), material);
    shaft.position.y = (length - 0.03) / 2;
    const head = new THREE.Mesh(new THREE.ConeGeometry(0.010, 0.03, 18), material);
    head.position.y = length - 0.015;
    shaft.renderOrder = 15;
    head.renderOrder = 15;
    group.add(shaft, head);
    if (heads > 1) {
      const second = head.clone();
      second.position.y -= 0.02;
      group.add(second);
    }
    group.position.copy(origin);
    group.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction);
    return group;
  }

  buildGround() {
    this.armRoot.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(this.armRoot);
    if (box.isEmpty()) box.set(new THREE.Vector3(-0.4, 0, -0.4), new THREE.Vector3(0.4, 1.4, 0.4));
    this.box = box;
    const floorY = box.min.y;
    const centre = box.getCenter(new THREE.Vector3());

    const ground = new THREE.Mesh(new THREE.PlaneGeometry(6, 6), new THREE.ShadowMaterial({ opacity: SCENE.shadow }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(centre.x, floorY, centre.z);
    ground.receiveShadow = true;

    const base = new THREE.Box3().setFromObject(this.baseGroup);
    const baseCentre = base.isEmpty() ? centre : base.getCenter(new THREE.Vector3());
    // The light that falls on the floor, and the soft contact shadow under the pedestal (works without shadow maps too).
    const pool = spot(4.4, SCENE.pool, [[0, SCENE.poolOpacity], [0.35, SCENE.poolOpacity * 0.6], [0.7, SCENE.poolOpacity * 0.15], [1, 0]]);
    pool.position.set(baseCentre.x, floorY + 0.0002, baseCentre.z);
    const blob = spot(0.9, SCENE.contact, [[0, SCENE.contactOpacity], [0.55, SCENE.contactOpacity / 3], [1, 0]]);
    blob.position.set(baseCentre.x, floorY + 0.0008, baseCentre.z);

    clear3(this.groundGroup);
    this.groundGroup.add(pool, ground, this.grid(new THREE.Vector3(baseCentre.x, floorY + 0.0004, baseCentre.z)), blob);

    this.keyLight.target.position.copy(centre);
    this.keyLight.position.copy(centre).add(new THREE.Vector3(1.3, 2.6, 1.1));
  }

  /**
   * One line every 0.1 m, fainter ring by ring until it is gone where the light on the floor ends. Wide lines:
   * drawn as 1 px GL lines the grid stays hairline thin on an enlarged page, and Mesa's software renderer
   * fills some of its cells on a large canvas.
   */
  grid(position) {
    const RINGS = 10;
    const HALF = 20;             // lines to each side
    const rings = Array.from({ length: RINGS }, () => ({ cross: [], lines: [] }));
    for (let i = -HALF; i <= HALF; i++) {
      for (let k = -HALF; k < HALF; k++) {
        const ring = rings[Math.floor((Math.hypot(i, k + 0.5) / HALF) * RINGS)];
        ring?.[i ? "lines" : "cross"].push(i / 10, 0, k / 10, i / 10, 0, (k + 1) / 10, k / 10, 0, i / 10, (k + 1) / 10, 0, i / 10);
      }
    }
    const group = new THREE.Group();
    group.position.copy(position);
    rings.forEach((ring, r) => {
      const opacity = SCENE.gridOpacity * (1 - (r + 0.5) / RINGS) ** 1.5;
      for (const [positions, color] of [[ring.cross, SCENE.gridCross], [ring.lines, SCENE.gridLine]]) {
        if (!positions.length) continue;
        const material = this.lineMaterial({ color, width: 1, opacity });
        material.depthWrite = false;
        group.add(new LineSegments2(new LineSegmentsGeometry().setPositions(positions), material));
      }
    });
    return group;
  }

  /**
   * Poses the camera fit must cover on every step of the current condition (its start and
   * end joint angles), so the framing does not change from step to step.
   */
  setEnvelope(qList) {
    const list = (qList || []).filter((q) => Array.isArray(q) && q.length >= 6);
    const key = JSON.stringify(list);
    if (key === this.envelopeKey) return;
    this.envelopeKey = key;
    this.envelope = list;
    this.requestFit();
  }

  /** Box of each link's meshes in the link's own frame (axis lines and markers excluded). */
  linkBoxes() {
    if (this.localBoxes) return this.localBoxes;
    this.localBoxes = this.links.map((link) => {
      const box = new THREE.Box3();
      for (const child of link.children) {
        if (!child.isMesh || child.isLineSegments2 || !child.geometry) continue;
        if (!child.geometry.boundingBox) child.geometry.computeBoundingBox();
        box.union(child.geometry.boundingBox.clone().applyMatrix4(child.matrix));
      }
      return box;
    });
    return this.localBoxes;
  }

  frameAll() {
    if (!this.box) return;
    // Frame the arm (with its base housing) over the condition's start and end poses and the
    // pose on show, the paths on show and the top of the pedestal; the rest of the 0.7 m
    // pedestal runs off the bottom edge of the picture.
    this.armRoot.updateMatrixWorld(true);
    if (this.closeUp && this.plate?.group.visible) {
      const corners = this.plate.corners();
      this.home = { centre: new THREE.Box3().setFromPoints(corners).getCenter(new THREE.Vector3()), points: corners };
      return;
    }
    const points = [];
    const addBox = (box, matrix) => {
      if (box.isEmpty()) return;
      for (const x of [box.min.x, box.max.x]) for (const y of [box.min.y, box.max.y]) for (const z of [box.min.z, box.max.z]) {
        const v = new THREE.Vector3(x, y, z);
        points.push(matrix ? v.applyMatrix4(matrix) : v);
      }
    };
    const boxes = this.linkBoxes();
    const root = this.armRoot.matrixWorld;
    // With a condition the fit covers its whole joint-space sweep (the motion is a synchronous
    // straight line in joint space), not the pose on show, so every step frames alike.
    const sweep = [];
    const env = this.envelope || [];
    if (env.length >= 2) {
      for (let i = 0; i <= 8; i++) sweep.push(env[0].map((a, j) => a + (env[1][j] - a) * (i / 8)));
    } else sweep.push(...env);
    let posed = false;
    for (const q of sweep) {
      const matrices = this.linkMatrices(q);
      if (!matrices) continue;
      posed = true;
      matrices.forEach((m, k) => addBox(boxes[k], root.clone().multiply(m)));
    }
    if (!posed) this.links.forEach((link, k) => addBox(boxes[k], link.matrixWorld));
    for (const trace of Object.values(this.traces)) if (trace) addBox(new THREE.Box3().setFromObject(trace.group));
    const mount = this.sceneJson?.frames?.base?.origin;
    if (mount) {
      points.push(new THREE.Vector3(...mount));
      points.push(new THREE.Vector3(mount[0], mount[1] - 0.05, mount[2]));
    }
    if (!points.length) addBox(this.box);
    const centre = new THREE.Box3().setFromPoints(points).getCenter(new THREE.Vector3());
    this.home = { centre, points };
  }

  /** Target and distance that fit the framed points into the free area for a view direction. */
  fitFor(dir, up) {
    const home = this.home;
    const tanV = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2));
    if (!home?.points?.length) return { target: this.controls.target.clone(), dist: 0.9 / tanV };
    const { top, bottom, left, height, width } = this.safeArea();
    const tv = tanV * Math.max(0.4, (height - top - bottom) / height) * 0.94;
    const th = tanV * this.camera.aspect * ((width - left) / width) * 0.94;
    const back = dir.clone().normalize();
    const right = new THREE.Vector3().crossVectors(up, back).normalize();
    const upv = new THREE.Vector3().crossVectors(back, right).normalize();
    // Centre the target on the screen-space extent, then back off until every point fits.
    let xmin = Infinity, xmax = -Infinity, ymin = Infinity, ymax = -Infinity;
    const d = new THREE.Vector3();
    for (const p of home.points) {
      d.subVectors(p, home.centre);
      const x = d.dot(right), y = d.dot(upv);
      xmin = Math.min(xmin, x); xmax = Math.max(xmax, x);
      ymin = Math.min(ymin, y); ymax = Math.max(ymax, y);
    }
    const target = home.centre.clone().addScaledVector(right, (xmin + xmax) / 2).addScaledVector(upv, (ymin + ymax) / 2);
    let dist = 0.3;
    for (const p of home.points) {
      d.subVectors(p, target);
      const need = d.dot(back) + Math.max(Math.abs(d.dot(right)) / th, Math.abs(d.dot(upv)) / tv);
      dist = Math.max(dist, need);
    }
    return { target, dist };
  }

  /**
   * Re-frame once the new step has posed the arm and drawn its paths: waits for pose and
   * path updates to settle (or 700 ms at most), then eases to the current standard view.
   */
  requestFit() {
    if (!this.loaded) return;
    this.fitDeadline = performance.now() + 700;
    this.bumpFit();
  }

  bumpFit() {
    if (!this.fitDeadline) return;
    clearTimeout(this.fitTimer);
    const wait = Math.max(0, Math.min(180, this.fitDeadline - performance.now()));
    this.fitTimer = setTimeout(() => {
      this.fitDeadline = 0;
      this.frameAll();
      if (!this.follow) this.setView(VIEWS.some((v) => v.value === this.view) ? this.view : "iso", true);
    }, wait);
  }

  // ------------------------------------------------------------------ posing
  /** Seven link matrices (child1..child7), column-major arrays. */
  setPose(matrices) {
    if (!matrices || matrices.length < 7) return;
    for (let k = 0; k < 7; k++) {
      if (this.links[k] && matrices[k]) this.links[k].matrix.fromArray(matrices[k]);
    }
    this.posed(this.jointAngles());
  }

  /** The links are where these joint angles put them. */
  posed(angles) {
    if (angles) this.joints.show(angles);
    this.armRoot.updateMatrixWorld(true);
    this.dirty = true;
    this.bumpFit();
  }

  /** The joint angles (deg) of the link matrices on show, the inverse of linkMatrices(). */
  jointAngles() {
    if (!this.zeroLinks || this.zeroLinks.length < 7 || !this.zeroAxes || this.zeroAxes.length < 6) return null;
    const turned = this.links.map((link, k) => link.matrix.clone().multiply(this.zeroLinks[k].clone().invert()));
    return this.zeroAxes.slice(0, 6).map(({ direction }, i) => {
      const turn = new THREE.Quaternion().setFromRotationMatrix(turned[i].invert().multiply(turned[i + 1]));
      const angle = THREE.MathUtils.radToDeg(2 * Math.atan2(direction.dot(new THREE.Vector3(turn.x, turn.y, turn.z)), turn.w));
      const [low, high] = JOINT_LIMITS_DEG[i];
      return angle > high ? angle - 360 : angle < low ? angle + 360 : angle;
    });
  }

  /**
   * Pose from joint angles (deg): product of exponentials over the zero-pose joint axes,
   * the same result as src/sim/kinematics.poses() (checked to 1e-7 m). Used for live q_deg.
   */
  setPoseQ(qDeg) {
    const matrices = this.linkMatrices(qDeg);
    if (!matrices) return;
    matrices.forEach((m, k) => this.links[k].matrix.copy(m));
    this.posed(qDeg);
  }

  /** The seven link matrices for joint angles in degrees (product of exponentials), or null. */
  linkMatrices(qDeg) {
    if (!qDeg || !this.zeroLinks || this.zeroLinks.length < 7 || !this.zeroAxes || this.zeroAxes.length < 6) return null;
    const screws = this.zeroAxes.slice(0, 6).map((axis, i) => {
      const angle = THREE.MathUtils.degToRad(qDeg[i] || 0);
      const o = axis.origin;
      return new THREE.Matrix4().makeTranslation(o.x, o.y, o.z)
        .multiply(new THREE.Matrix4().makeRotationAxis(axis.direction, angle))
        .multiply(new THREE.Matrix4().makeTranslation(-o.x, -o.y, -o.z));
    });
    const product = new THREE.Matrix4();
    const result = [];
    for (let k = 0; k < 7; k++) {
      if (k > 0) product.multiply(screws[k - 1]);
      result.push(product.clone().multiply(this.zeroLinks[k]));
    }
    return result;
  }

  j4World() {
    if (!this.j4Marker) return new THREE.Vector3();
    this.j4Marker.updateWorldMatrix(true, false);
    return new THREE.Vector3().setFromMatrixPosition(this.j4Marker.matrixWorld);
  }

  setActiveJoints(indices) {
    this.activeJoints = new Set(indices || []);
    this.joints.setActive(this.activeJoints);
    this.applyJointHighlight();
  }

  applyJointHighlight() {
    for (const line of this.axisLines || []) {
      const active = this.activeJoints.has(line.userData.joint);
      line.material.color.setHex(active ? JOINT_AXIS_ACTIVE : JOINT_AXIS);
      line.material.linewidth = active ? 2.6 : 1.5;
      line.material.opacity = active ? 1 : 0.75;
    }
    for (const label of this.labels) {
      if (label.joint !== undefined) label.el.classList.toggle("is-active", this.activeJoints.has(label.joint));
    }
    this.dirty = true;
  }

  // ------------------------------------------------------------------ traces
  /** kind: theory | simulation | measured | ghost; points: [[x,y,z]…] in CAD metres (null clears). */
  setTrace(kind, points) {
    const old = this.traces[kind];
    if (old) {
      this.traceRoot.remove(old.group);
      old.group.traverse((obj) => {
        obj.geometry?.dispose?.();
        if (obj.material) {
          const index = this.lineMaterials.indexOf(obj.material);
          if (index >= 0) this.lineMaterials.splice(index, 1);
          obj.material.dispose?.();
        }
      });
      delete this.traces[kind];
    }
    const hadKeys = Object.keys(this.traces).join();
    if (points && points.length >= 2) {
      const style = TRACE_STYLE[kind];
      const group = new THREE.Group();
      group.add(this.fatLine(points, { ...style, onTop: true, opacity: kind === "ghost" ? 0.85 : 0.95 }));
      if (kind === "ghost") {
        group.add(this.dot(points[0], SCENE.traceEnd, 0.009, SCENE.traces.ghost));
        group.add(this.dot(points[points.length - 1], SCENE.traces.ghost, 0.009));
      }
      group.visible = this.traceVisible[kind] !== false;
      this.traceRoot.add(group);
      this.traces[kind] = { group, count: points.length, points };
    }
    if (Object.keys(this.traces).join() !== hadKeys || !old !== !this.traces[kind]) this.renderLayers();
    this.dirty = true;
    this.bumpFit();
  }

  dot(p, color, radius, outline) {
    const group = new THREE.Group();
    const core = new THREE.Mesh(new THREE.SphereGeometry(radius, 20, 14),
      new THREE.MeshBasicMaterial({ color, depthTest: false, transparent: true }));
    core.renderOrder = 13;
    group.add(core);
    if (outline !== undefined) {
      const ring = new THREE.Mesh(new THREE.SphereGeometry(radius * 1.4, 20, 14),
        new THREE.MeshBasicMaterial({ color: outline, depthTest: false, transparent: true }));
      ring.renderOrder = 12;
      group.add(ring);
    }
    group.position.set(p[0], p[1], p[2]);
    return group;
  }

  clearTraces(except = []) {
    for (const kind of Object.keys(this.traces)) if (!except.includes(kind)) this.setTrace(kind, null);
  }

  traceCount(kind) {
    return this.traces[kind]?.count || 0;
  }

  setTraceVisible(kind, on) {
    this.traceVisible[kind] = on;
    if (this.traces[kind]) this.traces[kind].group.visible = on;
    this.renderLayers();
    this.dirty = true;
  }

  setLayerVisible(key, on) {
    this.layerVisible[key] = on;
    if (key === "frame" && this.frameGroup) this.frameGroup.visible = on;
    if (key === "frame") this.plate?.setAxes?.(on);
    if (key === "axes") for (const line of this.axisLines || []) line.visible = on;
    if (this.j4Marker) this.j4Marker.visible = this.j4Shown;
    this.renderLayers();
    this.dirty = true;
  }

  // ------------------------------------------------------------------ camera
  setView(name, animate = true) {
    this.follow = false;
    this.view = name;
    const upright = new THREE.Vector3(0, 1, 0);
    const views = (this.experiment === "e3" && this.plateOf("push")?.views()) || {
      iso: { dir: baseDir(-0.55, -1.0, 0.5), up: upright },
      front: { dir: baseDir(-1, 0, 0.04), up: upright },
      side: { dir: baseDir(0, -1, 0.04), up: upright },
      // In experiment 1 the top view has x_s to the right and y_s down, like the front view and the drawing of the holes.
      top: { dir: baseDir(0, 0, 1), up: baseDir(this.experiment === "e1" ? 1 : -1, 0, 0) },
    };
    const { dir, up } = views[name] || views.iso;
    const { target, dist } = this.fitFor(dir, up);
    this.moveCamera(target, target.clone().addScaledVector(dir, dist), up, animate);
    this.renderToolbar();
  }

  setFollow(on) {
    this.follow = on;
    if (on) this.view = "custom";
    this.renderToolbar();
    this.dirty = true;
  }

  moveCamera(target, position, up, animate) {
    const from = { t: this.controls.target.clone(), p: this.camera.position.clone(), u: this.camera.up.clone() };
    if (!animate || !this.webgl) {
      this.camera.up.copy(up);
      this.camera.position.copy(position);
      this.controls.target.copy(target);
      this.camera.lookAt(target);
      this.controls.update();
      this.dirty = true;
      return;
    }
    const start = performance.now();
    const duration = 380;
    this.tween = (now) => {
      const k = Math.min(1, (now - start) / duration);
      const e = 1 - Math.pow(1 - k, 3);
      this.camera.up.copy(from.u).lerp(up, e).normalize();
      this.camera.position.copy(from.p).lerp(position, e);
      this.controls.target.copy(from.t).lerp(target, e);
      this.camera.lookAt(this.controls.target);
      this.dirty = true;
      if (k >= 1) this.tween = null;
    };
  }

  // ------------------------------------------------------------------ labels and loop
  /**
   * HTML label (text or nodes) pinned to a world point. priority: 0 first (J4 point), then the frame axes,
   * the moving joints, the origin and the other joints; offset in px from the point.
   */
  addLabel(text, getWorld, cls, visible, { joint, priority, offset, leader } = {}) {
    const el = h(`span.lbl.${cls.split(" ").join(".")}`, {}, text);
    // A leader label sits off its point, clear of the paths, joined to it by a short line.
    const line = leader ? h(`span.lbl-leader.${cls.split(" ").join(".")}-leader`) : null;
    if (line) this.labelLayer.append(line);
    this.labelLayer.append(el);
    const label = { el, line, getWorld, visible: visible || (() => true), joint, priority: priority ?? 4, offset: offset || [0, 0] };
    this.labels.push(label);
    return label;
  }

  removeLabel(label) {
    label.el.remove();
    label.line?.remove();
    this.labels = this.labels.filter((item) => item !== label);
  }

  labelPriority(label) {
    if (label.joint !== undefined) return this.activeJoints.has(label.joint) ? 2 : 4;
    return label.priority;
  }

  /** Project the labels and move them apart: each takes the first free spot around its point. */
  updateLabels() {
    const width = this.stage.clientWidth;
    const height = this.stage.clientHeight;
    const stageBox = this.stage.getBoundingClientRect();
    const placed = [];
    for (const el of [this.emblem, this.toolbar, this.layers, ...(this.joints.shown ? [this.joints.node] : [])]) {
      const r = el.getBoundingClientRect();
      if (r.width) placed.push({ x: r.left - stageBox.left, y: r.top - stageBox.top, w: r.width, h: r.height });
    }
    const v = new THREE.Vector3();
    const toScreen = (p) => {
      v.copy(p).project(this.camera);
      return [(v.x * 0.5 + 0.5) * width, (-v.y * 0.5 + 0.5) * height, v.z];
    };
    // The frame labels also keep off the dashed joint axes (x₀ tends to land on the J2 axis).
    const lineDots = [];
    if (this.layerVisible.axes) {
      const p = new THREE.Vector3();
      for (const line of this.axisLines || []) {
        const [a, b] = line.userData.ends || [];
        if (!a || !line.parent) continue;
        for (let k = 0; k <= 10; k++) {
          p.lerpVectors(a, b, k / 10).applyMatrix4(line.parent.matrixWorld);
          const [x, y] = toScreen(p);
          lineDots.push({ x: x - 2, y: y - 2, w: 4, h: 4 });
        }
      }
    }
    const overlaps = (r, list) => list.some((q) => r.x < q.x + q.w + 3 && r.x + r.w + 3 > q.x && r.y < q.y + q.h + 2 && r.y + r.h + 2 > q.y);
    const inside = (r) => r.x >= 2 && r.y >= 2 && r.x + r.w <= width - 2 && r.y + r.h <= height - 2;
    // The visible J4 paths (工况路径, 理论, 仿真, 实测) in screen space, for the leader labels.
    let pathSegs = null;
    const paths = () => {
      if (pathSegs) return pathSegs;
      pathSegs = [];
      const p = new THREE.Vector3();
      for (const trace of Object.values(this.traces)) {
        if (!trace.group.visible || !trace.points) continue;
        let prev = null;
        for (const q of trace.points) {
          p.set(q.x ?? q[0], q.y ?? q[1], q.z ?? q[2]).applyMatrix4(this.traceRoot.matrixWorld);
          const pt = toScreen(p);
          if (prev && Math.abs(pt[2]) <= 1) pathSegs.push([prev[0], prev[1], pt[0], pt[1]]);
          prev = pt;
        }
      }
      return pathSegs;
    };
    const order = [...this.labels].sort((a, b) => this.labelPriority(a) - this.labelPriority(b));
    for (const label of order) {
      if (!label.visible()) {
        label.el.style.display = "none";
        if (label.line) label.line.style.display = "none";
        continue;
      }
      const [sx, sy, sz] = toScreen(label.getWorld());
      if (sz > 1 || sz < -1) {
        label.el.style.display = "none";
        if (label.line) label.line.style.display = "none";
        continue;
      }
      label.el.style.display = "";
      if (!label.w) {
        label.w = label.el.offsetWidth;
        label.h = label.el.offsetHeight;
      }
      const { w, h: hh } = label;
      if (label.line) {
        const spot = placeOffPath(sx, sy, w, hh, label.offset, paths(), lineDots, placed, inside, overlaps);
        placed.push(spot);
        label.el.style.transform = `translate(${spot.x.toFixed(1)}px, ${spot.y.toFixed(1)}px)`;
        drawLeader(label.line, sx, sy, spot);
        continue;
      }
      const cx = sx + label.offset[0];
      const cy = sy + label.offset[1];
      const avoid = label.joint === undefined && label.priority > 0 ? lineDots : [];
      const dy = hh + 3;
      const dx = w / 2 + 8;
      const tries = [[0, 0], [0, -dy], [0, dy], [dx, 0], [-dx, 0], [dx, -dy], [-dx, -dy], [dx, dy], [-dx, dy]];
      let spot = null;
      for (const [ox, oy] of tries) {
        const r = { x: cx + ox - w / 2, y: cy + oy - hh / 2, w, h: hh };
        if (inside(r) && !overlaps(r, placed) && !overlaps(r, avoid)) {
          spot = r;
          break;
        }
      }
      if (!spot) {
        if (this.labelPriority(label) >= 3) {
          label.el.style.display = "none";
          continue;
        }
        spot = { x: cx - w / 2, y: cy - hh / 2, w, h: hh };
      }
      placed.push(spot);
      label.el.style.transform = `translate(${spot.x.toFixed(1)}px, ${spot.y.toFixed(1)}px)`;
    }
  }

  start() {
    if (this.running || !this.renderer) return;
    this.running = true;
    const loop = (now) => {
      if (!this.running) return;
      requestAnimationFrame(loop);
      if (document.hidden || this.container.offsetParent === null) return;
      if (this.tween) this.tween(now);
      if (this.follow && this.j4Marker) {
        const p = this.j4World();
        const delta = p.clone().sub(this.controls.target);
        if (delta.lengthSq() > 1e-10) {
          this.controls.target.add(delta);
          this.camera.position.add(delta);
          this.dirty = true;
        }
      }
      this.controls.update();
      if (this.dirty) {
        this.dirty = false;
        for (const rim of this.rims) rim.position.copy(rim.userData.offset).applyQuaternion(this.camera.quaternion);
        this.renderer.render(this.scene, this.camera);
        this.updateLabels();
      }
    };
    requestAnimationFrame(loop);
  }

  invalidate() {
    this.dirty = true;
    this.resize();
  }
}

/** Whether the segment (x1, y1)–(x2, y2) meets the rectangle r (Liang–Barsky clipping). */
function segmentHitsRect(x1, y1, x2, y2, r) {
  let t0 = 0;
  let t1 = 1;
  const dx = x2 - x1;
  const dy = y2 - y1;
  const p = [-dx, dx, -dy, dy];
  const q = [x1 - r.x, r.x + r.w - x1, y1 - r.y, r.y + r.h - y1];
  for (let i = 0; i < 4; i++) {
    if (p[i] === 0) {
      if (q[i] < 0) return false;
    } else {
      const t = q[i] / p[i];
      if (p[i] < 0) {
        if (t > t1) return false;
        if (t > t0) t0 = t;
      } else {
        if (t < t0) return false;
        if (t < t1) t1 = t;
      }
    }
  }
  return true;
}

/**
 * A spot for a w × hh label near the screen point (sx, sy) that keeps clear of the J4 paths:
 * 16 directions at growing distances, scored by path crossings, then by how far the direction is
 * from the side the nearby path lies on, then by the preferred offset.
 */
function placeOffPath(sx, sy, w, hh, offset, segs, dots, placed, inside, overlaps) {
  const near = segs.filter((s) => Math.min(Math.hypot(s[0] - sx, s[1] - sy), Math.hypot(s[2] - sx, s[3] - sy)) < 220);
  // The side away from the path: against the mean direction to the nearby path points.
  let ax = 0;
  let ay = 0;
  for (const s of near) {
    for (const [px, py] of [[s[0], s[1]], [s[2], s[3]]]) {
      const d = Math.hypot(px - sx, py - sy);
      if (d > 1) {
        ax -= (px - sx) / d / Math.max(d, 24);
        ay -= (py - sy) / d / Math.max(d, 24);
      }
    }
  }
  const away = Math.hypot(ax, ay) > 1e-6 ? [ax / Math.hypot(ax, ay), ay / Math.hypot(ax, ay)] : null;
  const pref = [offset[0] / (Math.hypot(...offset) || 1), offset[1] / (Math.hypot(...offset) || 1)];
  let best = null;
  for (const gap of [20, 34, 52, 76]) {
    for (let k = 0; k < 16; k++) {
      const ux = Math.cos((k * Math.PI) / 8);
      const uy = Math.sin((k * Math.PI) / 8);
      const reach = gap + Math.abs(ux) * (w / 2) + Math.abs(uy) * (hh / 2);
      const r = { x: sx + ux * reach - w / 2, y: sy + uy * reach - hh / 2, w, h: hh };
      if (!inside(r) || overlaps(r, placed)) continue;
      const pad = { x: r.x - 5, y: r.y - 4, w: r.w + 10, h: r.h + 8 };
      const hits = near.reduce((n, s) => n + (segmentHitsRect(s[0], s[1], s[2], s[3], pad) ? 1 : 0), 0);
      const axis = overlaps(r, dots) ? 1 : 0;
      const score = hits * 1000 + axis * 40 + gap * 0.4
        + (away ? (1 - (ux * away[0] + uy * away[1])) * 12 : 0) + (1 - (ux * pref[0] + uy * pref[1])) * 3;
      if (!best || score < best.score) best = { score, r };
    }
    if (best && best.score < 1000) break;
  }
  return best ? best.r : { x: sx + offset[0] - w / 2, y: sy + offset[1] - hh / 2, w, h: hh };
}

/** The leader from the point to the nearest edge of its label, starting just outside the marker. */
function drawLeader(line, sx, sy, r) {
  const qx = Math.min(Math.max(sx, r.x), r.x + r.w);
  const qy = Math.min(Math.max(sy, r.y), r.y + r.h);
  const len = Math.hypot(qx - sx, qy - sy) - 6;
  if (len < 4) {
    line.style.display = "none";
    return;
  }
  const ang = Math.atan2(qy - sy, qx - sx);
  const x0 = sx + Math.cos(ang) * 6;
  const y0 = sy + Math.sin(ang) * 6;
  line.style.display = "";
  line.style.width = `${len.toFixed(1)}px`;
  line.style.transform = `translate(${x0.toFixed(1)}px, ${y0.toFixed(1)}px) rotate(${ang.toFixed(4)}rad)`;
}

/** A round spot on the floor, `size` wide, whose opacity goes from the centre outwards by `stops` [[share, opacity]…]. */
function spot(size, rgb, stops) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
  for (const [share, opacity] of stops) gradient.addColorStop(share, `rgba(${rgb},${opacity})`);
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(size, size),
    new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(canvas), transparent: true, depthWrite: false }));
  mesh.rotation.x = -Math.PI / 2;
  return mesh;
}

/**
 * Normals that make the housings round: a corner takes the mean of the faces that meet there within 35° of its
 * own, so that edges stay sharp. An STL file knows only the flat triangles.
 */
function smooth(geometry) {
  const at = geometry.attributes.position.array;
  const faces = at.length / 9;
  const flat = new Float32Array(faces * 3);           // the normal of each face, as long as the face is large
  const [a, b, c] = [new THREE.Vector3(), new THREE.Vector3(), new THREE.Vector3()];
  const corners = new Map();
  const keys = new Array(faces * 3);
  for (let f = 0; f < faces; f++) {
    a.fromArray(at, f * 9);
    b.fromArray(at, f * 9 + 3).sub(a);
    c.fromArray(at, f * 9 + 6).sub(a);
    b.cross(c).toArray(flat, f * 3);
    for (let k = 0; k < 3; k++) {
      const i = f * 9 + k * 3;
      const key = keys[f * 3 + k] = `${Math.round(at[i] * 1e5)},${Math.round(at[i + 1] * 1e5)},${Math.round(at[i + 2] * 1e5)}`;
      if (corners.has(key)) corners.get(key).push(f);
      else corners.set(key, [f]);
    }
  }
  const normals = new Float32Array(at.length);
  const near = Math.cos(THREE.MathUtils.degToRad(35));
  for (let f = 0; f < faces; f++) {
    a.fromArray(flat, f * 3).normalize();
    for (let k = 0; k < 3; k++) {
      c.set(0, 0, 0);
      for (const other of corners.get(keys[f * 3 + k])) {
        b.fromArray(flat, other * 3);
        if (a.dot(b) >= near * b.length()) c.add(b);
      }
      c.normalize().toArray(normals, f * 9 + k * 3);
    }
  }
  geometry.setAttribute("normal", new THREE.BufferAttribute(normals, 3));
}

function clear3(group) {
  while (group.children.length) group.remove(group.children[0]);
}
