const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("linuxMonitorToken") || "";
let cpuChart, memChart;
const history = { labels: [], cpu: [], memory: [] };
const MAX_POINTS = 30;

function authHeaders() {
  return token ? { Authorization: `Bearer ${token}` } : {};
}
async function api(path) {
  const response = await fetch(path, { headers: authHeaders(), cache: "no-store" });
  if (response.status === 401) {
    $("connection").textContent = "Authentication required";
    throw new Error("Authentication required. Set the API token using the API token button.");
  }
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}
function bytes(value) {
  if (value === null || value === undefined) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let n = value, i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
}
function duration(seconds) {
  const d = Math.floor(seconds / 86400), h = Math.floor(seconds % 86400 / 3600);
  const m = Math.floor(seconds % 3600 / 60);
  return `${d}d ${h}h ${m}m`;
}
function setMeter(id, value) {
  $(id).style.width = `${Math.min(100, Math.max(0, value || 0))}%`;
}
function makeChart(canvasId, label, color) {
  const ctx = $(canvasId).getContext("2d");
  return new Chart(ctx, {
    type: "line",
    data: { labels: [], datasets: [{ label, data: [], borderColor: color,
      backgroundColor: color + "22", fill: true, tension: .35, pointRadius: 0, borderWidth: 2 }] },
    options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } },
      scales: { x: { display: false }, y: { display: false, min: 0, max: 100 } },
      animation: false }
  });
}
function updateChart(chart, values, labels) {
  chart.data.labels = labels;
  chart.data.datasets[0].data = values;
  chart.update("none");
}
async function loadMetrics() {
  const m = await api("/api/metrics");
  $("hostline").textContent = `${m.hostname} · Linux ${m.platform}`;
  $("cpuValue").textContent = m.cpu.usage_percent.toFixed(1);
  $("cpuMeta").textContent = `${m.cpu.physical_cores ?? "?"} physical / ${m.cpu.logical_cores ?? "?"} logical cores${m.cpu.frequency_mhz ? ` · ${m.cpu.frequency_mhz} MHz` : ""}`;
  setMeter("cpuBar", m.cpu.usage_percent);
  $("memValue").textContent = m.memory.percent.toFixed(1);
  $("memMeta").textContent = `${bytes(m.memory.used)} used of ${bytes(m.memory.total)} · ${bytes(m.memory.available)} available`;
  setMeter("memBar", m.memory.percent);
  const root = m.disks.find(d => d.mountpoint === "/") || m.disks[0];
  if (root) {
    $("diskValue").textContent = root.percent.toFixed(1);
    $("diskMeta").textContent = `${root.mountpoint}: ${bytes(root.used)} used of ${bytes(root.total)}`;
    setMeter("diskBar", root.percent);
  }
  $("swapMeta").textContent = `${bytes(m.memory.swap_used)} / ${bytes(m.memory.swap_total)}`;
  $("uptimeValue").textContent = duration(m.uptime_seconds);
  $("loadMeta").textContent = m.cpu.load_average ? m.cpu.load_average.join(" / ") : "Unavailable";
  $("netIn").textContent = bytes(m.network.bytes_recv);
  $("netOut").textContent = bytes(m.network.bytes_sent);
  $("packets").textContent = `${m.network.packets_recv.toLocaleString()} / ${m.network.packets_sent.toLocaleString()}`;
  $("temperatures").innerHTML = m.temperatures.length
    ? m.temperatures.map(t => `<div class="temp-chip"><span class="muted">${escapeHtml(t.sensor)}</span><strong>${t.current_c} °C</strong></div>`).join("")
    : '<span class="muted">No readable temperature sensors detected. This is common in virtual machines.</span>';
  const now = new Date();
  history.labels.push(now.toLocaleTimeString());
  history.cpu.push(m.cpu.usage_percent);
  history.memory.push(m.memory.percent);
  if (history.labels.length > MAX_POINTS) {
    history.labels.shift(); history.cpu.shift(); history.memory.shift();
  }
  updateChart(cpuChart, history.cpu, history.labels);
  updateChart(memChart, history.memory, history.labels);
  $("updatedAt").textContent = `Last updated ${now.toLocaleTimeString()}`;
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
}
async function loadProcesses() {
  const sort = $("sortSelect").value;
  const result = await api(`/api/processes?limit=25&sort=${sort}`);
  $("processRows").innerHTML = result.processes.map(p => `<tr>
    <td>${p.pid}</td><td>${escapeHtml(p.name)}</td><td>${escapeHtml(p.user)}</td>
    <td>${escapeHtml(p.status)}</td><td>${p.cpu_percent.toFixed(1)}%</td>
    <td>${p.memory_percent.toFixed(2)}%</td></tr>`).join("") ||
    '<tr><td colspan="6" class="muted">No process information available.</td></tr>';
}
async function refresh() {
  try {
    await Promise.all([loadMetrics(), loadProcesses()]);
    $("connection").textContent = "Live · polling";
  } catch (error) {
    $("connection").textContent = "Connection issue";
    console.error(error);
  }
}
$("tokenButton").addEventListener("click", () => {
  const value = prompt("Enter MONITOR_API_TOKEN (leave empty if authentication is disabled):", token);
  if (value === null) return;
  token = value.trim();
  if (token) localStorage.setItem("linuxMonitorToken", token);
  else localStorage.removeItem("linuxMonitorToken");
  refresh();
});
$("refreshButton").addEventListener("click", refresh);
$("sortSelect").addEventListener("change", loadProcesses);
cpuChart = makeChart("cpuChart", "CPU", "#55d6d0");
memChart = makeChart("memChart", "Memory", "#7da7ff");
refresh();
setInterval(refresh, 2000);
