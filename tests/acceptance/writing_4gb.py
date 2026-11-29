"""Smoke test real local drafting and revision without tools or file mutations."""
import json
import time
from nexus.agent.writing import writing_request, validate_revision
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget


def main():
    provider = OllamaProvider(model="qwen3:1.7b", transport=OllamaTransport())
    provider.resource_budget = ResourceBudget.detect()
    assert provider.resource_budget.compact
    for kind, source in (("revisar", "É importante destacar que o curso tem 80 horas."),
                         ("artigo", "Esboço de artigo sobre redes de computadores")):
        started = time.monotonic()
        result = provider.generate(writing_request(kind, source))
        assert result.done and result.content.strip()
        if kind == "revisar":
            assert not result.truncated
            validate_revision(source, result.content)
            assert "curso" in result.content.lower() and "horas" in result.content.lower()
        print(json.dumps({"benchmark":"writing_smoke", "kind":kind,
                          "seconds":round(time.monotonic()-started, 3),
                          "truncated":result.truncated,
                          "output_tokens":result.output_tokens}), flush=True)


if __name__ == "__main__":
    main()
