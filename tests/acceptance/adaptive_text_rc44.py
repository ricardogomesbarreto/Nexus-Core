"""Real local models, with a conservative simulated admission ceiling.

Run only inside the disposable 4 GB session. Never inflate the memory reading.
"""
import json
import time
from unittest.mock import patch

from nexus.agent.planner import CONVERSATION_SYSTEM
from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import _conversation_messages
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget
from paired_text_4gb import wait_unload


from semantic_references_rc49 import check_definition, check_dns, check_dns_negative

def main():
    transport = OllamaTransport()
    live = ResourceBudget.available_now_mib
    primary = "qwen3:1.7b"
    from nexus.models.model_factory import LIGHT_TEXT_MODEL
    light = LIGHT_TEXT_MODEL
    sizes = {name: transport.model_size(name) for name in (primary, light)}
    required = lambda name: max(1024, (sizes[name] + 1024**2 - 1) // 1024**2 + 512)
    ceiling = min(1726, required(primary) - 1)
    print(json.dumps({"benchmark": "model_admission", "size_bytes": sizes,
                      "required_mib": {name: required(name) for name in sizes},
                      "ceiling_mib": ceiling}), flush=True)
    assert ceiling >= required(light), "Installed light model exceeds pressure scenario"
    failures = []
    def check(case, checker, response, profile, model):
        try:
            assert response.done and not response.truncated and response.content.strip() and response.model == model
            checker(response.content)
            passed = True
        except AssertionError:
            passed = False
            failures.append((profile, model, case))
        print(json.dumps({"benchmark": "semantic_quality", "profile": profile,
                          "model": model, "case": case, "passed": passed,
                          "truncated": response.truncated, "answer": response.content[:800]}, ensure_ascii=False), flush=True)

    for profile in ("eco", "balanced"):
        wait_unload()
        provider = OllamaProvider(model=primary, transport=transport)
        provider.resource_budget = ResourceBudget.detect(requested=profile)
        provider.fallback_model = light
        request = ModelRequest(
            prompt=json.dumps({"historico": [{"usuario": "O que é um issue no GitHub?",
                       "assistente": "O AUE é um problema. Consulte https://github.com/your-repo-name."}],
                       "mensagem_atual": "O que é um issue ou uma tag no GitHub? Explique os dois."},
                       ensure_ascii=False),
            system_prompt=CONVERSATION_SYSTEM, context_length=768, max_output_tokens=128,
            timeout_seconds=60, concise_if_compact=True)
        assert len(_conversation_messages(request, 768)) == 1
        def capped():
            actual = live()
            return min(actual, ceiling) if actual is not None else None
        with patch.object(ResourceBudget, "available_now_mib", staticmethod(capped)):
            assert capped() is not None and capped() >= required(light)
            start = time.monotonic()
            result = provider.generate(request)
            assert result.done and result.content.strip() and result.model == light
            check("issue_tag", check_definition, result, profile, light)
            print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                              "model": result.model, "admission_ceiling_mib": ceiling,
                              "elapsed_s": round(time.monotonic() - start, 3)}), flush=True)
        wait_unload()
        # Distinct question with misleading previous answer. The gate checks
        # actual model output, never a hardcoded response in the application.
        dns = ModelRequest(
            prompt=json.dumps({"historico": [{"usuario": "O que é uma tag?",
                       "assistente": "Uma tag identifica uma versão do código."}],
                       "mensagem_atual": "O que é DNS e qual sua função?"},
                       ensure_ascii=False),
            system_prompt=CONVERSATION_SYSTEM, context_length=768, max_output_tokens=128,
            timeout_seconds=60, concise_if_compact=True)
        with patch.object(ResourceBudget, "available_now_mib", staticmethod(capped)):
            assert capped() is not None and capped() >= required(light)
            result = provider.generate(dns)
            assert result.done and result.model == light
            check("dns", check_dns, result, profile, light)
            print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                              "model": result.model, "case": "dns"}), flush=True)
        wait_unload()
        negative = ModelRequest(
            prompt="O DNS armazena os arquivos de um site? Explique em português.",
            system_prompt=CONVERSATION_SYSTEM, context_length=768, max_output_tokens=128,
            timeout_seconds=60, concise_if_compact=True)
        with patch.object(ResourceBudget, "available_now_mib", staticmethod(capped)):
            assert capped() is not None and capped() >= required(light)
            result = provider.generate(negative)
            check("dns_false_premise", check_dns_negative, result, profile, light)
        wait_unload()
        start = time.monotonic()
        result = provider.generate(request)
        assert result.done and result.content.strip() and result.model == primary
        check("issue_tag", check_definition, result, profile, primary)
        print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                          "model": result.model, "elapsed_s": round(time.monotonic() - start, 3)}), flush=True)
        wait_unload()
        result = provider.generate(dns)
        assert result.done and result.model == primary
        check("dns", check_dns, result, profile, primary)
        print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                          "model": result.model, "case": "dns"}), flush=True)
        wait_unload()
        result = provider.generate(negative)
        check("dns_false_premise", check_dns_negative, result, profile, primary)
        wait_unload()
    assert not failures, failures


if __name__ == "__main__":
    main()
