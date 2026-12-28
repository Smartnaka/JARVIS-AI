"""Real-time CPU, RAM, disk, network, battery, and top-process monitoring via psutil."""

from __future__ import annotations

import platform
import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SystemSnapshot:
    cpu_percent: float = 0.0
    ram_percent: float = 0.0
    ram_used_gb: float = 0.0
    ram_total_gb: float = 0.0
    disk_percent: float = 0.0
    disk_used_gb: float = 0.0
    disk_total_gb: float = 0.0
    battery_percent: float | None = None
    battery_plugged: bool | None = None
    uptime_hours: float = 0.0
    hostname: str = ""
    os_label: str = ""
    top_processes: list[dict[str, Any]] = field(default_factory=list)
    available: bool = True
    error: str = ""


class SystemMonitor:
    """Collects live local system metrics without external services."""

    def __init__(self) -> None:
        self._disk_path = "C:\\" if platform.system() == "Windows" else "/"

    def snapshot(self, include_processes: bool = True, process_limit: int = 8) -> SystemSnapshot:
        try:
            import psutil  # type: ignore
        except ImportError:
            return SystemSnapshot(
                available=False,
                hostname=platform.node(),
                os_label=f"{platform.system()} {platform.release()}",
                error="psutil is not installed (pip install psutil).",
            )

        try:
            cpu = float(psutil.cpu_percent(interval=None))
            vm = psutil.virtual_memory()
            disk = psutil.disk_usage(self._disk_path)
            boot = psutil.boot_time()
            uptime_hours = max(0.0, (time.time() - boot) / 3600.0)

            batt_pct: float | None = None
            batt_plugged: bool | None = None
            try:
                battery = psutil.sensors_battery()
                if battery is not None:
                    batt_pct = float(battery.percent)
                    batt_plugged = bool(battery.power_plugged)
            except Exception:
                pass

            procs: list[dict[str, Any]] = []
            if include_processes:
                for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
                    try:
                        info = proc.info
                        procs.append(
                            {
                                "pid": int(info.get("pid") or 0),
                                "name": str(info.get("name") or ""),
                                "cpu": float(info.get("cpu_percent") or 0.0),
                                "mem": float(info.get("memory_percent") or 0.0),
                            }
                        )
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        continue
                procs.sort(key=lambda p: (p["mem"], p["cpu"]), reverse=True)
                procs = procs[:process_limit]

            return SystemSnapshot(
                cpu_percent=cpu,
                ram_percent=float(vm.percent),
                ram_used_gb=vm.used / (1024**3),
                ram_total_gb=vm.total / (1024**3),
                disk_percent=float(disk.percent),
                disk_used_gb=disk.used / (1024**3),
                disk_total_gb=disk.total / (1024**3),
                battery_percent=batt_pct,
                battery_plugged=batt_plugged,
                uptime_hours=uptime_hours,
                hostname=platform.node(),
                os_label=f"{platform.system()} {platform.release()}",
                top_processes=procs,
                available=True,
            )
        except Exception as exc:
            return SystemSnapshot(
                available=False,
                hostname=platform.node(),
                os_label=f"{platform.system()} {platform.release()}",
                error=str(exc),
            )
