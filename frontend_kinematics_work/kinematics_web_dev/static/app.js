    const defaults = [
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 },
        { initial: 0, speed: 0, start: 0, end: 0 }
    ];
    const kinematicsDefaults = {
        jointLimitDeg: 180,
        globalSpeed: 100,
        moveToStartSpeed: 20,
        smoothWindow: 15
    };

    const jointRows = document.getElementById("jointRows");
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
    const resultActions = document.getElementById("resultActions");
    const downloadKinematicsCsv = document.getElementById("downloadKinematicsCsv");
    const simulationValidation = document.getElementById("simulationValidation");
    const simulationPanel = document.getElementById("simulationPanel");
    const kinematicsPanel = document.getElementById("kinematicsPanel");
    const kinematicsStatusText = document.getElementById("kinematicsStatusText");
    const kinematicsJobId = document.getElementById("kinematicsJobId");
    const kinematicsReturnCode = document.getElementById("kinematicsReturnCode");
    const kinematicsOutputDir = document.getElementById("kinematicsOutputDir");
    const kinematicsLog = document.getElementById("kinematicsLog");
    const kinematicsDetailLog = document.getElementById("kinematicsDetailLog");
    const kinematicsResultHint = document.getElementById("kinematicsResultHint");
    const kinematicsArtifacts = document.getElementById("kinematicsArtifacts");
    const clearKinematicsArtifactsBtn = document.getElementById("clearKinematicsArtifactsBtn");
    const kinematicsValidation = document.getElementById("kinematicsValidation");
    let kinematicsArtifactsHidden = false;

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
                <td><input class="speed" type="number" step="0.01" min="-1" max="1" value="${item.speed}" data-round="6"></td>
                <td><input class="start" type="number" step="0.1" min="0" value="${item.start}" data-round="6"></td>
                <td><input class="end" type="number" step="0.1" min="0" value="${item.end}" data-round="6"></td>
            </tr>
        `).join("");
    }

    function createSpeedRows() {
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

    function updateExperimentButtonState() {
        startExperimentBtn.disabled = simulationRunning || experimentRunning;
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

    function buildSharedMotionPayload(errors) {
        return {
            initialAngles: parseNumberList(".initial-angle", "初始角度", errors),
            speeds: parseNumberList(".speed", "角速度", errors),
            starts: parseNumberList(".start", "开始时间", errors),
            ends: parseNumberList(".end", "结束时间", errors),
            duration: parseInputNumber(numberInput("duration"), "总时长", errors)
        };
    }

    function validateSharedMotionPayload(payload, errors) {
        payload.speeds.forEach((value, index) => requireRange(value, `J${index + 1} 角速度`, -1, 1, errors));
        validateTimes(payload.starts, payload.ends, payload.duration, errors);
        requireRange(payload.duration, "总时长", 1, 3600, errors);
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
            speeds: shared.speeds,
            starts: shared.starts,
            ends: shared.ends,
            duration: shared.duration,
            speedRamp: parseInputNumber(numberInput("kinematicsSpeedRamp"), "启动平滑时间", errors),
            jointLimitDeg: kinematicsDefaults.jointLimitDeg,
            globalSpeed: kinematicsDefaults.globalSpeed,
            moveToStartSpeed: kinematicsDefaults.moveToStartSpeed,
            smoothWindow: kinematicsDefaults.smoothWindow,
            skipStartMove: document.getElementById("skipStartMove").checked,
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
            kinematicsResultHint.textContent = "运行后会在这里显示关节中心总速度图和 J1-J6 速度分量图；仿真 CSV 可用时会自动加入虚拟仿真曲线。";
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
        experimentRunning = running;
        kinematicsStatusText.textContent = running ? "实际实验运行中" : "空闲 / 已结束";
        kinematicsStatusText.className = running ? "running-text" : "idle-text";
        updateExperimentButtonState();
        kinematicsJobId.textContent = data.jobId ? (running ? "运行中" : data.jobId.slice(0, 8)) : "-";
        kinematicsReturnCode.textContent = data.returnCode === null || data.returnCode === undefined ? "-" : data.returnCode;
        kinematicsOutputDir.textContent = data.outputDir || "-";

        if (data.logSummary || data.log) {
            const summary = data.logSummary || String(data.log || "").split("\n").slice(-8).join("\n");
            kinematicsLog.textContent = summary || "等待实际实验。";
            kinematicsLog.scrollTop = kinematicsLog.scrollHeight;
        }
        if (kinematicsDetailLog && data.log) {
            kinematicsDetailLog.textContent = data.log;
            kinematicsDetailLog.scrollTop = kinematicsDetailLog.scrollHeight;
        }
        updateActualSpeedReadout(data.speedSummary);
        renderKinematicsArtifacts(data.artifacts);

        if (!running && data.jobId && data.returnCode === 0) {
            kinematicsStatusText.textContent = "实际实验完成";
            kinematicsStatusText.className = "idle-text";
        } else if (!running && data.jobId && data.returnCode !== null && data.returnCode !== undefined && data.returnCode !== 0) {
            kinematicsStatusText.textContent = "实际实验失败";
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
        simulationRunning = Boolean(isRunning);
        statusText.textContent = simulationRunning ? "虚拟仿真运行中" : "空闲 / 已结束";
        statusText.className = simulationRunning ? "running-text" : "idle-text";
        updateExperimentButtonState();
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

    function updateKinematicsCsvDownload(data) {
        if (data.kinematicsCsvUrl) {
            if (downloadKinematicsCsv) {
                downloadKinematicsCsv.href = data.kinematicsCsvUrl;
                downloadKinematicsCsv.style.display = "inline-block";
            }
            if (resultActions) {
                resultActions.style.display = "block";
            }
        } else if (data.running) {
            if (downloadKinematicsCsv) {
                downloadKinematicsCsv.href = "#";
                downloadKinematicsCsv.style.display = "inline-block";
            }
            if (resultActions) {
                resultActions.style.display = "none";
            }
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
        const endpointSpeeds = state.joint_endpoint_speeds_mm_s ||
            (Array.isArray(state.joint_endpoint_speeds_m_s)
                ? state.joint_endpoint_speeds_m_s.map((value) => Number(value || 0) * 1000)
                : null);
        updateEndpointSpeedReadout(endpointSpeeds);
        updateTheorySpeedReadout(data.speedSummary);
        updateKinematicsCsvDownload(data);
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
                "虚拟仿真正在初始化",
                `正在启动容器并构建 FR5/Cascade 可视模型，通常需要约 6-8 秒。已等待 ${elapsed} 秒。`
            );
        }

        if (!data.running && state.finished && !state.invalid) {
            statusText.textContent = "虚拟仿真完成";
            statusText.className = "idle-text";
            setViewerOverlay("", "", false);
            log.textContent = "虚拟仿真已完成，未检测到碰撞干涉。";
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
        if (resultActions) {
            resultActions.style.display = "none";
        }
        if (downloadKinematicsCsv) {
            downloadKinematicsCsv.href = "#";
            downloadKinematicsCsv.style.display = "inline-block";
        }
        updateEndpointSpeedReadout([0, 0, 0, 0, 0, 0]);
        updateTheoryActualSpeedReadouts({});
        kinematicsArtifactsHidden = false;
        kinematicsArtifacts.innerHTML = "";
        kinematicsResultHint.textContent = message;
        setKinematicsLogText(message);
        setViewerOverlay(
            "虚拟仿真正在初始化",
            "正在启动容器并构建 FR5/Cascade 可视模型，通常需要约 6-8 秒。"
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
        try {
            await startVirtualSimulation(simulationPayload);
        } catch (error) {
            log.textContent = `虚拟仿真启动失败: ${error.message}`;
            setKinematicsLogText("虚拟仿真启动失败，已取消理论结果生成。");
            setViewerOverlay("虚拟仿真启动失败", error.message);
            return;
        }

        try {
            await requestJson("/api/kinematics/start", {
                method: "POST",
                body: JSON.stringify({
                    ...kinematicsPayload,
                    mode: "theory-only"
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

        try {
            await requestJson("/api/sync/start", {
                method: "POST",
                body: JSON.stringify(syncPayload)
            });
            await pollStatus();
            await pollKinematicsStatus();
        } catch (error) {
            log.textContent = `同步任务启动失败: ${error.message}`;
            setKinematicsLogText(`同步任务启动失败: ${error.message}`);
            setViewerOverlay("同步任务启动失败", error.message);
        }
    }

    experimentForm.addEventListener("submit", async (event) => {
        event.preventDefault();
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
    });

    clearKinematicsArtifactsBtn.addEventListener("click", clearKinematicsArtifactsDisplay);
    stopExperimentBtn.addEventListener("click", async () => {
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

        log.textContent = messages.join("；");
        setKinematicsLogText(messages.join("；"));
    });

    createJointRows();
    createSpeedRows();
    bindNumberNormalization();
    pollStatus();
    pollKinematicsStatus();
    scheduleStatusPoll(1000);
    setInterval(pollLog, 3000);
    setInterval(pollKinematicsStatus, 2000);
