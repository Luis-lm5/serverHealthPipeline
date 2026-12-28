#!/usr/bin/env python3
# Collect server health metrics
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import shutil
import json
import subprocess

INTERVAL_MINUTES = 15
TIMEZONE = ZoneInfo("America/Phoenix")

def floor_to_interval(minutes = INTERVAL_MINUTES):
    currTime = datetime.now(TIMEZONE)
    boundaryMinute = currTime.minute - currTime.minute % minutes
    return currTime.replace(minute = boundaryMinute, second = 0, microsecond = 0)
    
# reads off 4 vals of the Pi, CPU temp, uptime, load average, and memory available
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
# 
DRIVE_DEVICE = "/dev/sda"
SMARTCTL_CMD = ["sudo", "-n", "/usr/sbin/smartctl", "-d", "sat", "-n", "standby",
                "-j", "-a", DRIVE_DEVICE]
def run_smartctl():
    result = subprocess.run(SMARTCTL_CMD, capture_output = True, text = True, timeout=60)
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        data = None
    return data, result.returncode

def parse_smart(data):
    attributes = []
    for a in data["ata_smart_attributes"]["table"]:
        attributes.append({
            "attribute_id": a["id"],
            "attribute_name": a["name"],
            "value": a["value"],
            "worst": a["worst"],
            "threshold": a["thresh"],
            "raw_value": a["raw"]["value"],
            "raw_text": a["raw"]["string"]
        })
    return {
        "state": "active",
        "model": data["model_name"],
        "serial_number": data["serial_number"],
        "capacity_bytes": data["user_capacity"]["bytes"],
        "smart_passed": data["smart_status"]["passed"],
        "temperature_c": data["temperature"]["current"],
        "power_on_hours": data["power_on_time"]["hours"],
        "attributes": attributes
    }
if __name__ == "__main__":
    print(floor_to_interval())
    print(collect_host())
    print(collect_disk_usage())
    
    data, code = run_smartctl()
    print("exit code:", code)
    if data:
        drive = parse_smart(data)
        print(drive["temperature_c"], drive["smart_passed"], len(drive["attributes"]))