-- Raw layer: data exactly as collected. Run as the postgres user.

CREATE TABLE raw.drives (
    drive_id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model           text NOT NULL,
    serial_number   text NOT NULL UNIQUE,
    capacity_bytes  bigint,
    first_seen_at   timestamptz NOT NULL DEFAULT now()
);


CREATE TABLE raw.drive_readings (
    reading_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    drive_id        bigint NOT NULL REFERENCES raw.drives (drive_id),
    collected_at    timestamptz NOT NULL,
    state           text NOT NULL CHECK (state IN ('active', 'standby', 'error')),
    smart_passed    boolean,
    temperature_c   integer,
    power_on_hours  integer,
    ingested_at     timestamptz NOT NULL DEFAULT now(),
    UNIQUE (drive_id, collected_at)
);

CREATE TABLE raw.smart_attributes (
    reading_id      bigint NOT NULL REFERENCES raw.drive_readings (reading_id) ON DELETE CASCADE,
    attribute_id    integer NOT NULL,
    attribute_name  text NOT NULL,
    value           integer,
    worst           integer,
    threshold       integer,
    raw_value       bigint,
    raw_text        text,
    PRIMARY KEY (reading_id, attribute_id)
);

CREATE TABLE raw.host_metrics (
    collected_at         timestamptz PRIMARY KEY,
    cpu_temp_c           double precision,
    uptime_seconds       double precision,
    load_1m              double precision,
    mem_available_bytes  bigint,
    ingested_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE raw.disk_usage (
    collected_at  timestamptz NOT NULL,
    mount_point   text NOT NULL,
    total_bytes   bigint NOT NULL,
    used_bytes    bigint NOT NULL,
    free_bytes    bigint NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (collected_at, mount_point)
);
