const API = "";

let pollTimer = null;
let devicesCache = [];
/** @type {'devices'|'jobs'|'health'|'monitor'|'settings'} */
let activeSection = "devices";
/** @type {boolean} */
let prevRunInProgress = false;

function $(sel) {
  return document.querySelector(sel);
}

function showError(message) {
  const el = $("#global-error");
  if (!message) {
    el.classList.add("hidden");
    el.textContent = "";
    return;
  }
  el.textContent = message;
  el.classList.remove("hidden");
}

async function fetchJson(path, options) {
  const res = await fetch(`${API}${path}`, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.error || `${res.status} ${res.statusText}`;
    throw new Error(msg);
  }
  return data;
}

function pillClass(uiStatus) {
  if (uiStatus === "running") return "running";
  if (uiStatus === "success") return "success";
  if (uiStatus === "failed") return "failed";
  return "idle";
}

function pillLabel(uiStatus) {
  const map = {
    idle: "Sẵn sàng",
    running: "Đang chạy",
    success: "Xong",
    failed: "Lỗi",
  };
  return map[uiStatus] || uiStatus;
}

function selectedSerials() {
  const boxes = document.querySelectorAll(".device-check:checked");
  return Array.from(boxes).map((cb) => cb.dataset.serial);
}

function renderSummary(summary) {
  if (!summary) return;
  $("#sum-total").textContent = String(summary.total ?? 0);
  $("#sum-idle").textContent = String(summary.idle ?? 0);
  $("#sum-running").textContent = String(summary.running ?? 0);
  $("#sum-success").textContent = String(summary.success ?? 0);
  $("#sum-failed").textContent = String(summary.failed ?? 0);
  $("#sum-emulator").textContent = String(summary.emulator ?? 0);
  $("#sum-real").textContent = String(summary.real ?? 0);
}

function renderDeviceRows(devices, _runInProgress) {
  const tbody = $("#device-table-body");
  const colspan = 13;
  if (!devices.length) {
    tbody.innerHTML = `<tr><td colspan="${colspan}" class="muted center">Không có thiết bị online.</td></tr>`;
    return;
  }
  tbody.innerHTML = devices
    .map((d, i) => {
      const wi = d.worker_index != null ? d.worker_index : "—";
      const note = d.last_result_message
        ? `<span class="cell-clamp" title="${escapeAttr(d.last_result_message)}">${escapeHtml(d.last_result_message)}</span>${
            d.last_result_phase ? `<div class="muted small mono">${escapeHtml(d.last_result_phase)}</div>` : ""
          }`
        : "—";
      return `
      <tr data-serial="${escapeAttr(d.serial)}">
        <td class="col-check">
          <input type="checkbox" class="device-check" data-serial="${escapeAttr(d.serial)}" />
        </td>
        <td class="mono muted">${i + 1}</td>
        <td><strong>${escapeHtml(d.display_name)}</strong></td>
        <td class="mono small">${escapeHtml(d.serial)}</td>
        <td class="mono small">${d.model ? escapeHtml(d.model) : "—"}</td>
        <td class="mono small">${d.product ? escapeHtml(d.product) : "—"}</td>
        <td class="mono small">${d.device_codename ? escapeHtml(d.device_codename) : "—"}</td>
        <td class="mono small">${d.transport_id ? escapeHtml(d.transport_id) : "—"}</td>
        <td class="mono small">${d.usb_path ? escapeHtml(d.usb_path) : "—"}</td>
        <td>${d.device_type === "emulator" ? "Giả lập" : "Thật"}</td>
        <td class="mono small">${wi}</td>
        <td><span class="pill ${pillClass(d.ui_status)}">${pillLabel(d.ui_status)}</span></td>
        <td class="small">${note}</td>
      </tr>`;
    })
    .join("");

  restoreCheckboxState();

  tbody.querySelectorAll(".device-check").forEach((cb) => {
    cb.addEventListener("change", syncSelectAll);
  });
}

const checkedSerials = new Set();

function restoreCheckboxState() {
  document.querySelectorAll(".device-check").forEach((cb) => {
    if (checkedSerials.has(cb.dataset.serial)) cb.checked = true;
  });
  syncSelectAll();
}

function syncSelectAll() {
  const all = document.querySelectorAll(".device-check");
  const master = $("#select-all-devices");
  if (!all.length) {
    master.indeterminate = false;
    master.checked = false;
    return;
  }
  const n = Array.from(all).filter((c) => c.checked).length;
  master.checked = n === all.length;
  master.indeterminate = n > 0 && n < all.length;
  document.querySelectorAll(".device-check").forEach((cb) => {
    if (cb.checked) checkedSerials.add(cb.dataset.serial);
    else checkedSerials.delete(cb.dataset.serial);
  });
}

$("#select-all-devices")?.addEventListener("change", (e) => {
  const on = e.target.checked;
  document.querySelectorAll(".device-check").forEach((cb) => {
    cb.checked = on;
    if (on) checkedSerials.add(cb.dataset.serial);
    else checkedSerials.delete(cb.dataset.serial);
  });
});

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function escapeAttr(s) {
  return escapeHtml(s).replace(/'/g, "&#39;");
}

function setLivePlaceholder() {
  $("#live-log-pre").textContent =
    "Chọn nguồn log + thiết bị. Hệ thống sẽ tải log theo bộ lọc (không dùng tab) để phù hợp khi số lượng máy lớn.";
  $("#run-live-status").textContent = "Chờ";
}

function deviceDisplayLabel(d) {
  const title = (d.display_name || "").trim() || d.serial;
  return `${title} · ${d.serial}`;
}

function updateLogDeviceSelect(selectId, filterId) {
  const select = $(`#${selectId}`);
  const filterInput = $(`#${filterId}`);
  if (!select) return;
  const previous = select.value;
  const q = (filterInput?.value || "").trim().toLowerCase();
  const filtered = devicesCache.filter((d) => {
    if (!q) return true;
    const hay = `${d.serial} ${d.display_name || ""} ${d.model || ""}`.toLowerCase();
    return hay.includes(q);
  });
  if (!filtered.length) {
    select.innerHTML = `<option value="">(không có thiết bị khớp bộ lọc)</option>`;
    select.value = "";
    return;
  }
  select.innerHTML = filtered
    .map((d) => `<option value="${escapeAttr(d.serial)}">${escapeHtml(deviceDisplayLabel(d))}</option>`)
    .join("");
  if (filtered.some((d) => d.serial === previous)) {
    select.value = previous;
  } else {
    select.value = filtered[0].serial;
  }
}

function updateLiveSelectorsUiState() {
  const source = $("#live-log-source")?.value || "framework";
  const disableDevice = source !== "device";
  const deviceSelect = $("#live-log-device");
  const filter = $("#live-log-filter");
  if (deviceSelect) deviceSelect.disabled = disableDevice;
  if (filter) filter.disabled = disableDevice;
}

function updateArchiveSelectorsUiState() {
  const source = $("#archive-log-source")?.value || "framework";
  const disableDevice = source !== "device";
  const deviceSelect = $("#archive-log-device");
  const filter = $("#archive-log-filter");
  if (deviceSelect) deviceSelect.disabled = disableDevice;
  if (filter) filter.disabled = disableDevice;
}

function refreshLogSelectorsFromDevices() {
  updateLogDeviceSelect("live-log-device", "live-log-filter");
  updateLogDeviceSelect("archive-log-device", "archive-log-filter");
  updateLiveSelectorsUiState();
  updateArchiveSelectorsUiState();
}

async function loadLiveLogContent() {
  const pre = $("#live-log-pre");
  if (!pre) return;
  pre.textContent = "Đang tải…";
  try {
    const source = $("#live-log-source")?.value || "framework";
    if (source === "framework") {
      const d = await fetchJson("/api/logs/framework?tail=220");
      pre.textContent = d.content || "(Trống)";
    } else {
      const serial = $("#live-log-device")?.value || "";
      if (!serial) {
        pre.textContent = "(Chưa có thiết bị được chọn)";
        return;
      }
      const d = await fetchJson(`/api/logs/device/${encodeURIComponent(serial)}?tail=220`);
      pre.textContent = d.content || "(Trống)";
    }
  } catch (e) {
    pre.textContent = `Lỗi: ${e.message}`;
  }
}

function formatHistoryTime(ts) {
  if (ts == null) return "—";
  try {
    return new Date(ts * 1000).toLocaleString("vi-VN");
  } catch {
    return String(ts);
  }
}

function summarizeRunResults(run) {
  const results = run.results || [];
  if (!results.length) return run.error || "—";
  const ok = results.filter((r) => r.success).length;
  const bad = results.length - ok;
  return `${ok} OK · ${bad} lỗi · ${results.length} máy`;
}

async function loadHistory() {
  const tbody = $("#history-tbody");
  if (!tbody) return;
  tbody.innerHTML = `<tr><td colspan="4" class="muted center">Đang tải…</td></tr>`;
  try {
    const data = await fetchJson("/api/history?limit=100");
    const runs = data.runs || [];
    if (!runs.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="muted center">Chưa có lần chạy nào được ghi.</td></tr>`;
      return;
    }
    tbody.innerHTML = runs
      .map((run) => {
        const err = run.error ? escapeHtml(String(run.error).slice(0, 80)) : "";
        const extra = err ? `<div class="muted small">${err}</div>` : "";
        return `<tr>
          <td class="mono small">${escapeHtml(formatHistoryTime(run.ts))}</td>
          <td class="mono">${escapeHtml(run.script_name || "—")}</td>
          <td>${run.exit_code ?? "—"}</td>
          <td>${escapeHtml(summarizeRunResults(run))}${extra}</td>
        </tr>`;
      })
      .join("");
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="4" class="muted center">${escapeHtml(e.message)}</td></tr>`;
  }
}

function updateConcurrencyHint(st) {
  const el = $("#toolbar-concurrency-hint");
  if (!el || !st || !st.framework) return;
  const m = st.framework.max_parallel_workers;
  el.textContent =
    m === 0 || m == null ? "Song song: không giới hạn (tất cả máy cùng lúc)" : `Song song: tối đa ${m} worker`;
}

async function loadDevices() {
  try {
    const data = await fetchJson("/api/devices");
    devicesCache = data.devices || [];
    const runNow = !!data.run_in_progress;

    renderDeviceRows(devicesCache, runNow);
    renderSummary(data.summary);
    refreshLogSelectorsFromDevices();
    showError(data.error || "");

    const wasRunning = prevRunInProgress;
    prevRunInProgress = runNow;

    if (runNow) {
      $("#run-live-status").textContent = "Đang chạy · live";
      await loadLiveLogContent();
    } else {
      $("#run-live-status").textContent = "Rảnh";
      if (wasRunning) {
        await loadLiveLogContent();
      }
    }
  } catch (e) {
    showError(e.message);
  }
}

function fillScriptSelect(names) {
  const html =
    names.map((n) => `<option value="${escapeAttr(n)}">${escapeHtml(n)}</option>`).join("") ||
    `<option value="">(không có script)</option>`;
  $("#toolbar-script").innerHTML = html;
}

async function loadSettingsPayload() {
  return fetchJson("/api/settings");
}

async function loadScripts() {
  const data = await fetchJson("/api/scripts");
  const names = data.scripts || [];
  fillScriptSelect(names);
  return names;
}

async function applyDefaultScript(currentName) {
  const tb = $("#toolbar-script");
  if (currentName && Array.from(tb.options).some((o) => o.value === currentName)) {
    tb.value = currentName;
  }
}

function populateSettingsForm(st) {
  if (!st.framework) return;
  $("#set-script-name").value = st.framework.script_name || "";
  $("#set-max-parallel").value = String(st.framework.max_parallel_workers ?? 0);
  $("#set-worker-timeout").value = String(st.framework.worker_result_timeout_seconds ?? 120);
  $("#set-appium-port").value = String(st.appium?.appium_port_start ?? 4723);
  $("#set-system-port").value = String(st.appium?.system_port_start ?? 8200);
}

async function loadInsightsIntoJobsStrip() {
  try {
    const ins = await fetchJson("/api/insights?limit=40");
    const rate = ins.device_success_rate;
    $("#ins-jobs-rate").textContent = rate != null ? `${Math.round(rate * 100)}%` : "—";
    $("#ins-jobs-runs").textContent = String(ins.run_count ?? 0);
    const phases = ins.phase_counts || {};
    const keys = Object.keys(phases).slice(0, 4);
    $("#ins-jobs-phases").textContent = keys.length ? keys.map((k) => `${k}:${phases[k]}`).join(" · ") : "—";
  } catch {
    $("#ins-jobs-rate").textContent = "—";
    $("#ins-jobs-runs").textContent = "—";
    $("#ins-jobs-phases").textContent = "—";
  }
}

async function loadInsightsMonitor() {
  try {
    const ins = await fetchJson("/api/insights?limit=80");
    $("#ins-mon-runs").textContent = String(ins.run_count ?? 0);
    const rate = ins.device_success_rate;
    $("#ins-mon-rate").textContent = rate != null ? `${Math.round(rate * 100)}%` : "—";
    $("#ins-mon-exit").textContent = String(ins.failed_exit_count ?? 0);
  } catch {
    $("#ins-mon-runs").textContent = "—";
    $("#ins-mon-rate").textContent = "—";
    $("#ins-mon-exit").textContent = "—";
  }
}

function healthSeverityClass(sev) {
  if (sev === "error") return "sev-error";
  if (sev === "warning") return "sev-warning";
  return "";
}

function healthDotClass(c) {
  if (c.ok) return "ok";
  if (c.severity === "warning") return "warn";
  return "bad";
}

async function loadHealth() {
  const list = $("#health-check-list");
  if (!list) return;
  list.innerHTML = `<li class="muted">Đang kiểm tra…</li>`;
  try {
    const data = await fetchJson("/api/health");
    const checks = data.checks || [];
    if (!checks.length) {
      list.innerHTML = `<li class="muted">Không có dữ liệu.</li>`;
      return;
    }
    list.innerHTML = checks
      .map((c) => {
        const sev = healthSeverityClass(c.severity);
        const dot = healthDotClass(c);
        return `<li class="health-check-item ${sev}">
          <span class="health-dot ${dot}" aria-hidden="true"></span>
          <div>
            <p class="health-check-title">${escapeHtml(c.title)}</p>
            <p class="health-check-msg">${escapeHtml(c.message || "")}</p>
          </div>
        </li>`;
      })
      .join("");
  } catch (e) {
    list.innerHTML = `<li class="muted">${escapeHtml(e.message)}</li>`;
  }
}

async function runHealthAutofix() {
  const logEl = $("#health-actions-log");
  const removePause = $("#health-remove-pause")?.checked;
  logEl.classList.remove("hidden");
  logEl.textContent = "Đang vá…";
  try {
    const data = await fetchJson("/api/health/autofix", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ remove_pause_if_idle: !!removePause }),
    });
    const actions = data.actions || [];
    logEl.textContent = actions.length ? actions.map((a) => `• ${a}`).join("\n") : "(Không có thay đổi)";
    await loadHealth();
    await loadDevices();
    await loadRunStatus();
  } catch (e) {
    logEl.textContent = `Lỗi: ${e.message}`;
  }
}

async function loadRunStatus() {
  try {
    const s = await fetchJson("/api/run/status");
    const running = s.running;
    const paused = s.paused;
    let meta = "";
    if (running) {
      meta = paused ? "Đang chạy · đã bật tạm dừng spawn" : "Đang chạy worker…";
    } else if (s.results && s.results.length) {
      const ok = s.results.filter((r) => r.success).length;
      meta = `${ok}/${s.results.length} thành công`;
      if (s.exit_code && s.exit_code !== 0) meta += ` · exit ${s.exit_code}`;
    } else meta = s.error ? String(s.error).slice(0, 160) : "—";
    $("#sidebar-run-status").textContent = meta;
    updateRunControls(running, paused);
  } catch {
    /* ignore */
  }
}

function updateRunControls(running, paused) {
  const hasScript = $("#toolbar-script").value;
  const hasDevices = devicesCache.length > 0;
  const isPaused = !!paused;
  $("#btn-run-primary").disabled = running || !hasScript || !hasDevices;
  $("#btn-stop-run").disabled = !running;
  $("#btn-pause-run").disabled = !running || isPaused;
  $("#btn-resume-run").disabled = !isPaused;
}

async function loadArchiveLog() {
  const viewer = $("#log-viewer");
  viewer.textContent = "Đang tải…";
  try {
    const source = $("#archive-log-source")?.value || "framework";
    let path = "/api/logs/framework?tail=1200";
    if (source === "device") {
      const serial = $("#archive-log-device")?.value || "";
      if (!serial) {
        viewer.textContent = "(Chưa có thiết bị được chọn)";
        return;
      }
      path = `/api/logs/device/${encodeURIComponent(serial)}?tail=1200`;
    }
    const data = await fetchJson(path);
    viewer.textContent = data.content || "(Trống)";
  } catch (e) {
    viewer.textContent = `Lỗi: ${e.message}`;
  }
}

async function startRun() {
  const script_name = $("#toolbar-script").value;
  if (!script_name) {
    showError("Chọn loại tác vụ (script).");
    return;
  }
  const targetMode = document.querySelector('input[name="target"]:checked')?.value || "all";
  let device_serials;
  if (targetMode === "all") {
    device_serials = null;
  } else {
    device_serials = selectedSerials();
  }

  showError("");
  try {
    await fetchJson("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        script_name,
        device_serials,
      }),
    });
    $("#run-live-status").textContent = "Đang chạy · cập nhật live";
    await loadRunStatus();
    await loadDevices();
    await loadLiveLogContent();
    switchSection("devices");
  } catch (e) {
    showError(e.message);
  }
}

async function stopRun() {
  try {
    const r = await fetchJson("/api/run/stop", { method: "POST" });
    if (r && r.ok === false) showError(r.message || "Không dừng được.");
    await loadRunStatus();
    await loadDevices();
    await loadLiveLogContent();
  } catch (e) {
    showError(e.message);
  }
}

async function pauseRun() {
  try {
    await fetchJson("/api/run/pause", { method: "POST" });
    await loadRunStatus();
  } catch (e) {
    showError(e.message);
  }
}

async function resumeRun() {
  try {
    await fetchJson("/api/run/resume", { method: "POST" });
    await loadRunStatus();
  } catch (e) {
    showError(e.message);
  }
}

async function saveSettingsFromForm() {
  const status = $("#settings-save-status");
  status.textContent = "Đang lưu…";
  const body = {
    framework: {
      script_name: $("#set-script-name").value.trim(),
      max_parallel_workers: parseInt($("#set-max-parallel").value, 10) || 0,
      worker_result_timeout_seconds: parseInt($("#set-worker-timeout").value, 10) || 120,
    },
    appium: {
      appium_port_start: parseInt($("#set-appium-port").value, 10) || 4723,
      system_port_start: parseInt($("#set-system-port").value, 10) || 8200,
    },
  };
  try {
    const data = await fetchJson("/api/settings/update", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const st = data.settings || data;
    populateSettingsForm(st);
    updateConcurrencyHint(st);
    await applyDefaultScript(st.script_name);
    status.textContent = "Đã lưu.";
  } catch (e) {
    status.textContent = `Lỗi: ${e.message}`;
  }
}

function switchSection(section) {
  activeSection = section;
  document.querySelectorAll("#sidebar-nav .nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.section === section);
  });
  document.querySelectorAll("[data-section-panel]").forEach((p) => {
    p.classList.toggle("hidden", p.dataset.sectionPanel !== section);
    p.classList.toggle("section-active", p.dataset.sectionPanel === section);
  });
  if (section === "monitor") {
    loadHistory();
    loadArchiveLog();
    loadInsightsMonitor();
  }
  if (section === "jobs") {
    loadInsightsIntoJobsStrip();
  }
  if (section === "health") {
    loadHealth();
  }
  if (section === "settings") {
    loadSettingsPayload().then((st) => populateSettingsForm(st));
  }
}

function initNav() {
  document.querySelectorAll("#sidebar-nav .nav-item").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchSection(btn.dataset.section);
    });
  });
}

let pollTick = 0;

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    pollTick += 1;
    await loadRunStatus();
    await loadDevices();
    if (activeSection === "monitor" && pollTick % 5 === 0) {
      await loadInsightsMonitor();
    }
  }, 1000);
}

$("#btn-refresh")?.addEventListener("click", async () => {
  showError("");
  try {
    const st = await loadSettingsPayload();
    await loadScripts();
    await applyDefaultScript(st.script_name);
    updateConcurrencyHint(st);
    await loadDevices();
    await loadRunStatus();
    if (activeSection === "monitor") {
      await loadHistory();
      await loadArchiveLog();
      await loadInsightsMonitor();
    }
    if (activeSection === "jobs") await loadInsightsIntoJobsStrip();
    if (activeSection === "health") await loadHealth();
    if (activeSection === "settings") populateSettingsForm(st);
    if (!prevRunInProgress) {
      setLivePlaceholder();
    }
  } catch (e) {
    showError(e.message || String(e));
  }
});

$("#btn-run-primary")?.addEventListener("click", startRun);
$("#btn-stop-run")?.addEventListener("click", stopRun);
$("#btn-pause-run")?.addEventListener("click", pauseRun);
$("#btn-resume-run")?.addEventListener("click", resumeRun);
$("#btn-log-refresh")?.addEventListener("click", loadArchiveLog);
$("#btn-monitor-refresh")?.addEventListener("click", async () => {
  await loadHistory();
  await loadArchiveLog();
  await loadInsightsMonitor();
});
$("#btn-jobs-insights-refresh")?.addEventListener("click", loadInsightsIntoJobsStrip);
$("#btn-health-refresh")?.addEventListener("click", loadHealth);
$("#btn-health-autofix")?.addEventListener("click", runHealthAutofix);
$("#btn-settings-save")?.addEventListener("click", saveSettingsFromForm);
$("#live-log-source")?.addEventListener("change", async () => {
  updateLiveSelectorsUiState();
  await loadLiveLogContent();
});
$("#live-log-filter")?.addEventListener("input", () => {
  updateLogDeviceSelect("live-log-device", "live-log-filter");
});
$("#live-log-device")?.addEventListener("change", loadLiveLogContent);
$("#archive-log-source")?.addEventListener("change", async () => {
  updateArchiveSelectorsUiState();
  await loadArchiveLog();
});
$("#archive-log-filter")?.addEventListener("input", () => {
  updateLogDeviceSelect("archive-log-device", "archive-log-filter");
});
$("#archive-log-device")?.addEventListener("change", loadArchiveLog);

(async function init() {
  initNav();
  setLivePlaceholder();
  try {
    const st = await loadSettingsPayload();
    await loadScripts();
    await applyDefaultScript(st.script_name);
    updateConcurrencyHint(st);
    populateSettingsForm(st);
    await loadDevices();
    await loadRunStatus();
    await loadArchiveLog();
    await loadHealth();
    startPolling();
  } catch (e) {
    showError(e.message || String(e));
  }
})();
