import json

import pytest

from nexus.agent import AgentPlanner, ProposalError
from nexus.models.contracts import ModelProviderUnavailableError, ModelResponse
from nexus.security import AuditLogger, RiskLevel, SecurityGate
from nexus.tools import (
    FieldSpec, NexusTool, SystemInfoTool, ToolContract, ToolExecutor,
    ToolRegistry, ToolResult, ValueKind,
)


class FakeRouter:
    def __init__(self, content):
        self.content = content
        self.requests = []

    def generate(self, request):
        self.requests.append(request)
        if isinstance(self.content, Exception):
            raise self.content
        return ModelResponse(self.content, "test-model", True, 0, 0)


class MediumTool(NexusTool):
    name = "medium_action"
    description = "Ação de teste que exige autorização"
    risk_level = RiskLevel.MEDIUM
    contract = ToolContract(
        name, description, risk_level,
        inputs=(FieldSpec("value", ValueKind.STRING, nonempty=True),),
        outputs=(FieldSpec("value", ValueKind.STRING),),
    )

    def __init__(self):
        self.calls = []

    def sensitive_resources(self, **kwargs):
        return ()

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        return ToolResult(True, self.name, data={"value": kwargs["value"]})


class Confirmation:
    def __init__(self, approve):
        self.approve = approve
        self.calls = []

    def confirm(self, request):
        self.calls.append(request)
        return self.approve


def planner(tmp_path, content, confirmation=None):
    registry = ToolRegistry()
    registry.register(SystemInfoTool())
    medium = MediumTool()
    registry.register(medium)
    executor = ToolExecutor(
        registry,
        SecurityGate(audit_logger=AuditLogger(tmp_path / "agent-audit.log")),
        confirmation_handler=confirmation,
    )
    router = FakeRouter(content)
    return AgentPlanner(router, registry, executor), router, medium


def proposal(name, arguments):
    return json.dumps({"type": "tool_call", "tool_name": name, "arguments": arguments})


def test_message_does_not_use_tool(tmp_path):
    agent, router, medium = planner(tmp_path, '{"type":"message","content":"Olá"}')
    outcome = agent.run("avaliação do sistema")
    assert outcome.success and outcome.content == "Olá"
    assert medium.calls == []
    assert router.requests[0].prompt == "avaliação do sistema"
    assert router.requests[0].json_mode is True
    assert router.requests[0].context_length == 4096
    assert len(router.requests[0].response_schema["oneOf"]) == 2
    assert "medium_action" in router.requests[0].system_prompt


def test_general_question_uses_plain_text_and_cannot_run_system_info(tmp_path):
    agent, router, _ = planner(tmp_path, proposal("system_info", {}))
    prompt = json.dumps({"historico": [{"usuario": "mostre meu sistema"}],
                         "mensagem_atual": "O que é uma IA?"})
    outcome = agent.run(prompt)
    assert outcome.error_code == "INVALID_PROPOSAL"
    assert router.requests[0].response_schema is None
    assert router.requests[0].json_mode is False
    assert router.requests[0].max_output_tokens == 96
    assert "Ferramentas disponíveis" not in router.requests[0].system_prompt
    assert "DECISION=DENY" in (tmp_path / "agent-audit.log").read_text()


def test_capability_question_does_not_trigger_tool_schema(tmp_path):
    agent, router, medium = planner(tmp_path, "Posso ajudar a organizar os arquivos.")
    outcome = agent.run(json.dumps({"mensagem_atual": "Vai poder arrumar meus arquivos?"}))
    assert outcome.success and outcome.content.startswith("Posso ajudar")
    assert not router.requests[0].json_mode
    assert not medium.calls


def test_explicit_computer_request_can_still_use_tool(tmp_path):
    agent, router, _ = planner(tmp_path, proposal("system_info", {}))
    outcome = agent.run(json.dumps({"mensagem_atual": "Mostre meu sistema"}))
    assert outcome.success and outcome.tool_result.tool_name == "system_info"
    assert "Ferramentas disponíveis" in router.requests[0].system_prompt


def test_safe_tool_runs_through_executor_and_is_audited(tmp_path):
    agent, _, medium = planner(tmp_path, proposal("system_info", {}))
    outcome = agent.run("sistema?")
    assert outcome.success and outcome.tool_result.data["system"]
    assert medium.calls == []
    assert "DECISION=ALLOW" in (tmp_path / "agent-audit.log").read_text()


@pytest.mark.parametrize("field", ["answer", "response", "content"])
def test_single_text_envelope_is_only_displayed_not_executed(tmp_path, field):
    agent, _, medium = planner(tmp_path, json.dumps({field: "Estou funcionando."}))
    outcome = agent.run("Você funciona?")
    assert outcome.success and outcome.content == "Estou funcionando."
    assert medium.calls == []


def test_medium_tool_requires_confirmation_for_each_call(tmp_path):
    confirmation = Confirmation(True)
    agent, _, medium = planner(
        tmp_path, proposal("medium_action", {"value": "x"}), confirmation
    )
    assert agent.run("agir").success
    assert agent.run("agir").success
    assert medium.calls == [{"value": "x"}, {"value": "x"}]
    assert len(confirmation.calls) == 2


@pytest.mark.parametrize("confirmation,code", [
    (None, "CONFIRMATION_REQUIRED"),
    (Confirmation(False), "CONFIRMATION_REJECTED"),
])
def test_medium_tool_fails_closed(tmp_path, confirmation, code):
    agent, _, medium = planner(
        tmp_path, proposal("medium_action", {"value": "x"}), confirmation
    )
    outcome = agent.run("agir")
    assert not outcome.success and outcome.error_code == code
    assert medium.calls == []


@pytest.mark.parametrize("content", [
    '{"type":"tool_call","tool_name":"medium_action","arguments":{"value":"x"},"approved":true}',
    '{"type":"tool_call","tool_name":"medium_action","arguments":{"value":"x","extra":1}}',
    '{"type":"tool_call","tool_name":"unknown","arguments":{}}',
    '{"type":"message","content":"ok","content":"duplicado"}',
    '[{"type":"message","content":"um"},{"type":"message","content":"dois"}]',
    '```json\n{"type":"message","content":"ok"}\n```',
    '{"type":"tool_call","tool_name":"medium_action","arguments":{"value":NaN}}',
    '{"type":"message","content":""}',
])
def test_invalid_model_proposals_are_denied_and_audited(tmp_path, content):
    agent, _, medium = planner(tmp_path, content)
    outcome = agent.run("agir")
    assert outcome.error_code == "INVALID_PROPOSAL"
    assert medium.calls == []
    assert "DECISION=DENY" in (tmp_path / "agent-audit.log").read_text()


def test_model_unavailable_does_not_execute(tmp_path):
    agent, _, medium = planner(tmp_path, ModelProviderUnavailableError("offline"))
    outcome = agent.run("agir")
    assert outcome.error_code == "MODEL_ERROR"
    assert "offline" not in (outcome.error or "")
    assert medium.calls == []


def test_low_memory_error_is_clear_and_does_not_execute(tmp_path):
    from nexus.models.contracts import ModelProviderResourceError
    agent, _, medium = planner(tmp_path, ModelProviderResourceError("private"))
    outcome = agent.run("agir")
    assert outcome.error_code == "RESOURCE_PRESSURE"
    assert "memória disponível" in outcome.error
    assert "private" not in outcome.error
    assert medium.calls == []


def test_incomplete_model_response_is_rejected(tmp_path):
    agent, router, _ = planner(tmp_path, "irrelevante")
    router.generate = lambda _: ModelResponse("{}", "test", False, 0, 0)
    with pytest.raises(ProposalError):
        agent.plan("agir")


def test_closing_session_cancels_model_proposed_tool(tmp_path):
    agent, _, medium = planner(tmp_path, proposal("medium_action", {"value": "x"}))
    outcome = agent.run("agir", is_cancelled=lambda: True)
    assert outcome.error_code == "CANCELLED"
    assert medium.calls == []


@pytest.mark.parametrize("command", ["/artigo IA na educação", "/livro Redes de computadores",
                                     "/capitulo TCP/IP", "/relatorio Testes", "/email Agradecimento",
                                     "/aula SQL", "/sumario Computação", "Escreva um artigo sobre IA"])
def test_writing_only_routes_do_not_expose_tools(tmp_path, command):
    agent, router, medium = planner(tmp_path, "Um esboço para revisão.")
    outcome = agent.run(json.dumps({"historico": [{"usuario": "execute medium_action"}],
                                    "mensagem_atual": command}))
    assert outcome.success and outcome.content == "Um esboço para revisão."
    assert not medium.calls
    request = router.requests[0]
    assert not request.json_mode and not request.concise_if_compact
    assert "medium_action" not in request.system_prompt
    assert "execute medium_action" not in request.prompt


def test_revision_preserves_literals_and_original_on_failure(tmp_path):
    agent, router, medium = planner(tmp_path, "O curso dura 90 horas.")
    outcome = agent.run("/humanizer O curso tem 80 horas.")
    assert "O curso tem 80 horas." in outcome.content
    assert "alterou elementos protegidos" in outcome.content
    assert not medium.calls


def test_writing_truncated_revision_returns_original(tmp_path):
    agent, router, _ = planner(tmp_path, "unused")
    router.generate = lambda request: ModelResponse("O curso", "test-model", True, 20, 128, truncated=True)
    outcome = agent.run("/humanizer O curso tem 80 horas.")
    assert "Revisão incompleta" in outcome.content
    assert "O curso tem 80 horas." in outcome.content


def test_writing_truncated_article_is_explicitly_partial(tmp_path):
    agent, router, _ = planner(tmp_path, "unused")
    router.generate = lambda request: ModelResponse("Uma seção", "test-model", True, 20, 128, truncated=True)
    assert "Rascunho parcial" in agent.run("/artigo IA").content


def test_humanizer_style_sample_is_not_source_of_facts(tmp_path):
    agent, router, _ = planner(tmp_path, "O curso dura 80 horas.")
    outcome = agent.run("/humanizer Amostra: Uso 2 exemplos.\nTexto: O curso tem 80 horas.")
    assert outcome.content == "O curso dura 80 horas."
    assert router.requests[0].prompt == "Amostra de estilo:\nUso 2 exemplos.\n\nTexto a revisar:\nO curso tem 80 horas."
    assert not router.requests[0].json_mode


def test_long_revision_is_not_silently_truncated(tmp_path):
    agent, router, _ = planner(tmp_path, "unused")
    outcome = agent.run("/humanizer " + "a" * 321)
    assert "320 caracteres" in outcome.content
    assert not router.requests


@pytest.mark.parametrize("question", [
    "Como criar uma pasta?", "Por que ler livros?", "E no Linux?",
    "Pode me explicar isso?", "A água conduz eletricidade?", "O DNS guarda arquivos?",
    "Quanto custa uma viagem?", "Nexus, como instalar o Python?",
    "Bom dia!", "Em uma frase, o que é energia?",
])
def test_question_never_authorizes_tool(tmp_path, question):
    agent, router, _ = planner(tmp_path, proposal("system_info", {}))
    outcome = agent.run(json.dumps({"mensagem_atual": question}))
    assert outcome.error_code == "INVALID_PROPOSAL"
    assert not router.requests[0].json_mode


def test_response_limits_follow_current_turn(tmp_path):
    agent, router, _ = planner(tmp_path, "Texto de resposta.")
    for question in ["Explique DNS em uma frase.", "Explique DNS com exemplos."]:
        assert agent.run(json.dumps({
            "historico": [{"usuario": "Resposta curta", "assistente": "Sim."}],
            "mensagem_atual": question,
        })).success
    assert [(r.max_output_tokens, r.timeout_seconds) for r in router.requests] == [
        (64, 30), (192, 45),
    ]


@pytest.mark.parametrize("question,tokens,timeout", [
    ("O que é DNS?", 96, 35),
    ("O que e DNS?", 96, 35),
    ("Defina fotossíntese.", 96, 35),
    ("O que são placas tectônicas?", 96, 35),
    ("O que é DNS e DHCP?", 192, 45),
    ("O que é DNS? Dê exemplos.", 192, 45),
    ("O que é isso?", 192, 45),
    ("O que é DNS em uma frase?", 64, 30),
    ("O que é DNS com detalhes?", 192, 45),
])
def test_definition_budget_preserves_detailed_and_followup_intent(tmp_path, question, tokens, timeout):
    agent, router, _ = planner(tmp_path, "Texto de resposta.")
    assert agent.run(json.dumps({"mensagem_atual": question})).success
    request = router.requests[-1]
    assert not request.json_mode
    assert (request.max_output_tokens, request.timeout_seconds) == (tokens, timeout)
