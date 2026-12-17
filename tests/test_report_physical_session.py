import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "report_physical_session", Path(__file__).parents[1] / "scripts" / "report_physical_session.py")
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def event(state, source="texto", duration=None):
    return ("2026-12-13 20:00:00,000 | INFO | nexus.desktop_runtime | "
            f"TESTE-LOCAL evento=chat estado={state} origem={source}"
            + (f" duracao_ms={duration}" if duration is not None else ""))


def sample(elapsed=2, ram="1300", swap="200", models="1", rss="300"):
    return (f"[MEDICAO-LOCAL] tempo_s={elapsed} ram_disponivel_mib={ram} "
            f"swap_usada_mib={swap} modelos_carregados={models} nexus_rss_mib={rss}")


def summary(count=2, ram="1300", swap="200", rss="300", code=0):
    return (f"[MEDICAO-LOCAL] resumo duracao_s=10 amostras={count} "
            f"ram_disponivel_min_mib={ram} swap_usada_max_mib={swap} "
            f"nexus_rss_max_mib={rss} codigo_saida={code}")


def test_completed_cancelled_and_voice_are_separate():
    data = [event("iniciado"), event("concluido", duration=3000),
            event("iniciado"), event("concluido", duration=5000),
            event("iniciado", "voz"), event("concluido", "voz", 2000),
            event("iniciado"), event("cancelado", duration=100),
            sample(), sample(4), report.CLEANUP, summary()]
    result = report.summarize(data)
    assert not result["evidence_issues"]
    assert result["completed_latency"]["texto"] == {
        "n": 2, "median_ms": 4000, "p95_ms": 5000, "max_ms": 5000}
    assert result["completed_latency"]["voz"]["n"] == 1
    assert result["chat_events"]["cancelado"] == 1
    assert result["physical_acceptance"] == "manual_review_required"


def test_missing_measurement_is_not_zero():
    result = report.summarize([sample(ram="indisponivel"), summary(1, ram="indisponivel")])
    assert result["sampled_resources"]["ram_disponivel_min_mib"] is None
    assert "incomplete_ram_disponivel_min_mib" in result["evidence_issues"]
    assert "cleanup_not_confirmed" in result["evidence_issues"]


def test_truncated_and_failed_session_remains_incomplete():
    result = report.summarize([event("iniciado"), event("falhou", duration=50),
                               event("iniciado"), sample(), summary(2, code=1)])
    assert result["unresolved"] == 1
    assert {"chat_failures", "unbalanced_chat_events", "sample_count_mismatch",
            "session_exit_nonzero"} <= set(result["evidence_issues"])


def test_arbitrary_model_text_not_copied():
    import json
    result = report.summarize(["segredo de teste: modelo falou", "evento=chat estado=concluido"])
    assert "segredo" not in json.dumps(result)
    assert result["chat_events"]["concluido"] == 0


def test_multiple_summaries_and_inconsistent_extrema():
    result = report.summarize([sample(), summary(1), summary(1)])
    assert "missing_or_multiple_observer_summaries" in result["evidence_issues"]
    result = report.summarize([sample(), summary(1, ram="500")])
    assert "summary_extrema_mismatch" in result["evidence_issues"]
