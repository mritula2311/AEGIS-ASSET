"""Abstract common interface that every independent AEGIS asset module must implement."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import pandas as pd


class BaseAssetModule(ABC):
    """Contract enforcing asset isolation across PV Inverters, Transformers, and BESS."""

    @abstractmethod
    def get_asset_type(self) -> str:
        """Return canonical asset type key (e.g., PV_INVERTER, POWER_TRANSFORMER, BESS)."""

    @abstractmethod
    def get_module_status(self) -> str:
        """Return module readiness: ACTIVE_VALIDATED, DEVELOPMENT_UNCONFIGURED, or BLOCKED."""

    @abstractmethod
    def get_supported_signals(self) -> list[dict[str, str]]:
        """Return asset-specific signal definitions, units, and roles."""

    @abstractmethod
    def get_required_parameters(self) -> list[dict[str, str]]:
        """Return mandatory equipment configuration parameters for physics/reliability models."""

    @abstractmethod
    def get_available_models(self) -> list[dict[str, Any]]:
        """Return capability definitions for engineering and ML models belonging solely to this asset class."""

    @abstractmethod
    def check_model_applicability(
        self,
        df: pd.DataFrame,
        asset_config: dict[str, Any] | None = None,
        provenance_map: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        """Evaluate model applicability against available signals, quality, and configuration."""

    @abstractmethod
    def preprocess_asset_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Run asset-specific schema normalization and non-leaking feature preparation."""

    @abstractmethod
    def run_engineering_analysis(self, df: pd.DataFrame, asset_config: dict[str, Any] | None = None) -> dict[str, Any]:
        """Execute deterministic engineering calculations without inventing missing parameters."""

    @abstractmethod
    def run_ml_inference(self, df: pd.DataFrame, dataset_id: str) -> dict[str, Any]:
        """Run registered offline ML/DL models applicable to this asset and dataset."""

    @abstractmethod
    def validate_evidence(
        self,
        df: pd.DataFrame,
        eng_results: dict[str, Any],
        ml_results: dict[str, Any],
        applicability: list[dict[str, Any]],
        quality_score: float,
    ) -> dict[str, Any]:
        """Assign formal evidence status (SUPPORTED .. MODEL_NOT_APPLICABLE) and abstain when unsupported."""

    @abstractmethod
    def generate_health_assessment(
        self,
        asset_id: str,
        evidence: dict[str, Any],
        eng_results: dict[str, Any],
        ml_results: dict[str, Any],
    ) -> dict[str, Any]:
        """Produce structured findings, limitations, risk tier, and actionable recommendations."""

