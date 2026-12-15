"""Job sources. Importing this package registers every source in `base.REGISTRY`."""

from . import ats, hiringly, jobscz, jobstack, jooble, linkedin, mpsv, simulator, startupjobs  # noqa: F401
from .base import REGISTRY, Source, SourceContext, build_sources, register

SOURCE_TITLES = {
    "mpsv": "Úřad práce",
    "startupjobs": "StartupJobs",
    "ats": "сайт компанії",
    "jobstack": "Jobstack",
    "jobscz": "Jobs.cz",
    "jooble": "Jooble",
    "hiringly": "Hiringly",
    "linkedin": "LinkedIn",
    "simulator": "симуляція",
}

__all__ = ["REGISTRY", "SOURCE_TITLES", "Source", "SourceContext", "build_sources", "register"]
