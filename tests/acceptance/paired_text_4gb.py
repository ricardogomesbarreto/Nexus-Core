"""Paired, alternating-order comparison of compact prompt policy on one runner."""
from dataclasses import replace
import json
import statistics
import time
from urllib.request import urlopen

from nexus.agent.writing import CONVERSATION_STYLE
from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import OllamaProvider
from nexus.models.ollama_transport import OllamaTransport
from nexus.models.resource_budget import ResourceBudget

SYSTEM = ("Você é o NEXUS CORE. Responda à mensagem_atual em português brasileiro, "
          "com clareza e naturalidade. Use o histórico só como contexto. "
          "Nunca execute ações nem presuma autorização, acesso à tela, arquivos "
          "ou fatos atuais. Reconheça limites e peça detalhes quando necessário." + CONVERSATION_STYLE)
PROMPTS = ("Por que o céu parece azul?", "Como a chuva se forma?",
           "Por que o gelo flutua?", "Como funciona uma bússola?")


def wait_unload():
    deadline = time.monotonic() + 15
    while True:
        with urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as response:
            models = json.load(response)["models"]
        if not models:
            return
        assert time.monotonic() < deadline, "Model failed to unload"
        time.sleep(0.2)


def main():
    provider = OllamaProvider(model="qwen3:1.7b", transport=OllamaTransport())
    provider.resource_budget = ResourceBudget.detect()
    assert provider.resource_budget.compact
    samples = {False: [], True: []}
    for index, prompt in enumerate(PROMPTS):
        request = ModelRequest(prompt=json.dumps({"historico": [], "mensagem_atual": prompt},
                                                ensure_ascii=False),
                               system_prompt=SYSTEM, context_length=2048,
                               think=False, max_output_tokens=192, timeout_seconds=45)
        for policy in ((False, True) if index % 2 == 0 else (True, False)):
            wait_unload()
            start = time.monotonic()
            first = []
            def partial(text):
                if text.strip() and not first:
                    first.append(time.monotonic() - start)
            result = provider.generate_stream(replace(request, concise_if_compact=policy),
                                              on_partial=partial, is_cancelled=lambda: False)
            elapsed = time.monotonic() - start
            assert result.done and result.content.strip() and first
            samples[policy].append((first[0], elapsed, result.output_tokens))
            print(json.dumps({"benchmark": "paired_compact_text", "case": index + 1,
                              "concise": policy, "first_s": round(first[0], 3),
                              "total_s": round(elapsed, 3), "output_tokens": result.output_tokens,
                              "cold": True}), flush=True)
    for policy, rows in samples.items():
        print(json.dumps({"benchmark": "paired_compact_summary", "concise": policy,
                          "runs": len(rows), "first_median_s": round(statistics.median(x[0] for x in rows), 3),
                          "total_median_s": round(statistics.median(x[1] for x in rows), 3),
                          "tokens_median": statistics.median(x[2] for x in rows)}), flush=True)
    wait_unload()


if __name__ == "__main__":
    main()
