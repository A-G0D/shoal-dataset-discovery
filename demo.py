"""Offline coastal collection. Synthetic values have no scientific meaning."""

from datetime import datetime, timedelta
from pathlib import Path

from catalog import FORMAT, restore
from profile_csv import profile


def observations(n, rev):
    fields = ["station_id", "observed_at", "water_temp_c", "salinity_psu", "depth_m"]
    if rev == 1:
        fields.append("sensor_code")
    if rev >= 2:
        fields += ["dissolved_oxygen_mg_l", "quality_flag"]
    if rev == 3:
        fields += ["verified"]
    rows = [",".join(fields)]
    for i in range(n):
        time = datetime(2024, 1, 1) + timedelta(hours=i // 8)
        row = [
            f"B{i%8:02}",
            time.isoformat(),
            f"{12+(i*13%127)/10:.1f}",
            "" if i % 23 == 0 else f"{33+(i%30)/10:.1f}",
            str(i % 8 + 2) if rev < 3 else str(i % 8 + 2.5),
        ]
        if rev == 1:
            row.append("S" + str(i % 5))
        if rev >= 2:
            row.extend(
                [
                    "" if i % 9 == 0 else str(7 + (i % 25) / 10),
                    "check" if i % 17 == 0 else "ok",
                ]
            )
        if rev == 3:
            row.append("false" if i % 17 == 0 else "true")
        rows.append(",".join(row))
    return "\n".join(rows) + "\n"


def series(fields, n):
    def value(field, i):
        if field in ("date", "day"):
            return (datetime(2024, 1, 1) + timedelta(days=i // 8)).date().isoformat()
        if field in ("timestamp", "recorded_at"):
            return (datetime(2024, 1, 1) + timedelta(hours=i // 8)).isoformat()
        if field.endswith(("_id", "_code")):
            return f"B{i%8:02}"
        if field == "species":
            return ("kelp", "eelgrass", "wrack")[i % 3]
        if field == "count":
            return str(i % 41)
        return str(round((i * 17 + len(field)) % 230 / 10, 1))

    return (
        ",".join(fields)
        + "\n"
        + "\n".join(",".join(value(f, i) for f in fields) for i in range(n))
    )


EXAMPLES = [
    (
        "Daily water averages",
        "Daily means of buoy readings by site.",
        512,
        "site_code day avg_water_temperature_c mean_salinity_psu",
    ),
    (
        "Wave spectrum",
        "Offshore swell measurements and dominant periods.",
        2184,
        "station_id timestamp wave_height_m peak_period_s",
    ),
    (
        "Weather observations",
        "Atmospheric conditions at harbor stations.",
        4320,
        "site_id recorded_at air_temp_c wind_speed_m_s rainfall_mm",
    ),
    (
        "Tide gauges",
        "Hourly water levels in the outer bay.",
        1984,
        "station_code timestamp tide_height_m",
    ),
    (
        "Kelp transects",
        "Plant counts along shallow reef transects.",
        192,
        "transect_id date species count depth_m",
    ),
    (
        "Seabed survey",
        "Acoustic bathymetry along survey lines.",
        3400,
        "line_id latitude longitude depth_m",
    ),
    (
        "Current meters",
        "Flow speed and bearing from anchored meters.",
        1600,
        "site_id timestamp current_velocity_m_s direction_deg",
    ),
    (
        "Station registry",
        "Coordinates of coastal monitoring sites.",
        8,
        "station_id lat lon elevation_m",
    ),
    (
        "Nutrient samples",
        "Laboratory measurements from coastal water samples.",
        384,
        "sample_id station_code date nitrate_mg_l phosphate_mg_l dissolved_o2_mg_l",
    ),
]


def fixture():
    entries = [
        dict(
            title="Palmer penguins",
            source="Palmer LTER · CC0",
            description="Body measurements of three Antarctic penguin species, 2007–2009.",
            versions=[
                profile(
                    (Path(__file__).parent / "fixtures/penguins.csv")
                    .read_bytes()
                    .decode()
                )
            ],
        )
    ]
    for title, description, n, fields in reversed(EXAMPLES):
        entries.append(
            dict(
                title=title,
                description=description,
                source="Synthetic",
                versions=[profile(series(fields.split(), n))],
            )
        )
    entries.append(
        dict(
            title="Coastal buoy readings",
            source="Synthetic",
            description="Hourly water conditions collected across eight coastal monitoring stations.",
            versions=[
                profile(observations(n, r))
                for r, n in enumerate((2048, 6144, 12288), 1)
            ],
        )
    )
    return dict(
        format=FORMAT,
        datasets=entries,
        edges=[
            ["Station registry", "Coastal buoy readings"],
            ["Coastal buoy readings", "Daily water averages"],
            ["Station registry", "Tide gauges"],
        ],
    )


def seed(db):
    return restore(db, fixture())
