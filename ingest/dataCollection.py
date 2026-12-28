#!/usr/bin/env python3
# Collect server health metrics
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import shutil

INTERVAL_MINUTES = 15
TimeZone = ZoneInfo("America/Phoenix")

def floor_to_interval(minutes = INTERVAL_MINUTES):
    currTime = datetime.now(TimeZone)
    boundaryMinute = currTime.minute - currTime.minute % 15
    return currTime.replace(minute = boundaryMinute, second = 0, microsecond = 0)
    
# reads off 4 vals of the Pi, CPU temp, uptime, load time, and memory available
def collect_host():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        cpuTemp = int(f.read()) / 1000.0
    with open("/proc/uptime") as f:
        secSinceBoot = float(f.read().split()[0])
    loadAvg = os.getloadavg()[0]
    with  open("/proc/meminfo") as f:
        memAvailable = None
        for line in f:
            if line.startswith("MemAvailable:"):
                memAvailable = int(line.split()[1]) * 1024
                break
        
    return {"cpu_temp_c": cpuTemp,
            "uptime_seconds": secSinceBoot,
            "load_1min": loadAvg,
            "mem_available_bytes": memAvailable
            }

# Disk size report
MOUNTS = ["/", "/srv/data"]
def collect_disk_usage():
    rows = []
    for mount in MOUNTS:
        if not os.path.ismount(mount):
            continue
        diskUsage = shutil.disk_usage(mount)
        rows.append({"mount_point": mount,
                     "total_bytes": diskUsage.total,
                     "used_bytes": diskUsage.used,
                     "free_bytes": diskUsage.free
                    })
    return rows

if __name__ == "__main__":
    print(floor_to_interval())
    print(collect_host())
    print(collect_disk_usage())