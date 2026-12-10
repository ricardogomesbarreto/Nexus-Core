"""Real local models, with a conservative simulated admission ceiling.

Run only inside the disposable 4 GB session. Never inflate the memory reading.
"""
import json
import time
from unittest.mock import patch

from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget
from paired_text_4gb import wait_unload


def main():
    transport = OllamaTransport()
    live = ResourceBudget.available_now_mib
    primary = "qwen3:1.7b"
    light = "qwen3:0.6b"
    required = lambda name: max(1024, (transport.model_size(name) + 1024**2 - 1) // 1024**2 + 512)
    ceiling = min(1726, required(primary) - 1)
    assert ceiling >= required(light), "Installed light model exceeds pressure scenario"
    for profile in ("eco", "balanced"):
        wait_unload()
        provider = OllamaProvider(model=primary, transport=transport)
        provider.resource_budget = ResourceBudget.detect(requested=profile)
        provider.fallback_model = light
        request = ModelRequest(prompt="O que é um issue no GitHub? Responda em português em uma frase.",
                               context_length=768, max_output_tokens=64, timeout_seconds=60,
                               concise_if_compact=True)
        def capped():
            actual = live()
            return min(actual, ceiling) if actual is not None else None
        with patch.object(ResourceBudget, "available_now_mib", staticmethod(capped)):
            assert capped() is not None and capped() >= required(light)
            start = time.monotonic()
            result = provider.generate(request)
            assert result.done and result.content.strip() and result.model == light
            print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                              "model": result.model, "admission_ceiling_mib": ceiling,
                              "elapsed_s": round(time.monotonic() - start, 3)}), flush=True)
        wait_unload()
        start = time.monotonic()
        result = provider.generate(request)
        assert result.done and result.content.strip() and result.model == primary
        print(json.dumps({"benchmark": "adaptive_real_text", "profile": profile,
                          "model": result.model, "elapsed_s": round(time.monotonic() - start, 3)}), flush=True)
        wait_unload()


if __name__ == "__main__":
    main()
