# Design: Server Health Data Pipeline

Status: design complete

## Goal
Collect status and capacity metrics from a Raspberry Pi 4 home server, store them in PostgreSQL, model them with dbt, and visualize them in Grafana.

## Source metrics
- Drive (SMART via smartctl -d sat -j -n standby): overall pass/fail, temperature, and every SMART attribute (id, name, value, worst, threshold, raw value)
- Host: CPU temperature, uptime, 1-minute load, available memory
- Disk usage: total, used, free bytes for / (microSD) and /srv/data (HDD) 

## Collection
- Interval: every 10 minutes 
- Timestamps: stored as UTC timestamptz, rounded to the 15 minute 
- If the drive is asleep (standby), a row is recorded as state = 'standby' with no measurements
- Failures are logged; a failed smartctl call is retried once
- Loads are idempotent: INSERT ... ON CONFLICT DO NOTHING on unique keys meaning avoides duplicate rows

## Database layers
raw (written by the collector, kept 90 days)
- raw.drives: drive_id (PK), model, serial_number, capacity_bytes, first_seen_at
- raw.drive_readings: reading_id (PK), drive_id (FK), collected_at, state
  (active/standby/error), smart_passed, temperature_c, power_on_hours,
  ingested_at; unique (drive_id, collected_at)
- raw.smart_attributes: reading_id (FK), attribute_id, attribute_name, value,
  worst, threshold, raw_value, raw_text; PK (reading_id, attribute_id)
- raw.host_metrics: collected_at (PK), cpu_temp_c, uptime_seconds, load_1m,
  mem_available_bytes, ingested_at
- raw.disk_usage: collected_at, mount_point, total_bytes, used_bytes,
  free_bytes, ingested_at; PK (collected_at, mount_point)


staging (dbt views): stg_host_metrics, stg_disk_usage, stg_drive_readings,
stg_smart_attributes_pivoted

marts (dbt incremental tables, kept indefinitely)
- daily_system_summary: min/avg/max CPU temp, max uptime, reading count
- daily_disk_summary: min free bytes, percent used, daily growth4
- daily_drive_health: max temperature, max reallocated and pending sectors, latest power-on hours, any failed check, standby share
- anomaly_flags: z-score against a 14-day rolling average for CPU temp, drive temp, and daily growth

## Retention
Raw rows older than 90 days are deleted by a scheduled job that runs after the daily dbt run. Marts are incremental and are never fully refreshed.

## Indexes
Unique keys above, plus an index on collected_at for time-range queries on the larger raw tables.

## Tests on dbt (data build tool)
not_null and unique on keys, accepted_values on state, value-range checks (temperature).

## Dashboards (Grafana)
1. Drive and CPU temperature over time
2. Free space 
3. SMART health 
4. Uptime and availability 

## Database roles
- collector: insert into raw
- dbt_user: read raw, create and write staging and marts
- grafana_ro: read-only on marts

## Backups
Edit: Nightly pg_dump to /srv/data/backups, plus a copy pulled to the laptop with rsync.
Add: Planned for marts history after dbt phase

## Packaging
Native installs: PostgreSQL and Grafana from apt, Python and dbt in separate virtual environments, systemd timers. There will be no Docker for this in order to keep everything simple.

## Metrics to record for the write-up
Rows ingested, readings per day, tables, query time before and after indexing, dbt models and tests, dashboard panels, days of unattended operation.
