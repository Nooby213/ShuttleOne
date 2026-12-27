"""How sources write the provinces."""

from app.seed import PROVINCES

# Gwangju and Jeonnam merged on 2026-07-01, but sources still list them apart.
REGIONS = {short_name: code for code, _, short_name in PROVINCES} | {
    "광주": "jeonnam-gwangju",
    "전남": "jeonnam-gwangju",
}
