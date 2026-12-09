"""Factory registry for independent asset modules."""
from __future__ import annotations

from asset_modules.base import BaseAssetModule
from asset_modules.bess import BESSModule
from asset_modules.pv_inverter import PVInverterModule
from asset_modules.transformer import TransformerModule

ASSET_MODULES: dict[str, BaseAssetModule] = {
    "PV_INVERTER": PVInverterModule(),
    "POWER_TRANSFORMER": TransformerModule(),
    "BESS": BESSModule(),
}


def get_asset_module(asset_type: str) -> BaseAssetModule:
    key = asset_type.upper().strip()
    if key not in ASSET_MODULES:
        raise ValueError(f"Unsupported asset type: {asset_type}")
    return ASSET_MODULES[key]


def list_asset_module_summaries() -> list[dict[str, str | int]]:
    rows = []
    for k, mod in ASSET_MODULES.items():
        rows.append(
            {
                "asset_type": k,
                "module_status": mod.get_module_status(),
                "supported_signals": len(mod.get_supported_signals()),
                "required_parameters": len(mod.get_required_parameters()),
                "registered_capabilities": len(mod.get_available_models()),
            }
        )
    return rows

