"""Passive hardware guidance; not a performance or device acceptance test."""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import shutil
import sys

from nexus.models.resource_budget import ResourceBudget, _logical_cores


def classify_hardware(total_mib: int | None) -> str:
    """Usable RAM may be lower than the nominal installed capacity."""
    if total_mib is None:
        return "unknown"
    if total_mib < 3500:
        return "below_tested_budget"
    if total_mib < 7000:
        return "minimum_eco"
    if total_mib < 14000:
        return "recommended"
    return "ideal"


def hardware_report(*, budget: ResourceBudget | None = None,
                    cores: int | None = None, free_bytes: int | None = None) -> dict:
    budget = ResourceBudget.detect() if budget is None else budget
    if free_bytes is None:
        try:
            free_bytes = shutil.disk_usage(Path.home()).free
        except OSError:
            pass
    logical = _logical_cores() if cores is None else cores
    tier = classify_hardware(budget.total_ram_mib)
    warnings = []
    if tier in ("unknown", "below_tested_budget"):
        warnings.append("RAM efetiva desconhecida ou inferior ao orçamento ensaiado de 4 GB.")
    if budget.available_ram_mib is not None and budget.available_ram_mib < 1024:
        warnings.append("Menos de 1 GiB disponível; libere RAM antes da inferência.")
    if logical < 2:
        warnings.append("Menos de duas CPUs lógicas disponíveis.")
    if free_bytes is not None and free_bytes < 15 * 1024**3:
        warnings.append("Espaço livre no volume pessoal inferior à recomendação de 15 GiB.")
    if budget.mode == "balanced" and tier in ("minimum_eco", "below_tested_budget", "unknown"):
        warnings.append("Prefira ECO para máquinas com pouca memória.")
    return {
        "schema": "nexus.hardware-readiness.v1",
        "architecture": platform.machine(),
        "python_supported": sys.version_info >= (3, 12),
        "logical_cpus": logical,
        "effective_ram_mib": budget.total_ram_mib,
        "available_ram_mib": budget.available_ram_mib,
        "home_volume_free_gib": round(free_bytes / 1024**3, 2) if free_bytes is not None else None,
        "hardware_tier": tier,
        "active_profile": budget.mode,
        "inference_threads": budget.num_thread,
        "recommended_visual_model": "moondream:latest" if budget.mode == "eco" else "gemma3:4b",
        "warnings": warnings,
        "hardware_acceptance_tested": False,
        "external_network_used": False,
        "notice": "Estimativas passivas; não medem inferência, periféricos, temperatura ou estabilidade física.",
    }


def main() -> None:
    print(json.dumps(hardware_report(), ensure_ascii=False))


if __name__ == "__main__":
    main()
