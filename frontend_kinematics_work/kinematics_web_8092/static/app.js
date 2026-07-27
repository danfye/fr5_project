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
    const kinematicsLog = document.getElementById("kinematicsLog");
    const kinematicsDetailLog = document.getElementById("kinematicsDetailLog");
    const kinematicsResultHint = document.getElementById("kinematicsResultHint");
    const kinematicsArtifacts = document.getElementById("kinematicsArtifacts");
    const clearKinematicsArtifactsBtn = document.getElementById("clearKinematicsArtifactsBtn");
    const kinematicsValidation = document.getElementById("kinematicsValidation");
    const theoryCheckTime = document.getElementById("theoryCheckTime");
    const theoryCheckJoint = document.getElementById("theoryCheckJoint");
    const theoryCheckSpeed = document.getElementById("theoryCheckSpeed");
    const theoryCheckBtn = document.getElementById("theoryCheckBtn");
    const theoryCheckResult = document.getElementById("theoryCheckResult");
    const theoryChallengeText = document.getElementById("theoryChallengeText");
    const theoryParameterTables = document.getElementById("theoryParameterTables");
    const theoryLockNotice = document.getElementById("theoryLockNotice");
    const analysisMetricsHint = document.getElementById("analysisMetricsHint");
    const analysisMetrics = document.getElementById("analysisMetrics");
    let kinematicsArtifactsHidden = false;
    let theoryUnlocked = false;
    let currentTheoryChallenge = null;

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

    function renderKinematicsArtifacts(artifacts) {
        if (kinematicsArtifactsHidden) {
            return;
        }
        const items = Array.isArray(artifacts) ? artifacts : [];
        if (!items.length) {
            kinematicsArtifacts.innerHTML = "";
            kinematicsResultHint.textContent = theoryUnlocked
                ? "理论曲线已解锁。完整对比图生成后会显示在这里。"
                : "运行后会在这里显示不含理论曲线的虚拟仿真/实际观察图；通过理论计算验证后解锁完整对比图。";
            return;
        }

        kinematicsResultHint.textContent = theoryUnlocked
            ? `理论曲线已解锁，当前显示 ${items.length} 张完整对比图。`
            : `理论曲线未解锁，当前显示 ${items.length} 张虚拟仿真/实际观察图。`;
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

    function formatMetricNumber(value, decimals = 3, suffix = "") {
        const numeric = Number(value);
        return Number.isFinite(numeric) ? `${numeric.toFixed(decimals)}${suffix}` : "-";
    }

    function renderAnalysisMetrics(metrics) {
        if (!analysisMetrics || !analysisMetricsHint) {
            return;
        }

        if (!theoryUnlocked) {
            analysisMetricsHint.textContent = "理论曲线未解锁时不显示误差指标。";
            analysisMetrics.innerHTML = "";
            return;
        }

        const comparisons = Array.isArray(metrics?.comparisons) ? metrics.comparisons : [];
        if (!comparisons.length) {
            analysisMetricsHint.textContent = "完整对比数据生成后会在这里显示误差指标。";
            analysisMetrics.innerHTML = "";
            return;
        }

        const worst = metrics.summary?.worstByMaxError;
        analysisMetricsHint.textContent = worst
            ? `最大速度误差：${worst.comparisonLabel} ${worst.joint}，${formatMetricNumber(worst.maxAbsErrorMmS, 3, " mm/s")}，t=${formatMetricNumber(worst.maxAbsErrorTimeS, 3, " s")}。`
            : "已生成速度误差指标。";

        analysisMetrics.innerHTML = comparisons.map((comparison) => {
            const smoothText = comparison.smoothWindow
                ? `实际曲线使用 ${comparison.smoothWindow} 点移动平均。`
                : "按理论时间点对实验曲线线性插值。";
            const rows = (comparison.rows || []).map((row) => `
                <tr>
                    <td>${row.joint}</td>
                    <td>${formatMetricNumber(row.rmsErrorMmS, 3)}</td>
                    <td>${formatMetricNumber(row.maxAbsErrorMmS, 3)}</td>
                    <td>${formatMetricNumber(row.maxAbsErrorTimeS, 3)}</td>
                    <td>${formatMetricNumber(row.referencePeakMmS, 3)}</td>
                    <td>${formatMetricNumber(row.candidatePeakMmS, 3)}</td>
                    <td>${formatMetricNumber(row.rmsPercentOfReferencePeak, 2, "%")}</td>
                </tr>
            `).join("");
            return `
                <div class="analysis-comparison">
                    <div class="analysis-title">${comparison.label}</div>
                    <p class="viewer-hint">${smoothText}</p>
                    <table class="analysis-table">
                        <thead>
                        <tr>
                            <th>关节</th>
                            <th>RMS 误差 mm/s</th>
                            <th>最大误差 mm/s</th>
                            <th>最大误差时刻 s</th>
                            <th>理论峰值 mm/s</th>
                            <th>${comparison.candidateLabel || "实验"}峰值 mm/s</th>
                            <th>RMS/理论峰值</th>
                        </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            `;
        }).join("");
    }

    function renderTheoryParameterTables(challenge) {
        if (!theoryParameterTables) {
            return;
        }
        if (!challenge) {
            theoryParameterTables.innerHTML = "";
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
            ["J1-J2", armLengths.cadFaceJ1ToJ2, armLengths.drawingJ1ToJ2Offset],
            ["J2-J3", armLengths.cadFaceJ2ToJ3, armLengths.drawingJ2ToJ3],
            ["J3-J4", armLengths.cadFaceJ3ToJ4, armLengths.drawingJ3ToJ4],
            ["J4-J5", armLengths.cadFaceJ4ToJ5, armLengths.drawingJ4ToJ5],
            ["J5-J6", armLengths.cadFaceJ5ToJ6, armLengths.drawingJ5ToJ6],
        ].map(([label, cadFace, drawing]) => `
            <tr>
                <td>${label}</td>
                <td>${formatTheoryNumber(cadFace)}</td>
                <td>${formatTheoryNumber(drawing)}</td>
            </tr>
        `).join("");

        theoryParameterTables.innerHTML = `
            <div class="parameter-table-block">
                <h4>简化计算数据</h4>
                <p class="viewer-hint">目标点 J4 坐标：(${formatTheoryNumber(targetCenter.x)}, ${formatTheoryNumber(targetCenter.y)}, ${formatTheoryNumber(targetCenter.z)}) mm。先分别计算 J1/J2/J3 对 J4 的速度贡献，再合成为 J4 速度大小。</p>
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
                    <tr><th>段</th><th>当前 cad-face 等效长度 mm</th><th>图纸/草稿参考 mm</th></tr>
                    </thead>
                    <tbody>${lengthRows}</tbody>
                    </table>
                    <p class="viewer-hint">判题标准使用 cad-face 运动学模型；图纸/草稿参考用于理解结构尺寸。</p>
                </div>
            </details>
        `;
    }

    function updateTheoryChallenge(challenge) {
        currentTheoryChallenge = challenge || null;
        if (currentTheoryChallenge) {
            if (theoryCheckTime) {
                theoryCheckTime.value = Number(currentTheoryChallenge.timeS).toFixed(3);
            }
            if (theoryCheckJoint) {
                theoryCheckJoint.value = currentTheoryChallenge.joint;
            }
            if (theoryChallengeText) {
                theoryChallengeText.innerHTML =
                    `系统题目：请计算 <strong>${currentTheoryChallenge.joint} 关节中心</strong> 在 ` +
                    `<strong>t = ${Number(currentTheoryChallenge.timeS).toFixed(3)} s</strong> 时的速度大小，单位 mm/s。` +
                    `<br><span>${currentTheoryChallenge.selectionNote || ""}</span>`;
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
                theoryChallengeText.textContent = "系统会在理论 CSV 生成后自动选择一道 J4 非零速度题目。";
            }
            if (theoryCheckBtn) {
                theoryCheckBtn.disabled = true;
            }
            renderTheoryParameterTables(null);
        }
    }

    function updateTheoryUnlockState(unlocked, theoryCheck) {
        theoryUnlocked = Boolean(unlocked);
        if (theoryLockNotice) {
            theoryLockNotice.textContent = theoryUnlocked
                ? "理论曲线已解锁：当前结果图可以显示完整理论/虚拟仿真/实际对比。"
                : "理论曲线未解锁：当前只显示虚拟仿真/实际观察图。";
            theoryLockNotice.className = theoryUnlocked
                ? "viewer-hint lock-notice unlocked"
                : "viewer-hint lock-notice";
        }
        if (!theoryCheckResult) {
            return;
        }
        if (theoryCheck && theoryCheck.passed) {
            setTheoryCheckResult(
                "passed",
                `计算通过：${theoryCheck.joint} 在 t=${Number(theoryCheck.matchedTimeS).toFixed(3)} s 的理论速度为 ${Number(theoryCheck.expectedSpeedMmS).toFixed(3)} mm/s。`,
                [
                    `你的结果：${Number(theoryCheck.studentSpeedMmS).toFixed(3)} mm/s`,
                    `绝对误差：${Number(theoryCheck.absErrorMmS).toFixed(3)} mm/s，允许误差：${Number(theoryCheck.toleranceMmS).toFixed(3)} mm/s`,
                ]
            );
        } else if (!theoryUnlocked && !theoryCheckResult.dataset.touched) {
            setTheoryCheckResult("pending", "运行实验并生成理论 CSV 后，可在这里提交计算结果。");
        }
    }

    function updateKinematicsStatus(data) {
        const running = Boolean(data.running);
        experimentRunning = running;
        kinematicsStatusText.textContent = running ? "实际实验运行中" : "空闲 / 已结束";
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
        updateActualSpeedReadout(data.speedSummary);
        updateTheoryChallenge(data.theoryChallenge);
        updateTheoryUnlockState(data.theoryUnlocked, data.theoryCheck);
        renderAnalysisMetrics(data.analysisMetrics);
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
        theoryUnlocked = false;
        updateTheoryChallenge(null);
        if (theoryCheckSpeed) {
            theoryCheckSpeed.value = "";
        }
        if (theoryCheckResult) {
            theoryCheckResult.dataset.touched = "";
            setTheoryCheckResult("pending", "新实验已开始。系统会在理论 CSV 生成后自动选择一道 J4 非零速度题目。");
        }
        updateTheoryUnlockState(false, null);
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

    if (theoryCheckBtn) {
        theoryCheckBtn.addEventListener("click", async () => {
            const errors = [];
            const studentSpeedMmS = parseInputNumber(theoryCheckSpeed, "计算速度", errors);
            if (Number.isFinite(studentSpeedMmS)) {
                requireRange(studentSpeedMmS, "计算速度", 0, 1000000, errors);
            }
            if (!currentTheoryChallenge) {
                errors.push("系统尚未生成理论计算题目，请先运行实验并等待理论 CSV 生成。");
            }
            if (errors.length) {
                theoryCheckResult.dataset.touched = "1";
                setTheoryCheckResult("failed", "理论计算输入未通过校验。", errors);
                return;
            }

            theoryCheckBtn.disabled = true;
            theoryCheckResult.dataset.touched = "1";
            setTheoryCheckResult("pending", "正在核对理论计算结果。");
            try {
                const result = await requestJson("/api/theory/check", {
                    method: "POST",
                    body: JSON.stringify({
                        challengeId: currentTheoryChallenge.id,
                        studentSpeedMmS
                    })
                });
                if (result.passed) {
                    updateTheoryUnlockState(true, result);
                    await pollKinematicsStatus();
                } else {
                    updateTheoryUnlockState(false, result);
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
