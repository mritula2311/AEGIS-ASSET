"""Dynamic Zenodo API acquisition with MD5 checksum verification and immutable raw storage."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from config import EXTERNAL_DATA_DIR, MANIFESTS_DATA_DIR, RAW_DATA_DIR, ZENODO_CATALOG


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_expected_md5(checksum_field: str | None) -> str | None:
    if not checksum_field:
        return None
    if ":" in checksum_field:
        algo, val = checksum_field.split(":", 1)
        if algo.lower() == "md5":
            return val.lower().strip()
        return None
    return checksum_field.lower().strip()


def fetch_zenodo_inventory(record_id: str, timeout: int = 30) -> dict[str, Any]:
    """Query Zenodo record API to obtain the live file inventory, license, and metadata."""
    api_url = f"https://zenodo.org/api/records/{record_id}"
    resp = requests.get(api_url, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()
    meta = payload.get("metadata", {})
    lic = meta.get("license", {})
    license_id = lic.get("id") if isinstance(lic, dict) else str(lic)
    files = []
    for item in payload.get("files", []):
        files.append(
            {
                "key": item["key"],
                "size": int(item.get("size", 0)),
                "checksum": item.get("checksum"),
                "md5_expected": parse_expected_md5(item.get("checksum")),
                "download_url": item.get("links", {}).get("self"),
            }
        )
    return {
        "record_id": str(record_id),
        "doi": payload.get("doi") or meta.get("doi") or f"10.5281/zenodo.{record_id}",
        "title": meta.get("title", f"Zenodo Record {record_id}"),
        "license": license_id or "unknown",
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
        "record_url": f"https://zenodo.org/records/{record_id}",
        "files": files,
    }


def classify_inventory_files(files: list[dict[str, Any]], record_id: str) -> dict[str, list[dict[str, Any]]]:
    """Classify inventory files dynamically (handles singular/plural inverter* and weather* names)."""
    inverters: list[dict[str, Any]] = []
    weather: list[dict[str, Any]] = []
    math_models: list[dict[str, Any]] = []
    other: list[dict[str, Any]] = []

    for f in files:
        name = f["key"].lower()
        if re.match(r"^inverters?[_-].*\.csv$", name):
            inverters.append(f)
        elif re.match(r"^weather(_data)?[_-].*\.csv$", name) or "weather" in name or "meteo" in name:
            weather.append(f)
        elif "math_model" in name:
            math_models.append(f)
        else:
            other.append(f)

    # For non-primary optional datasets, include CSV/ZIP files cleanly under 'other' if no inverter match
    return {
        "record_id": record_id,
        "inverters": sorted(inverters, key=lambda x: x["key"]),
        "weather": sorted(weather, key=lambda x: x["key"]),
        "math_models": sorted(math_models, key=lambda x: x["key"]),
        "other": sorted(other, key=lambda x: x["key"]),
    }


def download_verified_file(
    url: str,
    dest: Path,
    expected_md5: str | None = None,
    force: bool = False,
    timeout: int = 120,
) -> dict[str, Any]:
    """Download file into raw storage and verify MD5 checksum against Zenodo API metadata."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and not force:
        actual = md5_file(dest)
        if expected_md5 is None or actual == expected_md5:
            return {
                "path": str(dest),
                "status": "cached_verified",
                "size_bytes": dest.stat().st_size,
                "md5_actual": actual,
                "md5_expected": expected_md5,
                "checksum_verified": expected_md5 is None or actual == expected_md5,
            }

    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        with dest.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    f.write(chunk)

    actual = md5_file(dest)
    if expected_md5 and actual != expected_md5:
        dest.unlink(missing_ok=True)
        raise ValueError(
            f"Checksum mismatch for {dest.name}: expected {expected_md5}, got {actual}"
        )

    return {
        "path": str(dest),
        "status": "downloaded_verified",
        "size_bytes": dest.stat().st_size,
        "md5_actual": actual,
        "md5_expected": expected_md5,
        "checksum_verified": True,
    }


def acquire_zenodo_record(
    record_id: str = "17775544",
    include_math_models: bool = False,
    include_other: bool = False,
    max_file_mb: float = 50.0,
    force: bool = False,
    raw_root: Path | None = None,
) -> dict[str, Any]:
    """Acquire and checksum-verify a Zenodo record using live API file inventory."""
    if record_id not in ZENODO_CATALOG and not record_id.isdigit():
        raise ValueError(f"Unsupported Zenodo record_id: {record_id}")

    default_root = RAW_DATA_DIR if str(record_id) == "17775544" else EXTERNAL_DATA_DIR
    raw_dir = (raw_root or default_root) / str(record_id)
    raw_dir.mkdir(parents=True, exist_ok=True)
    MANIFESTS_DATA_DIR.mkdir(parents=True, exist_ok=True)

    inventory = fetch_zenodo_inventory(str(record_id))
    classified = classify_inventory_files(inventory["files"], str(record_id))

    selected: list[tuple[str, dict[str, Any]]] = []
    for f in classified["inverters"]:
        selected.append(("inverter_telemetry", f))
    for f in classified["weather"]:
        selected.append(("meteorological", f))
    if include_math_models:
        for f in classified["math_models"]:
            selected.append(("reference_math_model", f))
    if include_other or (not classified["inverters"] and not classified["weather"]):
        for f in classified["other"]:
            selected.append(("dataset_file", f))

    downloaded_files: list[dict[str, Any]] = []
    skipped_files: list[dict[str, Any]] = []
    failures: list[dict[str, Any]] = []

    for role, fmeta in selected:
        size_mb = fmeta["size"] / (1024 * 1024)
        if size_mb > max_file_mb:
            skipped_files.append(
                {
                    "key": fmeta["key"],
                    "role": role,
                    "size_mb": round(size_mb, 2),
                    "reason": f"Exceeds max_file_mb={max_file_mb}",
                }
            )
            continue
        if not fmeta.get("download_url"):
            skipped_files.append({"key": fmeta["key"], "role": role, "reason": "Missing download URL"})
            continue

        last_err = None
        for attempt in range(1, 3):
            try:
                result = download_verified_file(
                    url=fmeta["download_url"],
                    dest=raw_dir / fmeta["key"],
                    expected_md5=fmeta.get("md5_expected"),
                    force=force,
                )
                result["key"] = fmeta["key"]
                result["role"] = role
                result["attempts"] = attempt
                downloaded_files.append(result)
                last_err = None
                break
            except Exception as exc:
                last_err = str(exc)
        if last_err:
            failures.append({"key": fmeta["key"], "role": role, "error": last_err, "attempts": 2})

    raw_manifest = {
        "record_id": str(record_id),
        "doi": inventory["doi"],
        "title": inventory["title"],
        "license": inventory["license"],
        "record_url": inventory["record_url"],
        "retrieved_utc": inventory["retrieved_utc"],
        "raw_directory": str(raw_dir),
        "inventory_count": len(inventory["files"]),
        "downloaded_files": downloaded_files,
        "skipped_files": skipped_files,
        "failures": failures,
    }
    (raw_dir / "raw_manifest.json").write_text(json.dumps(raw_manifest, indent=2), encoding="utf-8")
    (MANIFESTS_DATA_DIR / f"raw_manifest_{record_id}.json").write_text(json.dumps(raw_manifest, indent=2), encoding="utf-8")
    return raw_manifest


def prepare(record_id: str = "17775544", force: bool = False, include_optional: bool = False) -> dict[str, Any]:
    """Run acquisition followed by the 14-step canonical processing pipeline."""
    from data.pipeline import run_canonical_pipeline

    if record_id != "17775544" and not include_optional:
        raise ValueError("Optional datasets require explicit --allow-optional flag.")
    raw_manifest = acquire_zenodo_record(record_id=record_id, force=force)
    return run_canonical_pipeline(source_type="zenodo", record_id=record_id, raw_manifest=raw_manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Acquire and process Zenodo PV datasets.")
    parser.add_argument("--record-id", default="17775544", help="Zenodo record ID (default: 17775544)")
    parser.add_argument("--allow-optional", action="store_true", help="Allow optional dataset download")
    parser.add_argument("--force", action="store_true", help="Re-download files even if cached")
    args = parser.parse_args()
    out = prepare(record_id=args.record_id, force=args.force, include_optional=args.allow_optional)
    print(json.dumps(out.get("manifest_summary", out), indent=2))
