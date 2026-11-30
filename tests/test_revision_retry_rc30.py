from time import monotonic
import pytest
from nexus.agent.writing import writing_request, complete_revision, RevisionRejected
from nexus.models.contracts import ModelResponse
from nexus.agent.manuscript import preview_section

SOURCE = "O curso possui 80 horas de duração."
REVISED = "O curso dura 80 horas."

def response(text, truncated=False):
    return ModelResponse(text, "test-model", True, 20, 12, truncated=truncated)

def test_retry_changes_prompt_and_preserves_values():
    calls = []
    req = writing_request("revisar", SOURCE)
    def generate(retry):
        calls.append(retry)
        return response(REVISED)
    text, result, attempts = complete_revision(SOURCE, req, response(SOURCE), generate, started=monotonic())
    assert text == REVISED and attempts == 2 and len(calls) == 1
    assert calls[0].prompt != req.prompt and SOURCE in calls[0].prompt
    assert 0 < calls[0].timeout_seconds <= 30
    assert calls[0].writing_context and not calls[0].json_mode

@pytest.mark.parametrize("initial,code", [(response("O curso dura 90 horas."), "protected_literals"),
                                          (response(SOURCE, True), "truncated")])
def test_retry_does_not_mask_unsafe_or_truncated(initial, code):
    with pytest.raises(RevisionRejected) as error:
        complete_revision(SOURCE, writing_request("revisar", SOURCE), initial,
                          lambda _: pytest.fail("unexpected retry"), started=monotonic())
    assert error.value.code == code

def test_retry_is_bounded_and_rejects_second_echo():
    calls = []
    def generate(req):
        calls.append(req)
        return response(SOURCE)
    with pytest.raises(RevisionRejected, match="não revisou"):
        complete_revision(SOURCE, writing_request("revisar", SOURCE), response(SOURCE), generate, started=monotonic())
    assert len(calls) == 1

def test_no_retry_after_cancellation_or_deadline():
    req = writing_request("revisar", SOURCE)
    for started, cancel, code in ((monotonic(), lambda: True, "cancelled"),
                                   (monotonic()-89, lambda: False, "unchanged")):
        with pytest.raises(RevisionRejected) as error:
            complete_revision(SOURCE, req, response(SOURCE), lambda _: pytest.fail("unexpected retry"),
                              started=started, is_cancelled=cancel)
        assert error.value.code == code

def test_model_only_cli_path_retries_without_local_rules():
    class Provider:
        def __init__(self):
            self.calls = 0
        def generate(self, req):
            self.calls += 1
            return response(SOURCE if self.calls == 1 else REVISED)
    provider = Provider()
    result = preview_section("revisar", SOURCE, provider, model_only=True)
    assert result["text"] == REVISED and result["attempts"] == provider.calls == 2
    assert not result["saved"] and not result["partial"]


def test_retry_memory_preserves_original_and_does_not_retry_again():
    from nexus.models.contracts import ModelProviderResourceError
    calls = []
    def generate(req):
        calls.append(req)
        raise ModelProviderResourceError("simulated pressure")
    with pytest.raises(RevisionRejected) as error:
        complete_revision(SOURCE, writing_request("revisar", SOURCE), response(SOURCE),
                          generate, started=monotonic())
    assert error.value.code == "retry_memory"
    assert len(calls) == 1 and "Original preservado" in str(error.value)
