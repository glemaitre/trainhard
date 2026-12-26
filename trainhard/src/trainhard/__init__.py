"""trainhard: parse activity files and compute endurance statistics."""

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from trainhard.analytics import (
    align_elastic_segments,
    align_series,
    compute_hr_curve,
    compute_pmc,
    compute_power_curve,
    compute_power_curve_after_work,
    summarize_windows,
)
from trainhard.io import parse_activity, parse_activity_from_bytes

try:
    #: Package version string from installed metadata or the VERSION.txt fallback
    #: (0.1.dev0 in the source tree).
    __version__ = version("trainhard")
except PackageNotFoundError:
    #: Package version string from installed metadata or the VERSION.txt fallback
    #: (0.1.dev0 in the source tree).
    __version__ = Path(__file__).with_name("VERSION.txt").read_text().strip()

__all__ = [
    "__version__",
    "align_elastic_segments",
    "align_series",
    "compute_hr_curve",
    "compute_pmc",
    "compute_power_curve",
    "compute_power_curve_after_work",
    "parse_activity",
    "parse_activity_from_bytes",
    "summarize_windows",
]
