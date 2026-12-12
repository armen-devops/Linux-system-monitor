# System Monitor (cross-platform)

A web dashboard for host telemetry on **Linux, Windows, and macOS**. It uses FastAPI for the HTTP API, psutil for operating-system metrics, and a lightweight browser dashboard with Chart.js.

![Full dashboard](screenshots/shot1_dashboard_full.png)

## Screenshots

### Full dashboard

The complete monitoring view: live metric cards (CPU, memory, disk, uptime), network throughput, thermal sensors, and the top-processes table.

![Full dashboard](screenshots/shot1_dashboard_full.png)

### Metric cards

CPU utilization, memory usage, root disk summary, and system uptime with live meters and 30-point Chart.js history sparklines.

![Metric cards](screenshots/shot2_metric_cards.png)

### Top processes

Processes currently visible to the user, sortable by CPU or memory.

![Top processes](screenshots/shot3_processes.png)

> Note: the screenshots were captured with mock telemetry data (`hostname: prod-web-01`) rendered from the actual dashboard UI.

## Features

- CPU utilization, per-logical-CPU values, core counts, frequency, and load averages
- RAM and swap utilization
- Mounted filesystem usage
- Network byte/packet counters since boot
- Uptime and hardware temperature sensors (when exposed by the host; often unavailable on Windows, macOS, and VMs)
- Top processes sorted by CPU or memory
- Responsive dashboard with 30-point CPU/RAM history
- Optional bearer-token protection for API endpoints
- No shell execution and no process-control endpoints

## Requirements

- Linux (Ubuntu 22.04/24.04 and other modern distributions), Windows 10/11, or macOS
- Python 3.10+
- A browser
- Internet access on first page load for Chart.js CDN, or replace the CDN with a locally hosted Chart.js file

## Install on Linux (Ubuntu)

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip
mkdir -p ~/projects
cd ~/projects
# Extract linux-system-monitor.zip here, then:
cd linux-system-monitor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python app.py
```

Open http://127.0.0.1:8000 in your browser.

Stop with Ctrl+C. The app runs as your normal user; do not run it with sudo. Some process details may be hidden by Linux permissions, which is intentional.

## Configuration

The application reads environment variables:

| Variable | Default | Meaning |
|---|---|---|
| `MONITOR_HOST` | `127.0.0.1` | Bind address. Localhost is safest for a single-user machine. |
| `MONITOR_PORT` | `8000` | HTTP port |
| `MONITOR_SAMPLE_INTERVAL` | `2` | Advertised polling interval used by the UI configuration |
| `MONITOR_API_TOKEN` | empty | Optional bearer token for `/api/*` endpoints |

Edit `.env`, then load it before running:

```bash
set -a
source .env
set +a
python app.py
```

For a token, generate one with:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(32))'
```

Put the result in `.env` as `MONITOR_API_TOKEN=...`. Restart the server. In the dashboard, click **API token** and paste the same value. The token is stored in that browser's local storage. Avoid using this setup on a shared/public computer.

## Install on Windows

```powershell
# PowerShell
cd $HOME\projects\linux-system-monitor
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Open http://127.0.0.1:8000 in your browser. Stop with `Ctrl+C`.

If script execution is blocked, run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Install on macOS

```bash
cd ~/projects/linux-system-monitor
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
python app.py
```

## Run with Uvicorn directly

```bash
source .venv/bin/activate
set -a && source .env && set +a
uvicorn app:app --host "$MONITOR_HOST" --port "$MONITOR_PORT"
```

## Run as a background service

### Linux (systemd)

1. Copy the project to `/opt/linux-system-monitor`.
2. Create a dedicated unprivileged user or use an existing account that can read the metrics you need.
3. Edit `monitor.service`: replace `YOUR_LINUX_USERNAME` and check the paths.
4. Install and start:

```bash
sudo cp monitor.service /etc/systemd/system/linux-system-monitor.service
sudo systemctl daemon-reload
sudo systemctl enable --now linux-system-monitor
sudo systemctl status linux-system-monitor
journalctl -u linux-system-monitor -f
```

The service template includes systemd hardening. Review it for your environment before enabling. Do not run as root just to reveal every process detail.

### Windows (Task Scheduler)

```powershell
schtasks /create /tn "SystemMonitor" /tr "C:\path\to\.venv\Scripts\python.exe C:\path\to\app.py" /sc onlogon /rl limited
schtasks /run /tn "SystemMonitor"
```

### macOS (launchd)

Create `~/Library/LaunchAgents/com.user.systemmonitor.plist` pointing at `app.py`, then:

```bash
launchctl load ~/Library/LaunchAgents/com.user.systemmonitor.plist
```

## API examples

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/metrics
curl 'http://127.0.0.1:8000/api/processes?limit=10&sort=memory'
```

With authentication:

```bash
curl -H "Authorization: Bearer YOUR_TOKEN" http://127.0.0.1:8000/api/metrics
```

Interactive OpenAPI documentation is available at http://127.0.0.1:8000/docs.

## Project layout

```text
linux-system-monitor/  (works the same on Linux, Windows, and macOS)
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── monitor.service
├── README.md
├── screenshots/
│   ├── shot1_dashboard_full.png
│   ├── shot2_metric_cards.png
│   └── shot3_processes.png
├── templates/
│   └── index.html
└── static/
    ├── app.js
    └── style.css
```

## Architecture

1. The browser requests `/api/metrics` and `/api/processes` every two seconds.
2. FastAPI calls psutil to read kernel-exposed counters and system information.
3. The API returns JSON. The dashboard formats bytes, uptime, temperatures, and process rows.
4. Chart.js keeps the latest 30 CPU and memory samples in browser memory. History resets when the page is reloaded.

## Important implementation notes

- `psutil.cpu_percent(interval=None)` is non-blocking and reports the change since the previous call. The first reading may be inaccurate.
- Network values are cumulative since boot, not instantaneous throughput. To calculate bytes/sec, compare two consecutive readings and divide the difference by elapsed seconds.
- Disk usage is reported per mounted partition. Virtual and inaccessible mounts can be skipped.
- Temperature sensors are hardware- and driver-dependent. VMs often expose none.
- Process CPU percentages can exceed 100% on multi-core systems depending on platform semantics.
- OS identification uses `platform.system()`/`platform.release()` (not `os.uname()`, which is Unix-only). The hostline shows the real OS name: `Linux …`, `Windows …`, or `Darwin …`.
- Load average uses `os.getloadavg()` with a `psutil.getloadavg()` fallback; on platforms where neither exists (older Windows), the UI shows "Unavailable".
- Temperature sensors use `psutil.sensors_temperatures()`, which exists only on Linux; the API returns an empty list elsewhere and the UI explains that this is expected on VMs.
- The optional API token protects API endpoints, not the static HTML/CSS/JS. Use localhost or put the app behind a properly configured HTTPS reverse proxy if remote access is required.
- Do not expose this development server directly to the public internet. For remote access, use a VPN or SSH tunnel, TLS, firewall restrictions, and a stronger authentication layer.

## Troubleshooting

**`No module named fastapi`**: activate `.venv` and run `pip install -r requirements.txt`.

**Windows: hostline shows "Unavailable" for CPU load**: expected on older Windows where load average is not exposed by the OS.

**Port 8000 is busy**: set `MONITOR_PORT=8010` in `.env` or run Uvicorn with `--port 8010`.

**No temperatures shown**: expected on many virtual machines and some hardware. Check `sensors` from the `lm-sensors` package if your hardware supports it.

**Some processes show incomplete data**: run as your normal user first. Linux/macOS permissions restrict visibility of other users' process details; on Windows, some system processes are protected. Avoid running the whole web app with elevated privileges.

**Charts do not render**: check browser connectivity to the Chart.js CDN. For offline use, download Chart.js from its official distribution and serve it locally from `static/`.

## Development checks

```bash
source .venv/bin/activate
python -m compileall app.py
curl -s http://127.0.0.1:8000/api/health
```
