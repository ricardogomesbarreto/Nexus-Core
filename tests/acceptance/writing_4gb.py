"""Smoke test real local drafting and revision without tools or file mutations."""
import json
import time
from nexus.agent.writing import writing_request, complete_revision, complete_draft, RevisionRejected
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget


def main():
    provider = OllamaProvider(model="qwen3:1.7b", transport=OllamaTransport())
    provider.resource_budget = ResourceBudget.detect()
    assert provider.resource_budget.compact
    for kind, source in (("revisar", "É importante destacar que o curso tem 80 horas."),
                         ("revisar", "O curso possui 80 horas de duração e tem como objetivo desenvolver conhecimentos práticos sobre redes de computadores."),
                         ("revisar", "O curso possui 80 horas de duração, distribuídas em 20 aulas, com investimento de R$ 120,50."),
                         ("artigo", "Esboço de artigo sobre redes de computadores")):
        started = time.monotonic()
        request = writing_request(kind, source)
        result = provider.generate(request)
        attempts = 1
        assert result.done and result.content.strip()
        if kind == "artigo":
            result, attempts = complete_draft(request, result, provider.generate, started=started)
            if result.truncated:
                print(json.dumps({"benchmark": "draft_rejected", "attempts": attempts,
                                  "output_tokens": result.output_tokens,
                                  "candidate": result.content}, ensure_ascii=False), flush=True)
            assert not result.truncated, "Rascunho curto deve terminar sem truncamento"
        if kind == "revisar":
            assert not result.truncated
            try:
                revised, result, attempts = complete_revision(source, request, result, provider.generate, started=started)
            except RevisionRejected as exc:
                # Only these fixed public synthetic fixtures may be logged here.
                print(json.dumps({"benchmark": "writing_rejected", "reason": exc.code,
                                  "output_tokens": result.output_tokens,
                                  "fixture": source, "candidate": result.content}, ensure_ascii=False), flush=True)
                raise
            assert "curso" in revised.lower() and "horas" in revised.lower()
        print(json.dumps({"benchmark":"writing_smoke", "kind":kind,
                          "seconds":round(time.monotonic()-started, 3),
                          "truncated":result.truncated, "attempts": attempts,
                          "output_tokens":result.output_tokens}), flush=True)


if __name__ == "__main__":
    main()
