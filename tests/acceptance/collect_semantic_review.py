"""Prepare local answers for human review; never a release or physical acceptance."""
import argparse
import json
import sys
from time import monotonic
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

from semantic_review import CASES, PROFILES

ORIGIN = "http://127.0.0.1:11434"
PRIMARY = "qwen3:1.7b"
LIGHT = "qwen2.5:1.5b"


class DenyRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def loopback_open(request, *, timeout):
    raw = request.full_url if hasattr(request, "full_url") else request
    target = urlsplit(raw)
    if f"{target.scheme}://{target.netloc}" != ORIGIN:
        raise ValueError("O coletor aceita apenas o Ollama em 127.0.0.1:11434.")
    return build_opener(ProxyHandler({}), DenyRedirect()).open(request, timeout=timeout)


def installed_models():
    with loopback_open(ORIGIN + "/api/tags", timeout=3) as response:
        raw = response.read(256 * 1024 + 1)
    if len(raw) > 256 * 1024:
        raise ValueError("Lista de modelos excedeu o limite.")
    document = json.loads(raw)
    return {entry["name"] for entry in document["models"]
            if isinstance(entry, dict) and type(entry.get("name")) is str
            and not entry.get("remote_host") and not entry.get("remote_model")}


def make_provider(profile, has_light):
    from nexus.agent.planner import CONVERSATION_SYSTEM
    from nexus.models.contracts import ModelRequest
    from nexus.models.ollama_provider import OllamaProvider
    from nexus.models.ollama_transport import OllamaTransport
    from nexus.models.resource_budget import ResourceBudget

    provider = OllamaProvider(model=PRIMARY, transport=OllamaTransport(base_url=ORIGIN, opener=loopback_open))
    provider.resource_budget = ResourceBudget.detect(requested=profile)
    if has_light:
        provider.fallback_model = LIGHT

    def answer(prompt, on_partial):
        request = ModelRequest(prompt=json.dumps({"historico": [], "mensagem_atual": prompt}, ensure_ascii=False),
                               system_prompt=CONVERSATION_SYSTEM, context_length=2048, think=False,
                               concise_if_compact=True, max_output_tokens=192, timeout_seconds=60)
        return provider.generate_stream(request, on_partial=on_partial, is_cancelled=lambda: False)

    return answer


def collect(available, factory=make_provider, clock=monotonic):
    if PRIMARY not in available:
        raise ValueError("Modelo principal local não está disponível; não será baixado.")
    allowed = {PRIMARY} | ({LIGHT} if LIGHT in available else set())
    profiles = {}
    for profile in PROFILES:
        answer = factory(profile, LIGHT in available)
        rows = {}
        for key, (prompt, _) in CASES.items():
            first = []
            started = clock()

            def partial(text):
                if not first and text.strip():
                    first.append(clock() - started)

            result = answer(prompt, partial)
            elapsed = clock() - started
            if (not result.done or not first or not result.content.strip()
                    or result.model not in allowed):
                raise ValueError("Resposta incompleta ou com modelo fora da lista local.")
            rows[key] = {"answer": result.content, "model": result.model,
                         "truncated": result.truncated,
                         "first_nonblank_s": round(first[0], 3), "elapsed_s": round(elapsed, 3)}
        profiles[profile] = rows
    return {"kind": "provider_review_samples", "profiles": profiles}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    try:
        result = collect(installed_models())
    except Exception:
        # Provider/HTTP failures may contain private transport data. Do not emit them.
        print("Coleta interrompida. Verifique o Ollama local e o modelo qwen3:1.7b já instalado.", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
