import pytest

from nexus.models.resource_budget import ResourceBudget
from nexus.platforms.hardware import classify_hardware, hardware_report


@pytest.mark.parametrize("total,expected", [
    (None, "unknown"), (2048, "below_tested_budget"),
    (3814, "minimum_eco"), (6656, "minimum_eco"),
    (7680, "recommended"), (15360, "ideal"),
])
def test_usable_memory_tiers(total, expected):
    assert classify_hardware(total) == expected


def test_report_respects_effective_budget_without_hardware_claim():
    budget = ResourceBudget.detect(requested="eco", total_bytes=4_000_000_000,
                                   available_bytes=700 * 1024**2, cores=2)
    report = hardware_report(budget=budget, cores=2, free_bytes=10 * 1024**3)
    assert report["effective_ram_mib"] == 3814
    assert report["active_profile"] == "eco"
    assert report["recommended_visual_model"] == "moondream:latest"
    assert len(report["warnings"]) == 2
    assert report["hardware_acceptance_tested"] is False
    assert report["external_network_used"] is False


def test_balanced_low_memory_warns_without_mutating_profile():
    budget = ResourceBudget.detect(requested="balanced", total_bytes=4 * 1024**3,
                                   available_bytes=2 * 1024**3, cores=4)
    report = hardware_report(budget=budget, cores=4, free_bytes=30 * 1024**3)
    assert report["active_profile"] == "balanced"
    assert report["recommended_visual_model"] == "gemma3:4b"
    assert any("ECO" in warning for warning in report["warnings"])
