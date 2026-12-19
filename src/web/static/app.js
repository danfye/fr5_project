    const defaults = [
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 20, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 }
    ];
    const presetInitialAngles = [0, -90, 90, 0, 20, 0];
    const presetSegmentDuration = 10;
    const presetSecondSegmentStart = 11;
    const presetSecondSegmentEnd = presetSecondSegmentStart + presetSegmentDuration;
    const maxAbsJointSpeedDegS = 180 / Math.PI;

    function speedForDegChange(degrees, seconds) {
        return degrees / seconds;
    }

    function degToRad(degrees) {
        return degrees * Math.PI / 180;
    }

    function createMotionPreset(motions) {
        const speeds = Array(6).fill(0);
        const starts = Array(6).fill(0);
        const ends = Array(6).fill(0);
        motions.forEach((motion) => {
            const jointIndex = motion.joint - 1;
            if (jointIndex < 0 || jointIndex >= 6) {
                return;
            }
            speeds[jointIndex] = motion.speed;
            starts[jointIndex] = motion.start;
            ends[jointIndex] = motion.end;
        });
        return {
            initialAngles: presetInitialAngles,
            speeds,
            starts,
            ends
        };
    }

    const motionPresets = {
        plan1: {
            level1: createMotionPreset([
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ]),
            level2: createMotionPreset([
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-30, presetSegmentDuration), start: presetSecondSegmentStart, end: presetSecondSegmentEnd }
            ]),
            level3: createMotionPreset([
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-30, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ])
        },
        plan2: {
            level1: createMotionPreset([
                { joint: 2, speed: speedForDegChange(60, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ]),
            level2: createMotionPreset([
                { joint: 2, speed: speedForDegChange(60, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-30, presetSegmentDuration), start: presetSecondSegmentStart, end: presetSecondSegmentEnd }
            ]),
            level3: createMotionPreset([
                { joint: 2, speed: speedForDegChange(60, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-30, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ])
        },
        plan3: {
            level1: createMotionPreset([
                { joint: 3, speed: speedForDegChange(-30, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ]),
            level2: createMotionPreset([
                { joint: 3, speed: speedForDegChange(-60, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: presetSecondSegmentStart, end: presetSecondSegmentEnd }
            ]),
            level3: createMotionPreset([
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-60, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ])
        },
        plan4: {
            level1: createMotionPreset([
                { joint: 3, speed: speedForDegChange(-60, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ]),
            level2: createMotionPreset([
                { joint: 2, speed: speedForDegChange(30, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-60, presetSegmentDuration), start: presetSecondSegmentStart, end: presetSecondSegmentEnd }
            ]),
            level3: createMotionPreset([
                { joint: 2, speed: speedForDegChange(60, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-60, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ])
        },
        plan5: {
            level1: createMotionPreset([
                { joint: 2, speed: speedForDegChange(90, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ]),
            level2: createMotionPreset([
                { joint: 2, speed: speedForDegChange(90, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-90, presetSegmentDuration), start: presetSecondSegmentStart, end: presetSecondSegmentEnd }
            ]),
            level3: createMotionPreset([
                { joint: 2, speed: speedForDegChange(90, presetSegmentDuration), start: 0, end: presetSegmentDuration },
                { joint: 3, speed: speedForDegChange(-90, presetSegmentDuration), start: 0, end: presetSegmentDuration }
            ])
        }
    };
    const kinematicsDefaults = {
        jointLimitDeg: 180,
        speedRamp: 0.15,
        globalSpeed: 100,
        moveToStartSpeed: 20,
        smoothWindow: 15
    };

    const jointRows = document.getElementById("jointRows");
    const presetPlan = document.getElementById("presetPlan");
    const presetLevel = document.getElementById("presetLevel");
    const applyPresetBtn = document.getElementById("applyPresetBtn");
    const experimentForm = document.getElementById("experimentForm");
    const startExperimentBtn = document.getElementById("startExperimentBtn");
    const stopExperimentBtn = document.getElementById("stopExperimentBtn");
    const statusText = document.getElementById("statusText");
    const jobId = document.getElementById("jobId");
    const simTime = document.getElementById("simTime");
    const frameIndex = document.getElementById("frameIndex");
    const log = document.getElementById("log");
    const framePreview = document.getElementById("framePreview");
    const viewerOverlay = document.getElementById("viewerOverlay");
    const collisionAlert = document.getElementById("collisionAlert");
    const speedRows = document.getElementById("speedRows");
    const simulationValidation = document.getElementById("simulationValidation");
    const simulationPanel = document.getElementById("simulationPanel");
    const kinematicsPanel = document.getElementById("kinematicsPanel");
    const kinematicsStatusText = document.getElementById("kinematicsStatusText");
    const kinematicsJobId = document.getElementById("kinematicsJobId");
    const kinematicsReturnCode = document.getElementById("kinematicsReturnCode");
    const kinematicsLog = document.getElementById("kinematicsLog");
    const kinematicsDetailLog = document.getElementById("kinematicsDetailLog");
    const kinematicsResultHint = document.getElementById("kinematicsResultHint");
    const kinematicsArtifacts = document.getElementById("kinematicsArtifacts");
    const showAllArtifacts = document.getElementById("showAllArtifacts");
    const clearKinematicsArtifactsBtn = document.getElementById("clearKinematicsArtifactsBtn");
    const artifactViewButtons = Array.from(document.querySelectorAll("[data-artifact-category]"));
    const kinematicsValidation = document.getElementById("kinematicsValidation");
    const theoryCheckTime = document.getElementById("theoryCheckTime");
    const theoryCheckJoint = document.getElementById("theoryCheckJoint");
    const theoryCheckSpeed = document.getElementById("theoryCheckSpeed");
    const theoryCheckPositionX = document.getElementById("theoryCheckPositionX");
    const theoryCheckPositionZ = document.getElementById("theoryCheckPositionZ");
    const theoryScalarInputGroup = document.getElementById("theoryScalarInputGroup");
    const theoryPositionInputGroup = document.getElementById("theoryPositionInputGroup");
    const theoryCheckValueLabel = document.getElementById("theoryCheckValueLabel");
    const theoryCheckPanel = document.getElementById("theoryCheckPanel");
    const theoryCheckBtn = document.getElementById("theoryCheckBtn");
    const theoryCheckResult = document.getElementById("theoryCheckResult");
    const theoryChallengeText = document.getElementById("theoryChallengeText");
    const theoryParameterTables = document.getElementById("theoryParameterTables");
    const theoryLockNotice = document.getElementById("theoryLockNotice");
    const theoryFormulaBox = document.getElementById("theoryFormulaBox");
    const theoryFormulaTemplate = document.getElementById("theoryFormulaTemplate");
    let kinematicsArtifactsHidden = false;
    let theoryUnlocked = false;
    let theoryUnlocks = { position: false, velocity: false, acceleration: false };
    let theoryChecks = { position: null, velocity: null, acceleration: null };
    let theoryChallenges = { position: null, velocity: null, acceleration: null };
    let theoryTouched = { position: false, velocity: false, acceleration: false };
    let theoryComponentInputs = emptyTheoryComponentInputs();
    let currentTheoryChallenge = null;
    let lastKinematicsArtifacts = [];
    let activeArtifactCategory = "position";
    const theoryCategoryMeta = {
        position: {
            label: "位置",
            inputLabel: "计算位置 X/Z mm",
            unit: "mm",
            allowNegative: true
        },
        velocity: {
            label: "速度",
            inputLabel: "计算速度 vx/vz mm/s",
            unit: "mm/s",
            allowNegative: true
        },
        acceleration: {
            label: "加速度",
            inputLabel: "计算加速度 ax/az mm/s^2",
            unit: "mm/s^2",
            allowNegative: true
        }
    };

    function toggleInstructions() {
        const content = document.getElementById("instructionsContent");
        const isHidden = window.getComputedStyle(content).display === "none";
        content.style.display = isHidden ? "block" : "none";
    }

    function createJointRows() {
        jointRows.innerHTML = defaults.map((item, index) => `
            <tr>
                <td>J${index + 1}</td>
                <td><input class="initial-angle" type="number" step="0.1" min="-360" max="360" value="${item.initial || 0}" data-round="6"></td>
                <td><input class="speed" type="number" step="0.1" min="${formatRoundedNumber(-maxAbsJointSpeedDegS, 6)}" max="${formatRoundedNumber(maxAbsJointSpeedDegS, 6)}" value="${item.speed}" data-round="6"></td>
                <td><input class="start" type="number" step="0.1" min="0" value="${item.start}" data-round="6"></td>
                <td><input class="end" type="number" step="0.1" min="0" value="${item.end}" data-round="6"></td>
            </tr>
        `).join("");
    }

    function applySelectedPreset() {
        const preset = motionPresets[presetPlan?.value]?.[presetLevel?.value];
        if (!preset) {
            return;
        }
        applyPresetValues(".initial-angle", preset.initialAngles);
        applyPresetValues(".speed", preset.speeds);
        applyPresetValues(".start", preset.starts);
        applyPresetValues(".end", preset.ends);

        const durationInput = numberInput("duration");
        if (durationInput && Array.isArray(preset.ends)) {
            durationInput.value = formatRoundedNumber(durationFromEnds(preset.ends), 6);
        }
    }

    function applyPresetValues(selector, presetValues) {
        if (!Array.isArray(presetValues)) {
            return;
        }
        document.querySelectorAll(selector).forEach((input, index) => {
            if (Number.isFinite(presetValues[index])) {
                input.value = formatRoundedNumber(presetValues[index], 6);
            }
        });
    }

    function createSpeedRows() {
        if (!speedRows) {
            return;
        }
        const rows = [
            { label: "理论", prefix: "theorySpeed", values: null },
            { label: "虚拟仿真", prefix: "speed", values: [0, 0, 0, 0, 0, 0] },
            { label: "实际", prefix: "actualSpeed", values: null }
        ];
        speedRows.innerHTML = rows.map((row) => `
            <tr>
                <td>${row.label}</td>
                ${Array.from({ length: 6 }, (_, index) => {
                    const value = row.values ? Number(row.values[index] || 0).toFixed(3) : "-";
                    return `<td><strong id="${row.prefix}J${index + 1}">${value}</strong></td>`;
                }).join("")}
            </tr>
        `).join("");
    }

    let currentJobId = null;
    let runStartedAt = 0;
    let statusPollTimer = null;
    let statusPollInFlight = false;
    let streamJobId = null;
    let simulationRunning = false;
    let experimentRunning = false;
    let syncRunning = false;
    let startPending = false;
    let startRequestInFlight = false;
    let stopPending = false;
    let simulationStatusReady = false;
    let kinematicsStatusReady = false;

    function isActiveSyncPhase(phase) {
        return Boolean(phase && phase !== "released" && phase !== "failed" && phase !== "stopped");
    }

    function updateExperimentButtonState() {
        const statusLoading = !simulationStatusReady || !kinematicsStatusReady;
        const locked = statusLoading || startPending || startRequestInFlight || stopPending || simulationRunning || experimentRunning || syncRunning;
        startExperimentBtn.disabled = locked;
    }

    function releaseStartLockIfIdle() {
        if (!startRequestInFlight && !simulationRunning && !experimentRunning && !syncRunning && !stopPending) {
            startPending = false;
        }
        updateExperimentButtonState();
    }
    updateExperimentButtonState();

    function syncPhaseOverlayText(phase) {
        if (phase === "queued") {
            return ["同步任务排队中", "正在准备同步实际机械臂和虚拟仿真。"];
        }
        if (phase === "move_to_start") {
            return ["正在同步机械臂到起点", "实机正在 MoveJ 到共用初始关节角，完成前不能再次开始实验。"];
        }
        if (phase === "start_kinematics_waiting") {
            return ["实际实验等待仿真 ready", "实机轨迹任务已启动，正在等待虚拟仿真首帧同步信号。"];
        }
        if (phase === "start_chrono") {
            return ["正在启动虚拟仿真", "实机已到起点，正在启动虚拟仿真并准备同步释放。"];
        }
        return ["同步任务运行中", "正在同步实际机械臂和虚拟仿真。"];
    }

    function setViewerOverlay(title, detail, visible = true) {
        viewerOverlay.style.display = visible ? "flex" : "none";
        viewerOverlay.innerHTML = `
            <div>
                <strong>${title}</strong>
                <span>${detail}</span>
            </div>
        `;
    }

    function showFramePreview(url) {
        if (!url || lastFrameUrl === url) {
            return;
        }
        lastFrameUrl = url;
        framePreview.src = url;
        framePreview.style.display = "block";
    }

    function clearFramePreview() {
        framePreview.style.display = "block";
        framePreview.removeAttribute("src");
        streamJobId = null;
    }

    function showFrameStream(jobId) {
        if (!jobId || streamJobId === jobId) {
            return;
        }
        streamJobId = jobId;
        lastFrameUrl = null;
        framePreview.src = `/api/stream/${jobId}?t=${Date.now()}`;
        framePreview.style.display = "block";
    }

    function values(selector) {
        return Array.from(document.querySelectorAll(selector)).map((input) => Number(input.value));
    }

    function formatRoundedNumber(value, decimals) {
        if (!Number.isFinite(value)) {
            return "";
        }
        const factor = 10 ** decimals;
        const rounded = Math.round((value + Number.EPSILON) * factor) / factor;
        return rounded.toFixed(decimals).replace(/\.?0+$/, "");
    }

    function normalizeNumberInput(input) {
        const rawValue = String(input.value || "").trim();
        if (!rawValue) {
            return;
        }
        if (rawValue === "-" || rawValue.endsWith(".")) {
            return;
        }
        const decimals = Number(input.dataset.round);
        const value = Number(rawValue);
        if (Number.isInteger(decimals) && decimals >= 0 && Number.isFinite(value)) {
            input.value = formatRoundedNumber(value, decimals);
        }
    }

    function bindNumberNormalization() {
        document.querySelectorAll("input[data-round]").forEach((input) => {
            input.addEventListener("change", () => normalizeNumberInput(input));
            input.addEventListener("blur", () => normalizeNumberInput(input));
        });
    }

    function numberInput(id) {
        return document.getElementById(id);
    }

    function parseInputNumber(input, label, errors) {
        const rawValue = String(input.value || "").trim();
        const value = Number(rawValue);
        if (!rawValue || !Number.isFinite(value)) {
            errors.push(`${label} 必须填写有效数字。`);
            return NaN;
        }
        return value;
    }

    function parseNumberList(selector, labelPrefix, errors) {
        return Array.from(document.querySelectorAll(selector)).map((input, index) => (
            parseInputNumber(input, `${labelPrefix} J${index + 1}`, errors)
        ));
    }

    function durationFromEnds(ends) {
        const finiteEnds = ends.filter((value) => Number.isFinite(value));
        const maxEnd = finiteEnds.length ? Math.max(...finiteEnds) : 0;
        return maxEnd + 1;
    }

    function requireRange(value, label, min, max, errors) {
        if (!Number.isFinite(value)) {
            return;
        }
        if (value < min || value > max) {
            errors.push(`${label} 必须在 ${formatRoundedNumber(min, 6)} 到 ${formatRoundedNumber(max, 6)} 之间。`);
        }
    }

    function validateTimes(starts, ends, duration, errors) {
        starts.forEach((start, index) => {
            const end = ends[index];
            if (!Number.isFinite(start) || !Number.isFinite(end)) {
                return;
            }
            if (start < 0 || end < 0) {
                errors.push(`J${index + 1} 开始/结束时间不能小于 0。`);
            }
            if (end + 1e-12 < start) {
                errors.push(`J${index + 1} 结束时间不能早于开始时间。`);
            }
            if (Number.isFinite(duration) && end > duration + 1e-12) {
                errors.push(`J${index + 1} 结束时间不能超过自动总时长。`);
            }
        });
    }

    function showValidation(target, errors) {
        if (!target) {
            return;
        }
        if (!errors.length) {
            target.style.display = "none";
            target.innerHTML = "";
            return;
        }
        target.style.display = "block";
        target.innerHTML = errors.map((error) => `<div>${error}</div>`).join("");
    }

    function buildSharedMotionPayload(errors) {
        const ends = parseNumberList(".end", "结束时间", errors);
        const duration = durationFromEnds(ends);
        const speedDegS = parseNumberList(".speed", "角速度 deg/s", errors);
        const durationInput = numberInput("duration");
        if (durationInput) {
            durationInput.value = formatRoundedNumber(duration, 6);
        }
        return {
            initialAngles: parseNumberList(".initial-angle", "初始角度", errors),
            speedDegS,
            speeds: speedDegS.map((value) => (Number.isFinite(value) ? degToRad(value) : value)),
            starts: parseNumberList(".start", "开始时间", errors),
            ends,
            duration
        };
    }

    function validateSharedMotionPayload(payload, errors) {
        payload.speedDegS.forEach((value, index) => (
            requireRange(value, `J${index + 1} 角速度 deg/s`, -maxAbsJointSpeedDegS, maxAbsJointSpeedDegS, errors)
        ));
        validateTimes(payload.starts, payload.ends, payload.duration, errors);
        requireRange(payload.duration, "自动总时长", 1, 3600, errors);
    }

    function buildSimulationPayload() {
        const errors = [];
        const shared = buildSharedMotionPayload(errors);
        const payload = {
            ...shared,
            stepDt: parseInputNumber(numberInput("stepDt"), "仿真步长", errors),
            frameInterval: parseInputNumber(numberInput("frameInterval"), "状态保存间隔", errors),
            renderFps: parseInputNumber(numberInput("renderFps"), "画面刷新率", errors),
            jointLimitDeg: kinematicsDefaults.jointLimitDeg,
            collisionCheckInterval: 0.10,
            collisionClearance: 0.0015
        };

        payload.initialAngles.forEach((value, index) => requireRange(value, `J${index + 1} 初始角度`, -payload.jointLimitDeg, payload.jointLimitDeg, errors));
        validateSharedMotionPayload(payload, errors);
        requireRange(payload.stepDt, "仿真步长", 0.0005, 0.005, errors);
        requireRange(payload.frameInterval, "状态保存间隔", 0.001, 2, errors);
        requireRange(payload.renderFps, "画面刷新率", 5, 60, errors);
        requireRange(payload.jointLimitDeg, "关节限位", 5, 360, errors);
        requireRange(payload.collisionClearance, "碰撞安全间隙", 0, 0.05, errors);

        return { payload, errors };
    }

    function buildKinematicsPayload() {
        const errors = [];
        const shared = buildSharedMotionPayload(errors);
        const mode = document.getElementById("kinematicsMode").value;
        const confirmRealRobot = document.getElementById("confirmRealRobot").checked;
        const payload = {
            experimentName: document.getElementById("experimentName").value,
            mode,
            initial: shared.initialAngles,
            speedDegS: shared.speedDegS,
            speeds: shared.speeds,
            starts: shared.starts,
            ends: shared.ends,
            duration: shared.duration,
            speedRamp: numberInput("kinematicsSpeedRamp")
                ? parseInputNumber(numberInput("kinematicsSpeedRamp"), "启动平滑时间", errors)
                : kinematicsDefaults.speedRamp,
            jointLimitDeg: kinematicsDefaults.jointLimitDeg,
            globalSpeed: kinematicsDefaults.globalSpeed,
            moveToStartSpeed: kinematicsDefaults.moveToStartSpeed,
            smoothWindow: kinematicsDefaults.smoothWindow,
            skipStartMove: document.getElementById("skipStartMove").checked,
            chrono: mode === "theory-only" && document.getElementById("theoryChrono").checked,
            confirmRealRobot
        };

        if (mode === "full" && !confirmRealRobot) {
            errors.push("完整实机实验必须先勾选真实机械臂确认。");
        }
        validateSharedMotionPayload(payload, errors);
        requireRange(payload.speedRamp, "启动平滑时间", 0, 2, errors);
        requireRange(payload.jointLimitDeg, "相对关节限位", 5, 360, errors);
        requireRange(payload.globalSpeed, "全局速度", 0, 100, errors);
        requireRange(payload.moveToStartSpeed, "起点移动速度", 0, 100, errors);
        requireRange(payload.smoothWindow, "平滑窗口", 1, 10001, errors);

        if (Number.isFinite(payload.smoothWindow)) {
            payload.smoothWindow = Math.max(1, Math.round(payload.smoothWindow));
        }

        return { payload, errors };
    }

    function displayArtifactName(item) {
        const runTime = item.runTime || "";
        const label = item.label || item.name || "";
        return runTime ? `${runTime} ${label}` : label;
    }

    function artifactDownloadName(item, displayName) {
        const fallback = item.type === "png" ? "fr5_result.png" : "fr5_result";
        const rawName = item.name || displayName || fallback;
        let filename = String(rawName)
            .split("/")
            .pop()
            .replace(/[\\:*?"<>|]+/g, "_")
            .trim();
        if (!filename) {
            filename = fallback;
        }
        if (item.type === "png" && !filename.toLowerCase().endsWith(".png")) {
            filename = `${filename}.png`;
        }
        return filename;
    }

    function clearKinematicsArtifactsDisplay() {
        kinematicsArtifactsHidden = true;
        kinematicsArtifacts.innerHTML = "";
        kinematicsResultHint.textContent = "当前结果显示已清空，文件仍保留在本地结果文件中。新任务完成后会重新显示结果。";
    }

    function isJ4Artifact(item) {
        const name = String(item?.name || "");
        const label = String(item?.label || "");
        const haystack = `${name} ${label}`;
        return /(?:^|[\\/_\\s：])J4(?:[_\\s：]|$)/i.test(haystack);
    }

    function isDefaultOnlyArtifact(item) {
        return Boolean(item?.defaultOnly);
    }

    function artifactCategory(item) {
        const explicitCategory = String(item?.category || "").toLowerCase();
        if (["position", "velocity", "acceleration"].includes(explicitCategory)) {
            return explicitCategory;
        }
        const name = String(item?.name || "");
        const label = String(item?.label || "");
        const haystack = `${name} ${label}`.toLowerCase();
        if (haystack.includes("acceleration") || haystack.includes("加速度")) {
            return "acceleration";
        }
        if (
            haystack.includes("position") ||
            haystack.includes("位置") ||
            haystack.includes("joint_angle_compare") ||
            haystack.includes("joint_angle_observation") ||
            haystack.includes("关节角度")
        ) {
            return "position";
        }
        if (
            haystack.includes("velocity") ||
            haystack.includes("speed") ||
            haystack.includes("omega") ||
            haystack.includes("速度") ||
            haystack.includes("角速度")
        ) {
            return "velocity";
        }
        return "position";
    }

    function artifactCategoryLabel(category) {
        if (category === "velocity") {
            return "速度";
        }
        if (category === "acceleration") {
            return "加速度";
        }
        return "位置";
    }

    function artifactDisplayKey(item) {
        return `${String(item?.name || "")} ${String(item?.label || "")}`.toLowerCase();
    }

    function isPreferredJ4PositionArtifact(item) {
        const haystack = artifactDisplayKey(item);
        return /(?:^|[\\/_\s：])j4(?:[_\s：]|$)/i.test(haystack) && haystack.includes("position_components");
    }

    function isPreferredJ4VelocityArtifact(item) {
        const haystack = artifactDisplayKey(item);
        return /(?:^|[\\/_\s：])j4(?:[_\s：]|$)/i.test(haystack) && haystack.includes("velocity_components");
    }

    function isDefaultAxisArtifact(item) {
        const haystack = artifactDisplayKey(item);
        const category = artifactCategory(item);
        if (category === "position") {
            return haystack.includes("j4_x_position") || haystack.includes("j4_z_position");
        }
        if (category === "velocity") {
            return haystack.includes("j4_vx_velocity") || haystack.includes("j4_vz_velocity");
        }
        if (category === "acceleration") {
            return haystack.includes("j4_ax_acceleration") || haystack.includes("j4_az_acceleration");
        }
        return false;
    }

    function normalizedTheoryCategory(category) {
        return ["position", "velocity", "acceleration"].includes(category) ? category : "position";
    }

    function activeTheoryCategory() {
        return normalizedTheoryCategory(activeArtifactCategory);
    }

    function activeTheoryMeta() {
        const category = activeTheoryCategory();
        return theoryCategoryMeta[category] || theoryCategoryMeta.position;
    }

    function formatTheoryAngle(value) {
        const numeric = Number(value);
        return Number.isFinite(numeric) ? `${numeric.toFixed(3)}°` : "-";
    }

    function theoryConditionText(source) {
        const challenge = source?.challenge || source || {};
        const triggerJoint = source?.triggerJoint || challenge.triggerJoint || "指定关节";
        const triggerAngle = source?.triggerAngleDeg ?? challenge.triggerAngleDeg;
        const angles = source?.jointAnglesDeg || challenge.jointAnglesDeg || {};
        const parts = [`${triggerJoint} = ${formatTheoryAngle(triggerAngle)}`];
        const j3Angle = Number(angles.J3);
        if (triggerJoint === "J2" && Number.isFinite(j3Angle)) {
            parts.push(`J3 = ${formatTheoryAngle(j3Angle)}`);
        }
        return parts.join("，");
    }

    function formatTheoryValue(value, unit) {
        const numeric = Number(value);
        return Number.isFinite(numeric) ? `${numeric.toFixed(3)} ${unit || ""}`.trim() : "-";
    }

    function formatTheoryPosition(position, unit = "mm") {
        if (!position || typeof position !== "object") {
            return "-";
        }
        return `X ${formatTheoryValue(position.x, unit)}，Y ${formatTheoryValue(position.y, unit)}，Z ${formatTheoryValue(position.z, unit)}`;
    }

    function formatTheoryComponents(components, unit = "mm") {
        if (!components || typeof components !== "object") {
            return "-";
        }
        return `X ${formatTheoryValue(components.x, unit)}，Z ${formatTheoryValue(components.z, unit)}`;
    }

    function positionInputElements() {
        return {
            x: theoryCheckPositionX,
            z: theoryCheckPositionZ
        };
    }

    function emptyTheoryComponentInputs() {
        return {
            position: { x: "", z: "" },
            velocity: { x: "", z: "" },
            acceleration: { x: "", z: "" }
        };
    }

    function saveTheoryComponentInputs(category = activeTheoryCategory()) {
        const normalizedCategory = normalizedTheoryCategory(category);
        const inputs = positionInputElements();
        theoryComponentInputs[normalizedCategory] = {
            x: inputs.x ? inputs.x.value : "",
            z: inputs.z ? inputs.z.value : ""
        };
    }

    function restoreTheoryComponentInputs(category = activeTheoryCategory()) {
        const normalizedCategory = normalizedTheoryCategory(category);
        const values = theoryComponentInputs[normalizedCategory] || { x: "", z: "" };
        const inputs = positionInputElements();
        if (inputs.x) {
            inputs.x.value = values.x || "";
        }
        if (inputs.z) {
            inputs.z.value = values.z || "";
        }
    }

    function updateTheoryCheckPanelVisibility() {
        if (!theoryCheckPanel) {
            return;
        }
        const category = activeTheoryCategory();
        theoryCheckPanel.hidden = Boolean(theoryUnlocks[category]);
    }

    function updateArtifactViewButtons() {
        artifactViewButtons.forEach((button) => {
            const isActive = button.dataset.artifactCategory === activeArtifactCategory;
            button.classList.toggle("active", isActive);
            button.setAttribute("aria-pressed", isActive ? "true" : "false");
        });
    }

    function visibleKinematicsArtifacts(artifacts) {
        const items = Array.isArray(artifacts) ? artifacts : [];
        const categoryItems = items.filter((item) => artifactCategory(item) === activeArtifactCategory);
        if (showAllArtifacts?.checked) {
            return categoryItems.filter((item) => !isDefaultOnlyArtifact(item));
        }
        const defaultAxisItems = categoryItems.filter((item) => isDefaultAxisArtifact(item));
        if (defaultAxisItems.length) {
            return defaultAxisItems;
        }
        const focusedItems = categoryItems.filter((item) => isJ4Artifact(item));
        return focusedItems.length ? focusedItems : categoryItems;
    }

    function renderKinematicsArtifacts(artifacts) {
        updateArtifactViewButtons();
        lastKinematicsArtifacts = Array.isArray(artifacts) ? artifacts : [];
        if (kinematicsArtifactsHidden) {
            return;
        }
        const totalItems = lastKinematicsArtifacts.length;
        const items = visibleKinematicsArtifacts(lastKinematicsArtifacts);
        const categoryText = artifactCategoryLabel(activeArtifactCategory);
        const categoryUnlocked = Boolean(theoryUnlocks[activeTheoryCategory()]);
        const categoryTotal = lastKinematicsArtifacts.filter((item) => artifactCategory(item) === activeArtifactCategory).length;
        if (!items.length) {
            kinematicsArtifacts.innerHTML = "";
            kinematicsResultHint.textContent = categoryUnlocked
                ? (totalItems ? `当前没有可显示的${categoryText}完整对比图。` : "理论曲线已解锁。完整对比图生成后会显示在这里。")
                : (totalItems ? `当前没有可显示的${categoryText}观察图。` : "运行后会在这里显示不含理论曲线的虚拟仿真/实际观察图；通过理论计算验证后解锁完整对比图。");
            return;
        }

        const scopeText = showAllArtifacts?.checked ? "全部" : "J4 X/Z 分量";
        kinematicsResultHint.textContent = categoryUnlocked
            ? `理论曲线已解锁，当前显示${categoryText}${scopeText}完整对比图 ${items.length} 张，本类共 ${categoryTotal} 张。`
            : `理论曲线未解锁，当前显示${categoryText}${scopeText}虚拟仿真/实际观察图 ${items.length} 张，本类共 ${categoryTotal} 张。`;
        kinematicsArtifacts.innerHTML = items.map((item) => {
            const name = displayArtifactName(item);
            const url = item.url || "#";
            const downloadName = artifactDownloadName(item, name);
            if (item.type === "png") {
                return `
                    <div class="artifact-item">
                        <a class="artifact-title" href="${url}" target="_blank" rel="noopener">${name}</a>
                        <img src="${url}" alt="${name}">
                        <div class="artifact-actions">
                            <a href="${url}" target="_blank" rel="noopener">打开查看</a>
                            <a href="${url}" download="${downloadName}">下载图片</a>
                        </div>
                    </div>
                `;
            }
            return `
                <div class="artifact-item">
                    <a class="artifact-title" href="${url}" target="_blank" rel="noopener">${name}</a>
                    <div class="artifact-actions">
                        <a href="${url}" target="_blank" rel="noopener">打开查看</a>
                        <a href="${url}" download="${downloadName}">下载文件</a>
                    </div>
                </div>
            `;
        }).join("");
    }

    function setTheoryCheckResult(className, message, details = []) {
        if (!theoryCheckResult) {
            return;
        }
        theoryCheckResult.className = `theory-check-result ${className}`;
        const detailHtml = details.length
            ? `<ul>${details.map((item) => `<li>${item}</li>`).join("")}</ul>`
            : "";
        theoryCheckResult.innerHTML = `<div>${message}</div>${detailHtml}`;
    }

    function formatTheoryNumber(value, decimals = 3) {
        const numeric = Number(value);
        return Number.isFinite(numeric) ? numeric.toFixed(decimals) : "-";
    }

    function renderTheoryParameterTables(challenge) {
        if (!theoryParameterTables) {
            return;
        }
        if (!challenge) {
            theoryParameterTables.innerHTML = "";
            return;
        }

        const category = normalizedTheoryCategory(challenge.category);
        if (category !== "velocity") {
            const centers = challenge.jointCentersMm || {};
            const angles = challenge.jointAnglesDeg || {};
            const targetCenter = centers[challenge.joint] || centers.J4 || {};
            const angleRows = Object.entries(angles).map(([joint, value]) => `
                <tr>
                    <td>${joint}</td>
                    <td>${formatTheoryNumber(value)}</td>
                </tr>
            `).join("");
            theoryParameterTables.innerHTML = `
                <div class="parameter-table-block">
                    <h4>${challenge.formulaTitle || challenge.valueLabel || "理论计算数据"}</h4>
                    <p class="viewer-hint">${challenge.formulaText || "按题目给出的角度位置读取或计算理论值。"}</p>
                    <table class="parameter-table compact-parameter-table">
                        <tbody>
                            <tr><th>题目分类</th><td>${challenge.categoryLabel || artifactCategoryLabel(category)}</td></tr>
                            <tr><th>题目角度</th><td>${theoryConditionText(challenge)}</td></tr>
                            <tr><th>目标量</th><td>${challenge.valueLabel || "-"}</td></tr>
                            <tr><th>目标点坐标</th><td>(${formatTheoryNumber(targetCenter.x)}, ${formatTheoryNumber(targetCenter.y)}, ${formatTheoryNumber(targetCenter.z)}) mm</td></tr>
                            <tr><th>允许误差</th><td>${challenge.tolerancePolicy || "-"}</td></tr>
                        </tbody>
                    </table>
                </div>
                <details class="parameter-details">
                    <summary>展开当前关节角</summary>
                    <div class="parameter-table-block">
                        <table class="parameter-table compact-parameter-table">
                            <thead><tr><th>关节</th><th>角度 °</th></tr></thead>
                            <tbody>${angleRows}</tbody>
                        </table>
                    </div>
                </details>
            `;
            return;
        }

        const centers = challenge.jointCentersMm || {};
        const axes = challenge.jointAxes || {};
        const vectors = challenge.positionVectorsToTargetMm || {};
        const velocitiesRad = challenge.jointAngularVelocitiesRadS || {};
        const angles = challenge.jointAnglesDeg || {};
        const contributions = Array.isArray(challenge.simplifiedContributions)
            ? challenge.simplifiedContributions
            : [];
        const armLengths = challenge.armLengthReferenceMm || {};
        const activeJoints = ["J1", "J2", "J3"];

        const simplifiedRows = contributions.map((item) => `
            <tr>
                <td>${item.joint}</td>
                <td>${formatTheoryNumber(item.omegaRadS, 6)}</td>
                <td>${formatTheoryNumber(item.rNormMm)}</td>
                <td>${formatTheoryNumber(item.sinTheta, 4)}</td>
                <td>(${formatTheoryNumber(item.directionUnit?.x, 4)}, ${formatTheoryNumber(item.directionUnit?.y, 4)}, ${formatTheoryNumber(item.directionUnit?.z, 4)})</td>
                <td>${item.joint} 项 = omega x |r| x sin(theta)</td>
            </tr>
        `).join("");

        const kinematicsRows = activeJoints.map((joint) => {
            const center = centers[joint] || {};
            const axis = axes[joint] || {};
            const vector = vectors[`${joint}->J4`] || {};
            return `
                <tr>
                    <td>${joint}</td>
                    <td>${formatTheoryNumber(angles[joint])}</td>
                    <td>${formatTheoryNumber(velocitiesRad[joint], 6)}</td>
                    <td>(${formatTheoryNumber(axis.x, 4)}, ${formatTheoryNumber(axis.y, 4)}, ${formatTheoryNumber(axis.z, 4)})</td>
                    <td>(${formatTheoryNumber(center.x)}, ${formatTheoryNumber(center.y)}, ${formatTheoryNumber(center.z)})</td>
                    <td>(${formatTheoryNumber(vector.x)}, ${formatTheoryNumber(vector.y)}, ${formatTheoryNumber(vector.z)})</td>
                    <td>${formatTheoryNumber(vector.norm)}</td>
                </tr>
            `;
        }).join("");

        const targetCenter = centers.J4 || {};
        const lengthRows = [
            ["J1-J2", armLengths.calibratedJ1ToJ2, armLengths.drawingJ1ToJ2Offset],
            ["J2-J3", armLengths.calibratedJ2ToJ3, armLengths.drawingJ2ToJ3],
            ["J3-J4", armLengths.calibratedJ3ToJ4, armLengths.drawingJ3ToJ4],
            ["J4-J5", armLengths.calibratedJ4ToJ5, armLengths.drawingJ4ToJ5],
            ["J5-J6", armLengths.calibratedJ5ToJ6, armLengths.drawingJ5ToJ6],
        ].map(([label, calibrated, drawing]) => `
            <tr>
                <td>${label}</td>
                <td>${formatTheoryNumber(calibrated)}</td>
                <td>${formatTheoryNumber(drawing)}</td>
            </tr>
        `).join("");

        theoryParameterTables.innerHTML = `
            <div class="parameter-table-block">
                <h4>简化计算数据</h4>
                <p class="viewer-hint">题目角度：${theoryConditionText(challenge)}。目标点 J4 坐标：(${formatTheoryNumber(targetCenter.x)}, ${formatTheoryNumber(targetCenter.y)}, ${formatTheoryNumber(targetCenter.z)}) mm。先分别计算 J1/J2/J3 对 J4 的速度贡献，再合成为 J4 速度大小。</p>
                <table class="parameter-table compact-parameter-table">
                    <thead>
                    <tr>
                        <th>来源关节</th>
                        <th>omega rad/s</th>
                        <th>|r 到 J4| mm</th>
                        <th>sin(theta)</th>
                        <th>速度方向单位向量</th>
                        <th>本项计算</th>
                    </tr>
                    </thead>
                    <tbody>${simplifiedRows}</tbody>
                </table>
            </div>
            <details class="parameter-details">
                <summary>展开原始向量数据</summary>
                <div class="parameter-table-block">
                    <h4>原始向量数据</h4>
                    <table class="parameter-table">
                    <thead>
                    <tr>
                        <th>关节</th>
                        <th>角度 °</th>
                        <th>角速度 rad/s</th>
                        <th>转轴单位向量</th>
                        <th>关节中心 mm</th>
                        <th>r 到 J4 mm</th>
                        <th>|r| mm</th>
                    </tr>
                    </thead>
                    <tbody>${kinematicsRows}</tbody>
                    </table>
                </div>
            </details>
            <details class="parameter-details">
                <summary>展开臂长参考</summary>
                <div class="parameter-table-block">
                    <h4>臂长参考</h4>
                    <table class="parameter-table compact-parameter-table">
                    <thead>
                    <tr><th>段</th><th>当前中心点等效长度 mm</th><th>图纸/草稿参考 mm</th></tr>
                    </thead>
                    <tbody>${lengthRows}</tbody>
                    </table>
                    <p class="viewer-hint">判题标准使用已确认关节中心模型；图纸/草稿参考用于理解结构尺寸。</p>
                </div>
            </details>
        `;
    }

    function updateTheoryChallenges(challenges) {
        if (challenges && typeof challenges === "object" && !Array.isArray(challenges)) {
            theoryChallenges = {
                position: challenges.position || null,
                velocity: challenges.velocity || null,
                acceleration: challenges.acceleration || null
            };
        } else {
            theoryChallenges = { position: null, velocity: challenges || null, acceleration: null };
        }
        renderActiveTheoryChallenge();
    }

    function renderActiveTheoryChallenge() {
        const category = activeTheoryCategory();
        const meta = activeTheoryMeta();
        currentTheoryChallenge = theoryChallenges[category] || null;
        updateTheoryCheckPanelVisibility();
        if (theoryCheckValueLabel) {
            theoryCheckValueLabel.textContent = `${currentTheoryChallenge?.inputLabel || meta.inputLabel}：`;
        }
        const usesComponentInputs = true;
        if (theoryScalarInputGroup) {
            theoryScalarInputGroup.hidden = usesComponentInputs;
        }
        if (theoryPositionInputGroup) {
            theoryPositionInputGroup.hidden = !usesComponentInputs;
        }
        if (theoryCheckSpeed) {
            theoryCheckSpeed.disabled = usesComponentInputs;
        }
        Object.values(positionInputElements()).forEach((input) => {
            if (input) {
                input.disabled = !usesComponentInputs;
            }
        });
        restoreTheoryComponentInputs(category);
        if (theoryCheckBtn) {
            theoryCheckBtn.textContent = `验证${meta.label}并解锁`;
        }
        if (theoryFormulaBox) {
            const formulaTitle = currentTheoryChallenge?.formulaTitle || `${meta.label}理论计算`;
            const formulaText = currentTheoryChallenge?.formulaText || "按题目给出的触发角度计算对应理论值。";
            theoryFormulaBox.innerHTML = `<strong>${formulaTitle}：</strong><span>${formulaText}</span>`;
        }
        if (theoryFormulaTemplate) {
            theoryFormulaTemplate.style.display = category === "velocity" ? "" : "none";
        }
        if (currentTheoryChallenge) {
            if (theoryCheckTime) {
                theoryCheckTime.value = Number(currentTheoryChallenge.timeS).toFixed(3);
            }
            if (theoryCheckJoint) {
                theoryCheckJoint.value = currentTheoryChallenge.joint;
            }
            if (theoryChallengeText) {
                const challengeValueLabel = currentTheoryChallenge.valueLabel || `${currentTheoryChallenge.joint} X/Z 理论值`;
                const challengeUnit = currentTheoryChallenge.unit || meta.unit;
                theoryChallengeText.innerHTML =
                    `系统题目：当 <strong>${theoryConditionText(currentTheoryChallenge)}</strong> 时，` +
                    `请计算 <strong>${challengeValueLabel}</strong>，并在下方分别输入 X、Z，` +
                    `单位 ${challengeUnit}。`;
            }
            if (theoryCheckBtn && !theoryCheckResult.classList.contains("pending-working")) {
                theoryCheckBtn.disabled = false;
            }
            renderTheoryParameterTables(currentTheoryChallenge);
        } else {
            if (theoryCheckTime) {
                theoryCheckTime.value = "";
            }
            if (theoryChallengeText) {
                theoryChallengeText.textContent = `系统会在理论 CSV 生成后自动选择一道${meta.label}题目。`;
            }
            if (theoryCheckBtn) {
                theoryCheckBtn.disabled = true;
            }
            renderTheoryParameterTables(null);
        }
    }

    function updateTheoryUnlockState(unlocked, theoryCheck) {
        if (unlocked && typeof unlocked === "object" && !Array.isArray(unlocked)) {
            theoryUnlocks = {
                position: Boolean(unlocked.position),
                velocity: Boolean(unlocked.velocity),
                acceleration: Boolean(unlocked.acceleration)
            };
        } else {
            const legacyUnlocked = Boolean(unlocked);
            theoryUnlocks = {
                position: legacyUnlocked,
                velocity: legacyUnlocked,
                acceleration: legacyUnlocked
            };
        }
        if (theoryCheck && typeof theoryCheck === "object" && !Array.isArray(theoryCheck) && (
            Object.prototype.hasOwnProperty.call(theoryCheck, "position") ||
            Object.prototype.hasOwnProperty.call(theoryCheck, "velocity") ||
            Object.prototype.hasOwnProperty.call(theoryCheck, "acceleration")
        )) {
            theoryChecks = {
                position: theoryCheck.position || null,
                velocity: theoryCheck.velocity || null,
                acceleration: theoryCheck.acceleration || null
            };
        } else if (theoryCheck) {
            theoryChecks.velocity = theoryCheck;
        }
        const category = activeTheoryCategory();
        const meta = activeTheoryMeta();
        const activeUnlocked = Boolean(theoryUnlocks[category]);
        const activeCheck = theoryChecks[category];
        theoryUnlocked = activeUnlocked;
        updateTheoryCheckPanelVisibility();
        if (theoryLockNotice) {
            theoryLockNotice.textContent = activeUnlocked
                ? `${meta.label}理论曲线已解锁：当前分类可以显示完整理论/虚拟仿真/实际对比。`
                : `${meta.label}理论曲线未解锁：当前分类只显示虚拟仿真/实际观察图。`;
            theoryLockNotice.className = activeUnlocked
                ? "viewer-hint lock-notice unlocked"
                : "viewer-hint lock-notice";
        }
        if (!theoryCheckResult) {
            return;
        }
        if (activeCheck && activeCheck.passed) {
            const unit = activeCheck.unit || meta.unit;
            if (activeCheck.expectedComponents || activeCheck.studentComponents) {
                const errors = activeCheck.componentErrors || activeCheck.componentErrorsMm || {};
                const tolerances = activeCheck.componentTolerances || activeCheck.componentTolerancesMm || {};
                setTheoryCheckResult(
                    "passed",
                    `计算通过：${activeCheck.valueLabel || meta.label} 在 ${theoryConditionText(activeCheck)} 时验证通过。`,
                    [
                        `理论分量：${formatTheoryComponents(activeCheck.expectedComponents || activeCheck.expectedPositionMm, unit)}`,
                        `你的分量：${formatTheoryComponents(activeCheck.studentComponents || activeCheck.studentPositionMm, unit)}`,
                        `误差：X ${formatTheoryValue(errors.x, unit)} / ${formatTheoryValue(tolerances.x, unit)}，Z ${formatTheoryValue(errors.z, unit)} / ${formatTheoryValue(tolerances.z, unit)}`,
                    ]
                );
            } else {
                setTheoryCheckResult(
                    "passed",
                    `计算通过：${activeCheck.valueLabel || meta.label} 在 ${theoryConditionText(activeCheck)} 时的理论值为 ${formatTheoryValue(activeCheck.expectedValue ?? activeCheck.expectedSpeedMmS, unit)}。`,
                    [
                        `你的结果：${formatTheoryValue(activeCheck.studentValue ?? activeCheck.studentSpeedMmS, unit)}`,
                        `绝对误差：${formatTheoryValue(activeCheck.absError ?? activeCheck.absErrorMmS, unit)}，允许误差：${formatTheoryValue(activeCheck.tolerance ?? activeCheck.toleranceMmS, unit)}`,
                    ]
                );
            }
        } else if (activeCheck && activeCheck.passed === false) {
            setTheoryCheckResult(
                "failed",
                activeCheck.message || `${meta.label}计算未通过，当前分类理论曲线暂不解锁。`,
                activeCheck.hints || []
            );
        } else if (!activeUnlocked && !theoryTouched[category]) {
            setTheoryCheckResult("pending", `运行实验并生成理论 CSV 后，可在这里提交${meta.label}计算结果。`);
        }
    }

    function updateKinematicsStatus(data) {
        const running = Boolean(data.running);
        kinematicsStatusReady = true;
        syncRunning = isActiveSyncPhase(data.syncPhase);
        experimentRunning = running;
        kinematicsStatusText.textContent = running ? "运动学任务运行中" : "空闲 / 已结束";
        kinematicsStatusText.className = running ? "running-text" : "idle-text";
        updateExperimentButtonState();
        kinematicsJobId.textContent = data.jobId ? (running ? "运行中" : data.jobId.slice(0, 8)) : "-";
        kinematicsReturnCode.textContent = data.returnCode === null || data.returnCode === undefined ? "-" : data.returnCode;

        if (data.logSummary || data.log) {
            const summary = data.logSummary || String(data.log || "").split("\n").slice(-8).join("\n");
            kinematicsLog.textContent = summary || "等待实际实验。";
            kinematicsLog.scrollTop = kinematicsLog.scrollHeight;
        }
        if (kinematicsDetailLog && data.log) {
            kinematicsDetailLog.textContent = data.log;
            kinematicsDetailLog.scrollTop = kinematicsDetailLog.scrollHeight;
        }
        if (data.syncPhase === "failed" || data.syncPhase === "stopped") {
            syncRunning = false;
            experimentRunning = false;
            const message = data.syncError
                ? `同步任务失败: ${data.syncError}`
                : "同步任务已停止。";
            log.textContent = message;
            statusText.textContent = data.syncPhase === "failed" ? "同步失败" : "已停止";
            statusText.className = data.syncPhase === "failed" ? "invalid-text" : "idle-text";
            setViewerOverlay("", "", false);
            releaseStartLockIfIdle();
        }
        updateActualSpeedReadout(data.speedSummary);
        updateTheoryChallenges(data.theoryChallenges || data.theoryChallenge);
        updateTheoryUnlockState(data.theoryUnlocks || data.theoryUnlocked, data.theoryChecks || data.theoryCheck);
        renderKinematicsArtifacts(data.artifacts);

        if (!running && data.jobId && data.returnCode === 0) {
            kinematicsStatusText.textContent = "运动学任务完成";
            kinematicsStatusText.className = "idle-text";
        } else if (!running && data.jobId && data.returnCode !== null && data.returnCode !== undefined && data.returnCode !== 0) {
            kinematicsStatusText.textContent = "实际实验失败";
            kinematicsStatusText.className = "invalid-text";
        }
        releaseStartLockIfIdle();
    }

    async function requestJson(url, options = {}) {
        const response = await fetch(url, {
            headers: { "Content-Type": "application/json" },
            ...options
        });
        const data = await response.json();
        if (!response.ok || data.ok === false) {
            throw new Error(data.error || `HTTP ${response.status}`);
        }
        return data;
    }

    function setRunning(isRunning) {
        simulationStatusReady = true;
        simulationRunning = Boolean(isRunning);
        statusText.textContent = simulationRunning ? "虚拟仿真运行中" : "空闲 / 已结束";
        statusText.className = simulationRunning ? "running-text" : "idle-text";
        updateExperimentButtonState();
        releaseStartLockIfIdle();
    }

    let lastFrameIndex = null;
    let lastFrameUrl = null;

    function updateSpeedReadout(prefix, speeds, emptyText) {
        const values = Array.isArray(speeds) && speeds.length === 6 ? speeds : null;
        const fallback = emptyText === undefined ? "-" : emptyText;
        for (let index = 0; index < 6; ++index) {
            const cell = document.getElementById(`${prefix}J${index + 1}`);
            if (!cell) {
                continue;
            }
            if (values) {
                cell.textContent = Number(values[index] || 0).toFixed(3);
            } else {
                cell.textContent = fallback;
            }
        }
    }

    function updateEndpointSpeedReadout(speeds) {
        const values = Array.isArray(speeds) && speeds.length === 6 ? speeds : [0, 0, 0, 0, 0, 0];
        updateSpeedReadout("speed", values, "0.000");
    }

    function updateTheorySpeedReadout(speedSummary) {
        const summary = speedSummary || {};
        updateSpeedReadout("theorySpeed", summary.theoreticalMmS, "-");
    }

    function updateActualSpeedReadout(speedSummary) {
        const summary = speedSummary || {};
        updateSpeedReadout("actualSpeed", summary.actualMmS, "-");
    }

    function updateTheoryActualSpeedReadouts(speedSummary) {
        updateTheorySpeedReadout(speedSummary);
        updateActualSpeedReadout(speedSummary);
    }

    function setKinematicsLogText(message) {
        kinematicsLog.textContent = message;
        if (kinematicsDetailLog) {
            kinematicsDetailLog.textContent = message;
        }
    }

    function updateStatus(data) {
        if (isActiveSyncPhase(data.syncPhase)) {
            syncRunning = true;
        }
        setRunning(Boolean(data.running));

        const state = data.state || {};
        if (data.jobId && data.jobId !== currentJobId) {
            currentJobId = data.jobId;
            lastFrameIndex = null;
            lastFrameUrl = null;
        }
        simTime.textContent = typeof state.time_s === "number" ? `${state.time_s.toFixed(3)} s` : "0.000 s";
        frameIndex.textContent = state.frame_index ?? 0;
        const endpointSpeeds = state.joint_endpoint_speeds_mm_s ||
            (Array.isArray(state.joint_endpoint_speeds_m_s)
                ? state.joint_endpoint_speeds_m_s.map((value) => Number(value || 0) * 1000)
                : null);
        updateEndpointSpeedReadout(endpointSpeeds);
        updateTheorySpeedReadout(data.speedSummary);
        jobId.textContent = data.running
            ? "运行中"
            : (state.invalid ? "参数不可实现" : (state.finished ? "已完成" : "-"));

        if (state.error) {
            statusText.textContent = '仿真失败';
            statusText.className = 'invalid-text';
            log.textContent = state.error;
            setViewerOverlay('仿真失败', state.error);
            return;
        }
        if (state.invalid) {
            const reasonText = state.reason === "solid_intersection"
                ? "实体相交"
                : (state.reason === "conservative_obb_overlap" ? "实体包围盒重叠" : "安全间隙不足");
            const distanceText = typeof state.collision_distance_m === "number"
                ? `${state.collision_distance_m.toFixed(6)} m`
                : "-";
            statusText.textContent = "参数不可实现";
            statusText.className = "invalid-text";
            collisionAlert.style.display = "block";
            collisionAlert.textContent =
                `检测到${reasonText}，仿真已停止。实体对：${state.collision_pair || "-"}，距离：${distanceText}。`;
        } else {
            collisionAlert.style.display = "none";
            collisionAlert.textContent = "";
        }

        if (isActiveSyncPhase(data.syncPhase) && !data.latestFrameUrl) {
            const [title, detail] = syncPhaseOverlayText(data.syncPhase);
            setViewerOverlay(title, detail);
        } else if (data.latestFrameUrl && state.frame_index !== lastFrameIndex) {
            lastFrameIndex = state.frame_index;
            if (data.running) {
                showFrameStream(data.jobId);
            } else {
                showFramePreview(data.latestFrameUrl);
            }
            setViewerOverlay("", "", false);
        } else if (data.running && !data.latestFrameUrl) {
            const elapsed = runStartedAt ? Math.max(0, Math.round((Date.now() - runStartedAt) / 1000)) : 0;
            setViewerOverlay(
                "虚拟仿真正在初始化",
                `正在载入 FR5 模型，通常需要约 6-8 秒。已等待 ${elapsed} 秒。`
            );
        }

        if (!data.running && state.finished && !state.invalid) {
            statusText.textContent = "虚拟仿真完成";
            statusText.className = "idle-text";
            setViewerOverlay("", "", false);
            log.textContent = "虚拟仿真已完成，保守包围盒检查未发现新增重叠。";
        }
    }

    async function pollStatus() {
        try {
            const data = await requestJson("/api/status");
            updateStatus(data);
            return data;
        } catch (error) {
            log.textContent = `状态查询失败: ${error.message}`;
            return null;
        }
    }

    function scheduleStatusPoll(delayMs) {
        if (statusPollTimer) {
            clearTimeout(statusPollTimer);
        }
        statusPollTimer = setTimeout(pollStatusLoop, delayMs);
    }

    async function pollStatusLoop() {
        if (statusPollInFlight) {
            scheduleStatusPoll(100);
            return;
        }

        statusPollInFlight = true;
        const data = await pollStatus();
        statusPollInFlight = false;
        scheduleStatusPoll(data && data.running ? 100 : 1000);
    }

    function sleep(ms) {
        return new Promise((resolve) => setTimeout(resolve, ms));
    }

    async function pollStartupFast() {
        for (let attempt = 0; attempt < 48; ++attempt) {
            const data = await pollStatus();
            if (!data || data.latestFrameUrl || !data.running) {
                return;
            }
            await sleep(250);
        }
    }

    async function pollLog() {
        try {
            const data = await requestJson("/api/log");
            if (data.log) {
                if (data.log.includes("WEB_COLLISION_INVALID")) {
                    log.textContent = "检测到运动干涉，虚拟仿真已停止。请调整关节速度或运动时间后重新开始。";
                } else if (data.log.includes("ERROR:")) {
                    log.textContent = "虚拟仿真启动或运行失败，请检查输入参数后重试。";
                } else if (!log.textContent || log.textContent === "等待启动。") {
                    log.textContent = "虚拟仿真正在运行，暂无异常。";
                }
                log.scrollTop = log.scrollHeight;
            }
        } catch (error) {
            log.textContent = `日志读取失败: ${error.message}`;
        }
    }

    async function pollKinematicsStatus() {
        try {
            const data = await requestJson("/api/kinematics/status");
            updateKinematicsStatus(data);
        } catch (error) {
            setKinematicsLogText(`运动学状态查询失败: ${error.message}`);
        }
    }

    function resetExperimentDisplays(message) {
        log.textContent = "正在启动虚拟仿真...";
        runStartedAt = Date.now();
        currentJobId = null;
        clearFramePreview();
        lastFrameIndex = null;
        lastFrameUrl = null;
        collisionAlert.style.display = "none";
        collisionAlert.textContent = "";
        updateEndpointSpeedReadout([0, 0, 0, 0, 0, 0]);
        updateTheoryActualSpeedReadouts({});
        theoryUnlocked = false;
        theoryUnlocks = { position: false, velocity: false, acceleration: false };
        theoryChecks = { position: null, velocity: null, acceleration: null };
        theoryChallenges = { position: null, velocity: null, acceleration: null };
        theoryTouched = { position: false, velocity: false, acceleration: false };
        theoryComponentInputs = emptyTheoryComponentInputs();
        updateTheoryChallenges(theoryChallenges);
        if (theoryCheckSpeed) {
            theoryCheckSpeed.value = "";
        }
        Object.values(positionInputElements()).forEach((input) => {
            if (input) {
                input.value = "";
            }
        });
        if (theoryCheckResult) {
            theoryCheckResult.dataset.touched = "";
            setTheoryCheckResult("pending", "新实验已开始。系统会在理论 CSV 生成后自动选择当前分类题目。");
        }
        updateTheoryUnlockState(theoryUnlocks, theoryChecks);
        kinematicsArtifactsHidden = false;
        lastKinematicsArtifacts = [];
        kinematicsArtifacts.innerHTML = "";
        kinematicsResultHint.textContent = message;
        setKinematicsLogText(message);
        setViewerOverlay(
            "虚拟仿真正在初始化",
            "正在载入 FR5 模型，通常需要约 6-8 秒。"
        );
    }

    async function startVirtualSimulation(payload) {
        const data = await requestJson("/api/start", {
            method: "POST",
            body: JSON.stringify(payload)
        });
        log.textContent = "虚拟仿真已启动，画面加载中。";
        await pollStatus();
        pollStartupFast();
        return data;
    }

    async function startTheoryOnlyExperiment(simulationPayload, kinematicsPayload) {
        resetExperimentDisplays("理论结果生成中。");
        setKinematicsLogText("正在生成理论结果。");
        // The theory does not depend on the simulation: if the simulation cannot start, the
        // theory still runs, only without the simulation curves.
        let simulationJobId = null;
        try {
            const simulation = await startVirtualSimulation(simulationPayload);
            simulationJobId = simulation.jobId || null;
        } catch (error) {
            log.textContent = `虚拟仿真启动失败: ${error.message}`;
            setViewerOverlay("虚拟仿真启动失败", error.message);
        }

        try {
            await requestJson("/api/kinematics/start", {
                method: "POST",
                body: JSON.stringify({
                    ...kinematicsPayload,
                    mode: "theory-only",
                    simulationJobId
                })
            });
            await pollKinematicsStatus();
        } catch (error) {
            setKinematicsLogText(`理论结果生成失败: ${error.message}`);
        }
    }

    async function startSynchronizedExperiment(syncPayload) {
        resetExperimentDisplays("同步任务运行中。");
        log.textContent = "正在启动同步任务：先移动实机到初始角，再等待虚拟仿真首帧。";
        setKinematicsLogText("同步任务准备中。");
        setViewerOverlay("同步任务准备中", "正在移动实机到初始角并启动虚拟仿真。");

        let syncStarted = false;
        try {
            const data = await requestJson("/api/sync/start", {
                method: "POST",
                body: JSON.stringify(syncPayload)
            });
            syncStarted = true;
            syncRunning = Boolean(data.running || isActiveSyncPhase(data.syncPhase));
            updateExperimentButtonState();
            await pollStatus();
            await pollKinematicsStatus();
        } catch (error) {
            if (!syncStarted) {
                syncRunning = false;
                log.textContent = `同步任务启动失败: ${error.message}`;
                setKinematicsLogText(`同步任务启动失败: ${error.message}`);
                setViewerOverlay("同步任务启动失败", error.message);
            } else {
                log.textContent = `同步任务已发起，状态刷新失败: ${error.message}`;
                setKinematicsLogText(`同步任务已发起，状态刷新失败: ${error.message}`);
            }
        }
    }

    async function handleExperimentStart(event) {
        if (event) {
            event.preventDefault();
        }
        if (
            !simulationStatusReady ||
            !kinematicsStatusReady ||
            startPending ||
            startRequestInFlight ||
            stopPending ||
            simulationRunning ||
            experimentRunning ||
            syncRunning
        ) {
            return;
        }
        try {
            const simulationResult = buildSimulationPayload();
            const kinematicsResult = buildKinematicsPayload();
            const errors = [...simulationResult.errors, ...kinematicsResult.errors];
            const mode = kinematicsResult.payload.mode;

            if (mode === "full") {
                if (kinematicsResult.payload.skipStartMove) {
                    errors.push("同步实际实验会先移动到初始角度，请取消“跳过 MoveJ 到轨迹起点”。");
                }
            }

            showValidation(simulationValidation, simulationResult.errors);
            showValidation(kinematicsValidation, errors.filter((error) => !simulationResult.errors.includes(error)));
            if (errors.length) {
                log.textContent = "实验参数未通过校验，请按左侧提示修改。";
                setKinematicsLogText("实验参数未通过校验。");
                return;
            }

            startPending = true;
            startRequestInFlight = true;
            updateExperimentButtonState();

            if (mode === "full") {
                const syncPayload = {
                    simulation: simulationResult.payload,
                    kinematics: {
                        ...kinematicsResult.payload,
                        skipStartMove: true,
                        waitForSimulationReady: true
                    },
                    moveToStart: {
                        initial: kinematicsResult.payload.initial,
                        moveToStartSpeed: kinematicsResult.payload.moveToStartSpeed,
                        globalSpeed: kinematicsResult.payload.globalSpeed,
                        confirmRealRobot: kinematicsResult.payload.confirmRealRobot
                    }
                };
                await startSynchronizedExperiment(syncPayload);
            } else {
                await startTheoryOnlyExperiment(simulationResult.payload, kinematicsResult.payload);
            }
        } catch (error) {
            log.textContent = `实验启动失败: ${error.message}`;
            setKinematicsLogText(`实验启动失败: ${error.message}`);
        } finally {
            startRequestInFlight = false;
            releaseStartLockIfIdle();
        }
    }

    experimentForm.addEventListener("submit", handleExperimentStart);
    if (startExperimentBtn) {
        startExperimentBtn.addEventListener("click", handleExperimentStart);
    }

    if (theoryCheckBtn) {
        theoryCheckBtn.addEventListener("click", async () => {
            const category = activeTheoryCategory();
            const meta = activeTheoryMeta();
            const challenge = theoryChallenges[category] || currentTheoryChallenge;
            const errors = [];
            let studentValue = null;
            let studentComponents = null;
            const expectsComponents = true;
            if (expectsComponents) {
                const inputs = positionInputElements();
                const componentPrefix = category === "velocity"
                    ? "速度"
                    : (category === "acceleration" ? "加速度" : "位置");
                studentComponents = {
                    x: parseInputNumber(inputs.x, `${componentPrefix} X`, errors),
                    z: parseInputNumber(inputs.z, `${componentPrefix} Z`, errors)
                };
                Object.entries(studentComponents).forEach(([component, value]) => {
                    if (Number.isFinite(value)) {
                        requireRange(value, `${componentPrefix} ${component.toUpperCase()}`, -1000000, 1000000, errors);
                    }
                });
            } else {
                studentValue = parseInputNumber(theoryCheckSpeed, meta.inputLabel, errors);
                if (Number.isFinite(studentValue) && !meta.allowNegative) {
                    requireRange(studentValue, meta.inputLabel, 0, 1000000, errors);
                }
            }
            if (!challenge) {
                errors.push(`系统尚未生成${meta.label}理论计算题目，请先运行实验并等待理论 CSV 生成。`);
            }
            if (errors.length) {
                theoryTouched[category] = true;
                saveTheoryComponentInputs(category);
                setTheoryCheckResult("failed", "理论计算输入未通过校验。", errors);
                return;
            }

            theoryCheckBtn.disabled = true;
            theoryTouched[category] = true;
            saveTheoryComponentInputs(category);
            setTheoryCheckResult("pending", `正在核对${meta.label}理论计算结果。`);
            try {
                const result = await requestJson("/api/theory/check", {
                    method: "POST",
                    body: JSON.stringify(expectsComponents
                        ? {
                            category,
                            challengeId: challenge.id,
                            studentComponents
                        }
                        : {
                            category,
                            challengeId: challenge.id,
                            studentValue
                        })
                });
                theoryChecks[category] = result;
                theoryUnlocks[category] = Boolean(result.passed || theoryUnlocks[category]);
                kinematicsArtifactsHidden = false;
                if (result.passed) {
                    updateTheoryUnlockState(theoryUnlocks, theoryChecks);
                    await pollKinematicsStatus();
                } else {
                    updateTheoryUnlockState(theoryUnlocks, theoryChecks);
                    setTheoryCheckResult(
                        "failed",
                        `${result.message} 匹配到的理论时间点为 t=${Number(result.matchedTimeS).toFixed(3)} s。`,
                        result.hints || []
                    );
                    await pollKinematicsStatus();
                }
            } catch (error) {
                setTheoryCheckResult("failed", `理论计算验证失败: ${error.message}`);
            } finally {
                theoryCheckBtn.disabled = false;
            }
        });
    }

    clearKinematicsArtifactsBtn.addEventListener("click", clearKinematicsArtifactsDisplay);
    if (showAllArtifacts) {
        showAllArtifacts.addEventListener("change", () => {
            kinematicsArtifactsHidden = false;
            renderKinematicsArtifacts(lastKinematicsArtifacts);
        });
    }
    artifactViewButtons.forEach((button) => {
        button.addEventListener("click", () => {
            saveTheoryComponentInputs(activeTheoryCategory());
            activeArtifactCategory = button.dataset.artifactCategory || "position";
            kinematicsArtifactsHidden = false;
            renderActiveTheoryChallenge();
            updateTheoryUnlockState(theoryUnlocks, theoryChecks);
            renderKinematicsArtifacts(lastKinematicsArtifacts);
        });
    });
    Object.values(positionInputElements()).forEach((input) => {
        if (!input) {
            return;
        }
        input.addEventListener("input", () => saveTheoryComponentInputs());
        input.addEventListener("change", () => saveTheoryComponentInputs());
    });
    if (applyPresetBtn) {
        applyPresetBtn.addEventListener("click", applySelectedPreset);
    }
    stopExperimentBtn.addEventListener("click", async () => {
        if (stopPending) {
            return;
        }
        stopPending = true;
        updateExperimentButtonState();
        stopExperimentBtn.disabled = true;
        const messages = [];
        try {
            await requestJson("/api/stop", { method: "POST", body: "{}" });
            await pollStatus();
            messages.push("虚拟仿真已停止");
        } catch (error) {
            messages.push(`虚拟仿真停止失败: ${error.message}`);
        }

        try {
            await requestJson("/api/kinematics/stop", { method: "POST", body: "{}" });
            await pollKinematicsStatus();
            messages.push("实际实验已停止");
        } catch (error) {
            messages.push(`实际实验停止失败: ${error.message}`);
        }

        try {
            await pollStatus();
            await pollKinematicsStatus();
        } catch (error) {
            messages.push(`停止后状态刷新失败: ${error.message}`);
        } finally {
            stopPending = false;
            stopExperimentBtn.disabled = false;
            releaseStartLockIfIdle();
            log.textContent = messages.join("；");
            setKinematicsLogText(messages.join("；"));
        }
    });

    createJointRows();
    createSpeedRows();
    bindNumberNormalization();
    pollStatus();
    pollKinematicsStatus();
    scheduleStatusPoll(1000);
    setInterval(pollLog, 3000);
    setInterval(pollKinematicsStatus, 2000);
