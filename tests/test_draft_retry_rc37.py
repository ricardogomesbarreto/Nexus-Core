from time import monotonic
import pytest
from nexus.agent.writing import writing_request, complete_draft
from nexus.agent.manuscript import preview_section
from nexus.models.contracts import ModelResponse, ModelProviderResourceError

def response(text, truncated=False):
    return ModelResponse(text, "test-model", True, 20, 12, truncated=truncated)

def test_complete_draft_never_retries_completed_answer():
    req = writing_request("artigo", "Redes")
    first = response("Uma seção completa.")
    assert complete_draft(req, first, lambda _: pytest.fail("unexpected retry"),
                          started=monotonic()) == (first, 1)

def test_truncated_draft_retries_once_with_bounded_budget():
    req = writing_request("artigo", "Redes")
    first = response("Uma seção incom", True)
    calls = []
    final = response("Redes conectam dispositivos. Protocolos organizam a comunicação.")
    def generate(retry):
        calls.append(retry)
        return final
    assert complete_draft(req, first, generate, started=monotonic()) == (final, 2)
    assert len(calls) == 1
    retry = calls[0]
    assert retry.prompt == req.prompt and retry.writing_context and not retry.json_mode
    assert retry.max_output_tokens == 192 and retry.context_length == req.context_length
    assert 0 < retry.timeout_seconds <= 30
    assert retry.system_prompt.startswith(req.system_prompt)

@pytest.mark.parametrize("alternate", [response("Outro fragmento", True), None, response("x"*4001)])
def test_failed_retry_keeps_original_partial(alternate):
    first = response("Uma seção incom", True)
    assert complete_draft(writing_request("artigo", "Redes"), first, lambda _: alternate,
                          started=monotonic()) == (first, 2)

def test_memory_error_keeps_original_partial():
    first = response("Uma seção incom", True)
    def generate(_):
        raise ModelProviderResourceError("pressão simulada")
    assert complete_draft(writing_request("artigo", "Redes"), first, generate,
                          started=monotonic()) == (first, 2)

def test_deadline_and_cancellation_do_not_retry():
    first = response("Uma seção incom", True)
    req = writing_request("artigo", "Redes")
    generate = lambda _: pytest.fail("unexpected retry")
    assert complete_draft(req, first, generate, started=monotonic()-89) == (first, 1)
    with pytest.raises(ValueError, match="cancelada"):
        complete_draft(req, first, generate, started=monotonic(), is_cancelled=lambda: True)

def test_cancelled_retry_is_not_delivered():
    state = {"cancelled": False}
    def generate(_):
        state["cancelled"] = True
        return response("Resposta que não deve aparecer.")
    with pytest.raises(ValueError, match="cancelada"):
        complete_draft(writing_request("artigo", "Redes"), response("Fragmento", True),
                       generate, started=monotonic(), is_cancelled=lambda: state["cancelled"])

def test_preview_retries_without_saving():
    class Provider:
        calls = 0
        def generate(self, request):
            self.calls += 1
            return response("Fragmento", True) if self.calls == 1 else response("Seção completa.")
    provider = Provider()
    result = preview_section("artigo", "Redes", provider)
    assert provider.calls == 2
    assert result == {"text": "Seção completa.", "partial": False, "saved": False, "model": "test-model"}
