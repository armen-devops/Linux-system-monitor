from __future__ import annotations

import os, secrets, socket, time, psutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
INDEX_FILE = BASE_DIR / "templates" / "index.html"

APP_NAME = "Linux System Monitor"
API_TOKEN = os.getenv("MONITOR_API_TOKEN", "").strip()
HOST = os.getenv("MONITOR_HOST", "127.0.0.1")
PORT = int(os.getenv("MONITOR_PORT", "8000"))
SAMPLE_INTERVAL = max(1, int(os.getenv("MONITOR_SAMPLE_INTERVAL", "2")))

app = FastAPI(title=APP_NAME, version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

psutil.cpu_percent(interval=None)
for cpu in psutil.cpu_percent(interval=None, percpu=True):
    pass


def require_token(authorization: str | None = Header(default=None)) -> None:
    """Optional shared-token protection. No token means local-only open access."""
    if not API_TOKEN:
        return
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, API_TOKEN):
        raise HTTPException(status_code=401, detail="Missing or invalid bearer token")


def safe_percent(value: float | None) -> float | None:
    return round(float(value), 1) if value is not None else None


def get_temperatures() -> list[dict[str, Any]]:
    readings: list[dict[str, Any]] = []
    try:
        sensors = psutil.sensors_temperatures(fahrenheit=False)
        for chip, entries in sensors.items():
            for entry in entries:
                if entry.current is not None:
                    readings.append({
                        "sensor": entry.label or chip,
                        "current_c": round(entry.current, 1),
                        "high_c": safe_percent(entry.high),
                        "critical_c": safe_percent(entry.critical),
                    })
    except (AttributeError, OSError):
        pass
    return readings


def get_disk_partitions() -> list[dict[str, Any]]:
    result = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        result.append({
            "device": part.device,
            "mountpoint": part.mountpoint,
            "filesystem": part.fstype,
            "total": usage.total,
            "used": usage.used,
            "free": usage.free,
            "percent": usage.percent,
        })
    return result


def get_network() -> dict[str, Any]:
    counters = psutil.net_io_counters()
    return {
        "bytes_sent": counters.bytes_sent,
        "bytes_recv": counters.bytes_recv,
        "packets_sent": counters.packets_sent,
        "packets_recv": counters.packets_recv,
        "errors_in": counters.errin,
        "errors_out": counters.errout,
        "drops_in": counters.dropin,
        "drops_out": counters.dropout,
    }


def collect_metrics() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    swap = psutil.swap_memory()
    boot_time = psutil.boot_time()
    load = os.getloadavg() if hasattr(os, "getloadavg") else None
    cpu_freq = psutil.cpu_freq()
    net = get_network()

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "hostname": socket.gethostname(),
        "platform": os.uname().release,
        "uptime_seconds": max(0, int(time.time() - boot_time)),
        "cpu": {
            "usage_percent": psutil.cpu_percent(interval=None),
            "per_cpu_percent": psutil.cpu_percent(interval=None, percpu=True),
            "physical_cores": psutil.cpu_count(logical=False),
            "logical_cores": psutil.cpu_count(logical=True),
            "frequency_mhz": round(cpu_freq.current, 0) if cpu_freq else None,
            "load_average": [round(x, 2) for x in load] if load else None,
        },
        "memory": {
            "total": vm.total, "available": vm.available, "used": vm.used,
            "free": vm.free, "percent": vm.percent,
            "swap_total": swap.total, "swap_used": swap.used,
            "swap_free": swap.free, "swap_percent": swap.percent,
        },
        "disks": get_disk_partitions(),
        "network": net,
        "temperatures": get_temperatures(),
    }


@app.middleware("http")
async def protect_api(request: Request, call_next):
    if request.url.path.startswith("/api/") and API_TOKEN:
        auth = request.headers.get("authorization", "")
        scheme, _, supplied = auth.partition(" ")
        if scheme.lower() != "bearer" or not secrets.compare_digest(supplied, API_TOKEN):
            return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    return await call_next(request)


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(INDEX_FILE)


@app.get("/api/metrics")
def metrics(_: None = Depends(require_token)):
    return collect_metrics()


@app.get("/api/processes")
def processes(
    limit: int = 25,
    sort: str = "cpu",
    _: None = Depends(require_token),
):
    limit = min(max(limit, 1), 100)
    if sort not in {"cpu", "memory"}:
        raise HTTPException(status_code=400, detail="sort must be cpu or memory")

    rows = []
    for proc in psutil.process_iter(
        attrs=["pid", "name", "username", "status", "memory_percent", "cpu_percent"],
        ad_value=None,
    ):
        try:
            info = proc.info
            rows.append({
                "pid": info["pid"],
                "name": info["name"] or "—",
                "user": info["username"] or "—",
                "status": info["status"] or "unknown",
                "cpu_percent": round(info["cpu_percent"] or 0.0, 1),
                "memory_percent": round(info["memory_percent"] or 0.0, 2),
            })
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    key = "cpu_percent" if sort == "cpu" else "memory_percent"
    rows.sort(key=lambda row: row[key], reverse=True)
    return {"sort": sort, "processes": rows[:limit]}


@app.get("/api/health")
def health():
    return {"status": "ok", "time": datetime.now(timezone.utc).isoformat()}


@app.get("/api/config")
def config():
    return {"auth_required": bool(API_TOKEN), "sample_interval": SAMPLE_INTERVAL}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=HOST, port=PORT, reload=False)
