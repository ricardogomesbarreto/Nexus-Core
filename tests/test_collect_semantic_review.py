import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture
def collector(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parent / "acceptance"))
    return importlib.import_module("collect_semantic_review")


def test_profiles_and_only_public_questions(collector):
    observed = []

    def factory(profile, fallback):
        assert fallback is True
        def answer(prompt, partial):
            observed.append((profile, prompt))
            partial(" ")
            partial("Resposta simulada")
            return SimpleNamespace(done=True, content="Resposta simulada", model=collector.LIGHT, truncated=True)
        return answer

    result = collector.collect({collector.PRIMARY, collector.LIGHT}, factory)
    assert observed == [(p, question) for p in collector.PROFILES for question, _ in collector.CASES.values()]
    assert all(row["truncated"] for p in result["profiles"].values() for row in p.values())
    assert "passed_human_review" not in result


def test_missing_model_refuses_before_inference(collector):
    with pytest.raises(ValueError):
        collector.collect(set(), lambda *_: pytest.fail("attempted inference"))


@pytest.mark.parametrize("field,value", [("done", False), ("content", " "), ("model", "outside:cloud")])
def test_failed_and_unexpected_responses_do_not_get_report(collector, field, value):
    def answer(prompt, partial):
        partial("texto")
        fields = dict(done=True, content="texto", model=collector.PRIMARY, truncated=False)
        fields[field] = value
        return SimpleNamespace(**fields)

    with pytest.raises(ValueError):
        collector.collect({collector.PRIMARY}, lambda *_: answer)


def test_nonlocal_url_rejected_before_open(collector):
    with patch.object(collector, "build_opener") as opener:
        with pytest.raises(ValueError):
            collector.loopback_open("http://example.invalid/api/tags", timeout=1)
        opener.assert_not_called()


def test_proxy_and_redirect_are_disabled(collector):
    with patch.object(collector, "build_opener") as opener:
        collector.loopback_open(collector.ORIGIN + "/api/tags", timeout=3)
        proxy, redirect = opener.call_args.args
        assert proxy.proxies == {}
        assert redirect.redirect_request(None, None, 302, "", {}, "http://outside.invalid") is None


def test_unavailable_endpoint_fails_without_report_or_private_error(collector, capsys):
    with patch.object(collector, "installed_models", side_effect=ValueError("private details")):
        assert collector.main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "private details" not in captured.err



@pytest.mark.parametrize("profile", ["eco", "balanced"])
def test_repository_provider_with_synthetic_ollama(collector, profile):
    import io
    import json

    requests = []

    def open_fixture(request, *, timeout):
        url = request.full_url
        requests.append(url)
        if url.endswith("/api/tags"):
            return io.BytesIO(json.dumps({"models": [{"name": collector.PRIMARY, "size": 950_000_000}]}).encode())
        payload = json.loads(request.data)
        assert payload["model"] == collector.PRIMARY
        assert payload["stream"] is True
        assert "Quantos ficaram?" in request.data.decode()
        frame = {"message": {"content": "11 cadernos."}, "response": "11 cadernos.",
                 "model": collector.PRIMARY, "done": True, "done_reason": "stop",
                 "prompt_eval_count": 10, "eval_count": 4}
        return io.BytesIO((json.dumps(frame) + "\n").encode())

    with patch.object(collector, "loopback_open", side_effect=open_fixture):
        from nexus.models.resource_budget import ResourceBudget
        with patch.object(ResourceBudget, "available_now_mib", return_value=4096):
            answer = collector.make_provider(profile, False)
            partials = []
            result = answer(collector.CASES["sum"][0], partials.append)
    assert result.content == "11 cadernos."
    assert partials == [result.content]
    assert requests[-1] in {collector.ORIGIN + "/api/chat", collector.ORIGIN + "/api/generate"}
