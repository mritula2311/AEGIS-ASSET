"""Central configuration, canonical provenance categories, and folder layout for Aegis Asset Intelligence."""
from __future__ import annotations

from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent

DATA_DIR = APP_DIR / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
INTERIM_DATA_DIR = DATA_DIR / "interim"
PROCESSED_DATA_DIR = DATA_DIR / "processed"
SYNTHETIC_DATA_DIR = DATA_DIR / "synthetic"
EXTERNAL_DATA_DIR = DATA_DIR / "external"
MANIFESTS_DATA_DIR = DATA_DIR / "manifests"

ARTIFACTS_DIR = APP_DIR / "models" / "artifacts"
REPORTS_DIR = APP_DIR / "reports" / "exports"
CONFIGS_DIR = APP_DIR / "configs"
DB_PATH = APP_DIR / "aegis_platform.db"
SYNTHETIC_FALLBACK_CSV = PROJECT_ROOT / "pv_inverter_training_dataset.csv"

FEATURE_ENGINEERING_VERSION = "2.0.0"
MAX_UPLOAD_MB = 50.0

# Exact provenance categories required by specification Section 4
PROVENANCE_MEASURED_PUBLIC = "MEASURED_PUBLIC"
PROVENANCE_MEASURED_SITE = "MEASURED_APPROVED_SITE_DATA"
PROVENANCE_DERIVED_MEASURED = "DERIVED_FROM_MEASURED"
PROVENANCE_MODEL_ESTIMATE = "MODEL_ESTIMATE"
PROVENANCE_SYNTHETIC_PROXY = "SYNTHETIC_PROXY"
PROVENANCE_UNKNOWN = "UNKNOWN_PROVENANCE"

PROVENANCE_VALUES = {
    PROVENANCE_MEASURED_PUBLIC,
    PROVENANCE_MEASURED_SITE,
    PROVENANCE_DERIVED_MEASURED,
    PROVENANCE_MODEL_ESTIMATE,
    PROVENANCE_SYNTHETIC_PROXY,
    PROVENANCE_UNKNOWN,
}

EVIDENCE_STATUSES = [
    "SUPPORTED",
    "SUPPORTED_WITH_LIMITATIONS",
    "FURTHER_INVESTIGATION_REQUIRED",
    "INSUFFICIENT_EVIDENCE",
    "MODEL_NOT_APPLICABLE",
]

RBAC_ROLES = [
    "Viewer",
    "Reliability Engineer",
    "Lead Reviewer",
    "Platform Administrator",
]

ASSET_CLASS_REGISTRY = {
    "PV_INVERTER": {
        "status": "VALIDATED_ACTIVE_MODULE",
        "primary_mechanisms": ["IGBT thermal cycling", "Cooling degradation", "Conversion loss / efficiency drift"],
        "notes": "Active implemented module.",
    },
    "POWER_TRANSFORMER": {
        "status": "RESERVED_INDEPENDENT_ARCHITECTURE",
        "primary_mechanisms": ["Winding hotspot thermal stress", "Cellulose insulation ageing", "Top-oil thermal lag"],
        "notes": "Independent schema & IEC thermal equations reserved; never reuses PV inverter models.",
    },
    "BESS": {
        "status": "RESERVED_INDEPENDENT_ARCHITECTURE",
        "primary_mechanisms": ["Capacity fade (SOH_Q)", "Internal resistance growth", "Temperature-biased SOC drift"],
        "notes": "Independent ECM/EKF schema reserved; never reuses PV inverter models.",
    },
}

ZENODO_CATALOG = {
    "17775544": {
        "record_id": "17775544",
        "doi": "10.5281/zenodo.17775544",
        "url": "https://zenodo.org/records/17775544",
        "name": "PV Inverter Production and Meteorological Data (Primary)",
        "primary": True,
        "notes": "Three 15-second PV inverter AC power channels plus Solcast/Open-Meteo meteorological CSVs.",
    },
    "7157425": {
        "record_id": "7157425",
        "doi": "10.5281/zenodo.7157425",
        "url": "https://zenodo.org/records/7157425",
        "name": "PV Production with Normal and Shading-Fault Conditions (Optional)",
        "primary": False,
        "notes": "Optional shading-fault benchmark dataset; stored in data/external/, never merged with 17775544.",
    },
    "21511487": {
        "record_id": "21511487",
        "doi": "10.5281/zenodo.21511487",
        "url": "https://zenodo.org/records/21511487",
        "name": "BR-PVGen Multi-Plant Operational Dataset (Optional)",
        "primary": False,
        "notes": "Optional multi-plant operational dataset; configurable acquisition only.",
    },
    "24791229": {
        "record_id": "24791229",
        "doi": "10.5281/zenodo.24791229",
        "url": "https://zenodo.org/records/24791229",
        "name": "Tamil Nadu Irradiance and Meteorological Dataset (Optional)",
        "primary": False,
        "notes": "Optional regional meteorological reference dataset.",
    },
}

DEFAULT_SAFETY_LIMITS = {
    "max_agent_steps": 12,
    "max_retries_per_agent": 2,
    "allow_plc_scada_write": False,
    "allow_autonomous_maintenance": False,
    "require_human_approval": True,
    "max_upload_mb": MAX_UPLOAD_MB,
}


def load_yaml_config(name: str) -> dict:
    """Load a governed YAML registry from `configs/<name>.yaml` without shadowing `config.py`."""
    import yaml

    stem = name[:-5] if name.endswith(".yaml") else name
    path = CONFIGS_DIR / f"{stem}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Configuration YAML not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {"items": data}

