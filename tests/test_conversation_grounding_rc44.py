import json

import pytest

from nexus.agent import AgentOutcome
from nexus.desktop.conversation import ChatSession
from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import _conversation_messages


def request(question, **kwargs):
    return ModelRequest(prompt=json.dumps({
        "historico": [{"usuario": "O que é um issue?", "assistente": "O AUE é um problema."}],
        "mensagem_atual": question}, ensure_ascii=False),
        concise_if_compact=True, **kwargs)


def test_new_definition_does_not_include_wrong_previous_answer():
    question = "O QUE É UM ISSUE OU UMA TAG QUE TEM NO GITHUB?"
    assert _conversation_messages(request(question), 768) == [
        {"role": "user", "content": question}]


def test_follow_up_keeps_native_roles_and_current_last():
    question = "Pode explicar isso com um exemplo?"
    messages = _conversation_messages(request(question), 768)
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert messages[-1]["content"] == question


def test_action_json_never_uses_inert_context_rewrite():
    req = request("O que é um issue?", json_mode=True)
    assert _conversation_messages(req, 768) == [{"role": "user", "content": req.prompt}]


def test_long_current_message_never_truncated_for_history():
    question = "Explique " + "a" * 1500
    assert _conversation_messages(request(question), 768) == [
        {"role": "user", "content": question}]


class Agent:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.calls = []
    def run(self, prompt, **kwargs):
        self.calls.append((json.loads(prompt), kwargs))
        return AgentOutcome(True, content=next(self.answers))


@pytest.mark.parametrize("repeat", [
    "Um issue representa uma tarefa que deve ser analisada.",
    "UM ISSUE representa uma tarefa que deve ser analisada!",
    "Um issue representa uma tarefa que deve ser analisada hoje.",
])
def test_repeated_answer_retries_once_without_history_or_tools(repeat):
    old = "Um issue representa uma tarefa que deve ser analisada."
    agent = Agent([old, repeat, "Uma tag identifica uma versão do código."])
    session = ChatSession(agent)
    session.ask("O que é um issue?")
    reply = session.ask("O que é uma tag?")
    assert reply.text == "Uma tag identifica uma versão do código."
    assert agent.calls[-1][0]["historico"] == []
    assert agent.calls[-1][1]["allow_tools"] is False
    assert len(agent.calls) == 3


def test_repeated_retry_is_not_archived_as_success():
    old = "Um issue representa uma tarefa que deve ser analisada."
    agent = Agent([old, old, old])
    session = ChatSession(agent)
    session.ask("O que é um issue?")
    reply = session.ask("O que é uma tag?")
    assert reply.outcome.error_code == "STALE_REPLY"
    assert len(session.history) == 1


@pytest.mark.parametrize("answer", ["Resposta de teste", "x" * 1300, "Sim, claro.", "ok ok ok ok"])
def test_short_or_opaque_repeated_output_does_not_trigger_retry(answer):
    agent = Agent([answer, answer])
    session = ChatSession(agent)
    session.ask("Primeira pergunta")
    assert session.ask("Segunda pergunta").text == answer
    assert len(agent.calls) == 2


def test_explicit_repeat_preserves_user_intent():
    answer = "Uma tag representa uma referência para determinado commit."
    agent = Agent([answer, answer])
    session = ChatSession(agent)
    session.ask("O que é uma tag?")
    assert session.ask("Repita a resposta anterior.").text == answer
    assert len(agent.calls) == 2


def test_different_technical_terms_are_not_identical():
    from nexus.desktop.conversation import _same_reply
    assert not _same_reply("O GitHub usa tags para identificar versões.",
                           "O GitHub usa issues para registrar tarefas.")


def test_compact_followup_keeps_recent_topic_within_budget():
    question = "Pode explicar isso com um exemplo?"
    previous = {"usuario": "Contexto " * 25, "assistente": "Resposta " * 26}
    req = ModelRequest(prompt=json.dumps({
        "historico": [{"usuario": "Antigo", "assistente": "Outro tema"}, previous],
        "mensagem_atual": question,
    }), concise_if_compact=True)
    turns = _conversation_messages(req, 768)
    assert [turn["role"] for turn in turns] == ["user", "assistant", "user"]
    assert turns[0]["content"].startswith("Contexto")
    assert turns[1]["content"].startswith("Resposta")
    assert turns[-1]["content"] == question
    assert sum(len(turn["content"]) for turn in turns) <= 768 - 384
