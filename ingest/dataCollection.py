#!/usr/bin/env python3
# Collect server health metrics
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import shutil
import json
import subprocess
import logging
import argparse
import sys
from pathlib import Path

# Constants
INTERVAL_MINUTES = 15
TIMEZONE = ZoneInfo("America/Phoenix")
MOUNTS = ["/", "/srv/data"]
DRIVE_DEVICE = "/dev/sda"
SMARTCTL_CMD = ["sudo", "-n", "/usr/sbin/smartctl", "-d", "sat", "-n", "standby",
                "-j", "-a", DRIVE_DEVICE]
log = logging.getLogger("collector")
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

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
            "load_1m": loadAvg,
            "mem_available_bytes": memAvailable
            }

# Disk size report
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

def is_standby(data, code):
    if not data or not (code & 2):
        return False
    messages = data["smartctl"].get("messages", [])
    for m in messages:
        if "STANDBY" in m["string"].upper():
            return True
    return False
    
def collect_drive():
    for attempt in (1, 2):
        try:
            data, code = run_smartctl()
        except (subprocess.TimeoutExpired, OSError) as exc:
            log.warning("smartctl attempt %d failed: %s", attempt, exc)
            continue
        if data and "ata_smart_attributes" in data:
            return parse_smart(data)
        elif is_standby(data, code):
            return {"state": "standby"}
        else:
            log.warning("smartctl attempt %d gave no SMART data (exit code %d)", attempt, code)
    return {"state": "error"}

# adds smartctl reader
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
def load_settings(path = ENV_FILE):
    settings = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            settings[key] = value
    return settings

def connect():
    import psycopg  # for virtual environment
    s = load_settings()
    return psycopg.connect(host=s["DB_HOST"], dbname=s["DB_NAME"],
                           user=s["DB_USER"], password=s["DB_PASSWORD"],
                           connect_timeout=10)
# INSERT INTO raw.host_metrics
def insert_host(conn, collected_at, host):
    conn.execute(
        """INSERT INTO raw.host_metrics
               (collected_at, cpu_temp_c, uptime_seconds, load_1m, mem_available_bytes)
           VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT DO NOTHING""",
         (collected_at, host["cpu_temp_c"], host["uptime_seconds"],
         host["load_1m"], host["mem_available_bytes"]))

# INSERT INTO raw.disk_usage
def insert_disk_usage(conn, collected_at, rows):
    for row in rows:
        conn.execute(
            """INSERT INTO raw.disk_usage
                   (collected_at, mount_point, total_bytes, used_bytes, free_bytes)
               VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT DO NOTHING""",
             (collected_at, row["mount_point"], row["total_bytes"],
             row["used_bytes"], row["free_bytes"]))

# save one reading
def store_reading(reading):
    collected_at = datetime.fromisoformat(reading["collected_at"])
    with connect() as conn:  # commits on success, rolls back on error, then closes
        if reading.get("host"):
            insert_host(conn, collected_at, reading["host"])
        if reading.get("disk_usage"):
            insert_disk_usage(conn, collected_at, reading["disk_usage"])

# to combine all readings into one 
def main():
    parser = argparse.ArgumentParser(description="Collect server health metrics.")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the reading as JSON instead of storing it")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    reading = {"collected_at": floor_to_interval().isoformat()}
    collectors = (("drive", collect_drive),
                  ("host", collect_host),
                  ("disk_usage", collect_disk_usage))
    for name, func in collectors:
        try:
            reading[name] = func()
        except Exception:
            log.exception("collecting %s failed", name)
            reading[name] = None

    if args.dry_run:
        print(json.dumps(reading, indent=2))
        return 0
    try:
        store_reading(reading)
    except Exception:
        log.exception("storing the reading failed")
        return 1
    log.info("stored reading for %s", reading["collected_at"])
    return 0

if __name__ == "__main__":
    sys.exit(main())
    
