    const defaults = [
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 }
    ];

    const jointRows = document.getElementById("jointRows");
    const form = document.getElementById("controlForm");
    const startBtn = document.getElementById("startBtn");
    const stopBtn = document.getElementById("stopBtn");
    const statusText = document.getElementById("statusText");
    const jobId = document.getElementById("jobId");
    const simTime = document.getElementById("simTime");
    const frameIndex = document.getElementById("frameIndex");
    const log = document.getElementById("log");
    const vncFrame = document.getElementById("vncFrame");
    const framePreview = document.getElementById("framePreview");
    const viewerOverlay = document.getElementById("viewerOverlay");
    const openVnc = document.getElementById("openVnc");
    const reloadVnc = document.getElementById("reloadVnc");
    const collisionAlert = document.getElementById("collisionAlert");
    const speedRow = document.getElementById("speedRow");
    const velocityResultHint = document.getElementById("velocityResultHint");
    const velocityPlot = document.getElementById("velocityPlot");
    const resultActions = document.getElementById("resultActions");
    const downloadVelocityCsv = document.getElementById("downloadVelocityCsv");
    const simulationValidation = document.getElementById("simulationValidation");
    const simulationTab = document.getElementById("simulationTab");
    const kinematicsTab = document.getElementById("kinematicsTab");
    const simulationPanel = document.getElementById("simulationPanel");
    const kinematicsPanel = document.getElementById("kinematicsPanel");
    const kinematicsForm = document.getElementById("kinematicsForm");
    const kinematicsInitialRow = document.getElementById("kinematicsInitialRow");
    const kinematicsWebRows = document.getElementById("kinematicsWebRows");
    const startKinematicsBtn = document.getElementById("startKinematicsBtn");
    const stopKinematicsBtn = document.getElementById("stopKinematicsBtn");
    const kinematicsStatusText = document.getElementById("kinematicsStatusText");
    const kinematicsJobId = document.getElementById("kinematicsJobId");
    const kinematicsReturnCode = document.getElementById("kinematicsReturnCode");
    const kinematicsOutputDir = document.getElementById("kinematicsOutputDir");
    const kinematicsLog = document.getElementById("kinematicsLog");
    const kinematicsResultHint = document.getElementById("kinematicsResultHint");
    const kinematicsArtifacts = document.getElementById("kinematicsArtifacts");
    const clearKinematicsArtifactsBtn = document.getElementById("clearKinematicsArtifactsBtn");
    const kinematicsValidation = document.getElementById("kinematicsValidation");
    let kinematicsArtifactsHidden = false;

    function toggleInstructions() {
        const content = document.getElementById("instructionsContent");
        content.style.display = (content.style.display === "none") ? "block" : "none";
    }

    function createJointRows() {
        jointRows.innerHTML = defaults.map((item, index) => `
            <tr>
                <td>J${index + 1}</td>
                <td><input class="initial-angle" type="number" step="0.1" min="-360" max="360" value="${item.initial || 0}" data-round="6"></td>
                <td><input class="speed" type="number" step="0.01" min="-1" max="1" value="${item.speed}" data-round="6"></td>
                <td><input class="start" type="number" step="0.1" min="0" value="${item.start}" data-round="6"></td>
                <td><input class="end" type="number" step="0.1" min="0" value="${item.end}" data-round="6"></td>
            </tr>
        `).join("");
    }

    function createSpeedRow() {
        speedRow.innerHTML = Array.from({ length: 6 }, (_, index) => `
            <td><strong id="speedJ${index + 1}">0.000</strong></td>
        `).join("");
    }

    function createKinematicsRows() {
        const initialDefaults = [0, -90, 90, 0, 0, 0];
        const webDefaults = [
            { speed: 0, start: 0, end: 14 },
            { speed: 0, start: 0, end: 14 },
            { speed: 0, start: 0, end: 14 },
            { speed: 0, start: 0, end: 0 },
            { speed: 0, start: 0, end: 0 },
            { speed: 0, start: 0, end: 0 }
        ];
        kinematicsInitialRow.innerHTML = initialDefaults.map((value, index) => `
            <td><input class="kin-initial" type="number" step="1" value="${value}" data-round="6" aria-label="J${index + 1} 初始角"></td>
        `).join("");
        kinematicsWebRows.innerHTML = webDefaults.map((item, index) => `
            <tr>
                <td>J${index + 1}</td>
                <td><input class="kin-speed" type="number" step="0.01" value="${item.speed}" data-round="6" aria-label="J${index + 1} 角速度"></td>
                <td><input class="kin-start-time" type="number" step="1" min="0" value="${item.start}" data-round="6" aria-label="J${index + 1} 开始时间"></td>
                <td><input class="kin-end-time" type="number" step="1" min="0" value="${item.end}" data-round="6" aria-label="J${index + 1} 结束时间"></td>
            </tr>
        `).join("");
    }

    function showPanel(name) {
        const showKinematics = name === "kinematics";
        simulationPanel.classList.toggle("active", !showKinematics);
        kinematicsPanel.classList.toggle("active", showKinematics);
        simulationTab.classList.toggle("active", !showKinematics);
        kinematicsTab.classList.toggle("active", showKinematics);
    }

    function vncUrl() {
        const host = window.location.hostname || "127.0.0.1";
        const port = window.location.port || (window.location.protocol === "https:" ? "443" : "80");
        const params = new URLSearchParams({
            host,
            port,
            path: "websockify",
            scale: "true",
            resize: "scale",
            view_only: "0",
            shared: "true"
        });
        return `${window.location.protocol}//${host}:${port}/novnc/vnc_lite.html?${params.toString()}`;
    }

    function loadVnc() {
        const url = vncUrl();
        vncFrame.src = url;
        openVnc.href = url;
    }

    let currentJobId = null;
    let runStartedAt = 0;
    let statusPollTimer = null;
    let statusPollInFlight = false;
    let streamJobId = null;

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

    function embedVnc() {
        loadVnc();
        vncFrame.style.display = "block";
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
            input.addEventListener("input", () => normalizeNumberInput(input));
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

    function requireRange(value, label, min, max, errors) {
        if (!Number.isFinite(value)) {
            return;
        }
        if (value < min || value > max) {
            errors.push(`${label} 必须在 ${min} 到 ${max} 之间。`);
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
                errors.push(`J${index + 1} 结束时间不能超过总时长。`);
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

    function buildSimulationPayload() {
        const errors = [];
        const payload = {
            initialAngles: parseNumberList(".initial-angle", "初始角度", errors),
            speeds: parseNumberList(".speed", "角速度", errors),
            starts: parseNumberList(".start", "开始时间", errors),
            ends: parseNumberList(".end", "结束时间", errors),
            duration: parseInputNumber(numberInput("duration"), "总时长", errors),
            stepDt: parseInputNumber(numberInput("stepDt"), "仿真步长", errors),
            frameInterval: parseInputNumber(numberInput("frameInterval"), "状态保存间隔", errors),
            renderFps: parseInputNumber(numberInput("renderFps"), "画面刷新率", errors),
            jointLimitDeg: parseInputNumber(numberInput("jointLimitDeg"), "关节限位", errors),
            collisionCheckInterval: 0.10,
            collisionClearance: parseInputNumber(numberInput("collisionClearance"), "碰撞安全间隙", errors)
        };

        payload.initialAngles.forEach((value, index) => requireRange(value, `J${index + 1} 初始角度`, -payload.jointLimitDeg, payload.jointLimitDeg, errors));
        payload.speeds.forEach((value, index) => requireRange(value, `J${index + 1} 角速度`, -1, 1, errors));
        validateTimes(payload.starts, payload.ends, payload.duration, errors);
        requireRange(payload.duration, "总时长", 1, 3600, errors);
        requireRange(payload.stepDt, "仿真步长", 0.0005, 0.005, errors);
        requireRange(payload.frameInterval, "状态保存间隔", 0.001, 2, errors);
        requireRange(payload.renderFps, "画面刷新率", 5, 60, errors);
        requireRange(payload.jointLimitDeg, "关节限位", 5, 360, errors);
        requireRange(payload.collisionClearance, "碰撞安全间隙", 0, 0.05, errors);

        return { payload, errors };
    }

    function buildKinematicsPayload() {
        const errors = [];
        const mode = document.getElementById("kinematicsMode").value;
        const confirmRealRobot = document.getElementById("confirmRealRobot").checked;
        const payload = {
            experimentName: document.getElementById("experimentName").value,
            mode,
            initial: parseNumberList(".kin-initial", "初始角", errors),
            speeds: parseNumberList(".kin-speed", "角速度", errors),
            starts: parseNumberList(".kin-start-time", "开始时间", errors),
            ends: parseNumberList(".kin-end-time", "结束时间", errors),
            duration: parseInputNumber(numberInput("kinematicsDuration"), "总时长", errors),
            speedRamp: parseInputNumber(numberInput("kinematicsSpeedRamp"), "启动平滑时间", errors),
            jointLimitDeg: parseInputNumber(numberInput("kinematicsJointLimitDeg"), "相对关节限位", errors),
            globalSpeed: parseInputNumber(numberInput("globalSpeed"), "全局速度", errors),
            moveToStartSpeed: parseInputNumber(numberInput("moveToStartSpeed"), "起点移动速度", errors),
            smoothWindow: parseInputNumber(numberInput("smoothWindow"), "平滑窗口", errors),
            skipStartMove: document.getElementById("skipStartMove").checked,
            confirmRealRobot
        };

        if (mode === "full" && !confirmRealRobot) {
            errors.push("完整实机实验必须先勾选真实机械臂确认。");
        }
        validateTimes(payload.starts, payload.ends, payload.duration, errors);
        requireRange(payload.duration, "总时长", 1, 3600, errors);
        requireRange(payload.speedRamp, "启动平滑时间", 0, 2, errors);
        requireRange(payload.jointLimitDeg, "相对关节限位", 5, 360, errors);
        requireRange(payload.globalSpeed, "全局速度", 0, 100, errors);
        requireRange(payload.moveToStartSpeed, "起点移动速度", 0, 100, errors);
        requireRange(payload.smoothWindow, "平滑窗口", 1, 10001, errors);
        payload.speeds.forEach((value, index) => requireRange(value, `J${index + 1} 角速度`, -1, 1, errors));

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

    function clearKinematicsArtifactsDisplay() {
        kinematicsArtifactsHidden = true;
        kinematicsArtifacts.innerHTML = "";
        kinematicsResultHint.textContent = "当前结果显示已清空，文件仍保留在输出目录中。新任务完成后会重新显示结果。";
    }

    function renderKinematicsArtifacts(artifacts) {
        if (kinematicsArtifactsHidden) {
            return;
        }
        const items = Array.isArray(artifacts) ? artifacts : [];
        if (!items.length) {
            kinematicsArtifacts.innerHTML = "";
            kinematicsResultHint.textContent = "运行后会在这里显示关节中心总速度图和 J1-J6 速度分量图。";
            return;
        }

        kinematicsResultHint.textContent = `当前显示 ${items.length} 张速度结果图。`;
        kinematicsArtifacts.innerHTML = items.map((item) => {
            const name = displayArtifactName(item);
            const url = item.url || "#";
            if (item.type === "png") {
                return `
                    <div class="artifact-item">
                        <a href="${url}" target="_blank" rel="noopener">${name}</a>
                        <img src="${url}" alt="${name}">
                    </div>
                `;
            }
            return `
                <div class="artifact-item">
                    <a href="${url}" target="_blank" rel="noopener">${name}</a>
                </div>
            `;
        }).join("");
    }

    function updateKinematicsStatus(data) {
        const running = Boolean(data.running);
        kinematicsStatusText.textContent = running ? "运动学任务运行中" : "空闲 / 已结束";
        kinematicsStatusText.className = running ? "running-text" : "idle-text";
        startKinematicsBtn.disabled = running;
        kinematicsJobId.textContent = data.jobId ? (running ? "运行中" : data.jobId.slice(0, 8)) : "-";
        kinematicsReturnCode.textContent = data.returnCode === null || data.returnCode === undefined ? "-" : data.returnCode;
        kinematicsOutputDir.textContent = data.outputDir || "-";

        if (data.log) {
            kinematicsLog.textContent = data.log;
            kinematicsLog.scrollTop = kinematicsLog.scrollHeight;
        }
        renderKinematicsArtifacts(data.artifacts);

        if (!running && data.jobId && data.returnCode === 0) {
            kinematicsStatusText.textContent = "运动学任务完成";
            kinematicsStatusText.className = "idle-text";
        } else if (!running && data.jobId && data.returnCode !== null && data.returnCode !== undefined && data.returnCode !== 0) {
            kinematicsStatusText.textContent = "运动学任务失败";
            kinematicsStatusText.className = "invalid-text";
        }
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
        statusText.textContent = isRunning ? "仿真运行中" : "空闲 / 已结束";
        statusText.className = isRunning ? "running-text" : "idle-text";
        startBtn.disabled = isRunning;
    }

    let lastFrameIndex = null;
    let lastFrameUrl = null;

    function updateEndpointSpeedReadout(speeds) {
        const values = Array.isArray(speeds) && speeds.length === 6 ? speeds : [0, 0, 0, 0, 0, 0];
        values.forEach((value, index) => {
            const cell = document.getElementById(`speedJ${index + 1}`);
            if (cell) {
                cell.textContent = Number(value || 0).toFixed(3);
            }
        });
    }

    function updateVelocityResult(data) {
        if (data.velocityPlotUrl) {
            velocityPlot.src = data.velocityPlotUrl;
            velocityPlot.style.display = "block";
            velocityResultHint.textContent = "关节末端线速度曲线已生成。";
        } else if (data.running) {
            velocityPlot.style.display = "none";
            velocityResultHint.textContent = "仿真结束后会生成关节末端线速度曲线。";
        }

        if (data.velocityCsvUrl) {
            downloadVelocityCsv.href = data.velocityCsvUrl;
            resultActions.style.display = "block";
        } else if (data.running) {
            downloadVelocityCsv.href = "#";
            resultActions.style.display = "none";
        }
    }

    function updateStatus(data) {
        setRunning(Boolean(data.running));

        const state = data.state || {};
        if (data.jobId && data.jobId !== currentJobId) {
            currentJobId = data.jobId;
            lastFrameIndex = null;
            lastFrameUrl = null;
        }
        simTime.textContent = typeof state.time_s === "number" ? `${state.time_s.toFixed(3)} s` : "0.000 s";
        frameIndex.textContent = state.frame_index ?? 0;
        updateEndpointSpeedReadout(state.joint_endpoint_speeds_m_s);
        updateVelocityResult(data);
        jobId.textContent = data.running
            ? "运行中"
            : (state.invalid ? "参数不可实现" : (state.finished ? "已完成" : "-"));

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

        if (data.latestFrameUrl && state.frame_index !== lastFrameIndex) {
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
                "Chrono 正在初始化",
                `正在启动容器并构建 FR5/Cascade 可视模型，通常需要约 6-8 秒。已等待 ${elapsed} 秒。`
            );
        }

        if (!data.running && state.finished && !state.invalid) {
            statusText.textContent = "仿真完成";
            statusText.className = "idle-text";
            setViewerOverlay("", "", false);
            log.textContent = "仿真已完成，未检测到碰撞干涉。";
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
                    log.textContent = "检测到运动干涉，仿真已停止。请调整关节速度或运动时间后重新开始。";
                } else if (data.log.includes("ERROR:")) {
                    log.textContent = "仿真启动或运行失败，请检查输入参数后重试。";
                } else if (!log.textContent || log.textContent === "等待启动。") {
                    log.textContent = "仿真正在运行，暂无异常。";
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
            kinematicsLog.textContent = `运动学状态查询失败: ${error.message}`;
        }
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        const { payload, errors } = buildSimulationPayload();
        showValidation(simulationValidation, errors);
        if (errors.length) {
            log.textContent = "仿真参数未通过校验，请按左侧提示修改。";
            return;
        }

        log.textContent = "正在启动 Chrono 仿真...";
        runStartedAt = Date.now();
        currentJobId = null;
        clearFramePreview();
        vncFrame.style.display = "none";
        lastFrameIndex = null;
        lastFrameUrl = null;
        collisionAlert.style.display = "none";
        collisionAlert.textContent = "";
        velocityPlot.style.display = "none";
        velocityPlot.removeAttribute("src");
        velocityResultHint.textContent = "仿真结束后会生成关节末端线速度曲线。";
        resultActions.style.display = "none";
        downloadVelocityCsv.href = "#";
        updateEndpointSpeedReadout([0, 0, 0, 0, 0, 0]);
        setViewerOverlay(
            "Chrono 正在初始化",
            "正在启动容器并构建 FR5/Cascade 可视模型，通常需要约 6-8 秒。"
        );
        try {
            const data = await requestJson("/api/start", {
                method: "POST",
                body: JSON.stringify(payload)
            });
            log.textContent = "仿真已启动，画面加载中。";
            await pollStatus();
            await pollStartupFast();
        } catch (error) {
            log.textContent = `启动失败: ${error.message}`;
            setViewerOverlay("启动失败", error.message);
        }
    });

    stopBtn.addEventListener("click", async () => {
        try {
            await requestJson("/api/stop", { method: "POST", body: "{}" });
            await pollStatus();
            log.textContent = "当前仿真已停止。";
        } catch (error) {
            log.textContent = `停止失败: ${error.message}`;
        }
    });

    reloadVnc.addEventListener("click", embedVnc);
    simulationTab.addEventListener("click", () => showPanel("simulation"));
    kinematicsTab.addEventListener("click", () => showPanel("kinematics"));

    kinematicsForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        const { payload, errors } = buildKinematicsPayload();
        showValidation(kinematicsValidation, errors);
        if (errors.length) {
            kinematicsLog.textContent = "运动学参数未通过校验，请按左侧提示修改。";
            return;
        }

        kinematicsLog.textContent = "正在启动运动学任务...";
        kinematicsArtifactsHidden = false;
        kinematicsArtifacts.innerHTML = "";
        kinematicsResultHint.textContent = "运动学任务运行中。";
        try {
            await requestJson("/api/kinematics/start", {
                method: "POST",
                body: JSON.stringify(payload)
            });
            await pollKinematicsStatus();
        } catch (error) {
            kinematicsLog.textContent = `运动学任务启动失败: ${error.message}`;
        }
    });

    clearKinematicsArtifactsBtn.addEventListener("click", clearKinematicsArtifactsDisplay);
    stopKinematicsBtn.addEventListener("click", async () => {
        try {
            await requestJson("/api/kinematics/stop", { method: "POST", body: "{}" });
            await pollKinematicsStatus();
            kinematicsLog.textContent = "当前运动学任务已停止。";
        } catch (error) {
            kinematicsLog.textContent = `停止运动学任务失败: ${error.message}`;
        }
    });

    createJointRows();
    createSpeedRow();
    createKinematicsRows();
    bindNumberNormalization();
    loadVnc();
    pollStatus();
    pollKinematicsStatus();
    scheduleStatusPoll(1000);
    setInterval(pollLog, 3000);
    setInterval(pollKinematicsStatus, 2000);
