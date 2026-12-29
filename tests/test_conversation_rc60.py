import json
from types import SimpleNamespace

from nexus.agent import AgentOutcome
from nexus.desktop import memory_commands as memory
from nexus.desktop.conversation import ChatSession
from nexus.models.contracts import ModelRequest
from nexus.models.ollama_provider import _conversation_messages


class Store:
    content = "Sou professor de informática."

    def __init__(self, settings):
        pass

    def initialize(self):
        pass

    def get(self, key):
        assert key == 4
        return SimpleNamespace(content=self.content) if self.content else None

    def close(self):
        pass


def test_explicit_question_reaches_compact_model():
    request = ModelRequest(prompt=memory.memory_prompt("Prefiro exemplos", "O que é DNS?"),
                           concise_if_compact=True)
    turns = _conversation_messages(request, 768)
    assert len(turns) == 1 and turns[0]["role"] == "user"
    assert "Prefiro exemplos" in turns[0]["content"]
    assert turns[0]["content"].endswith("O que é DNS?")


def test_session_scope_relevance_and_expiry(monkeypatch):
    monkeypatch.setattr(memory, "PostgreSQLMemoryStore", Store)
    calls = []

    def run(prompt, **kwargs):
        calls.append((json.loads(prompt), kwargs))
        return AgentOutcome(True, content="Resposta local")

    session = ChatSession(SimpleNamespace(run=run))
    assert session.memory_id is None
    memory.command("/memoria ativar 4", session, Store)
    session.ask("Prepare uma aula sobre redes")
    assert calls[-1][0]["memoria_autorizada"] == Store.content
    assert calls[-1][1]["allow_tools"] is False and not session.history
    session.ask("O que é DNS?")
    assert "memoria_autorizada" not in calls[-1][0]
    session.ask("Prepare uma aula", use_memory=False)
    assert "memoria_autorizada" not in calls[-1][0]
    monkeypatch.setattr(Store, "content", None)
    session.ask("Como ensinar redes?")
    assert session.memory_id is None and "memoria_autorizada" not in calls[-1][0]


def test_disable_and_clear():
    session = ChatSession(None)
    memory.command("/memoria ativar 4", session, Store)
    assert session.memory_id == 4
    memory.command("/memoria desativar", session)
    assert session.memory_id is None
    memory.command("/memoria ativar 4", session, Store)
    session.forget_context()
    assert session.memory_id is None


def test_nonadjacent_stale_reply_retries_once_without_tools():
    old = "Uma rede conecta equipamentos para trocar dados."
    responses = iter([old, "O DNS associa nomes a endereços IP.", old, "SQL permite consultar dados."])
    calls = []

    def run(prompt, **kwargs):
        calls.append((json.loads(prompt), kwargs))
        return AgentOutcome(True, content=next(responses))

    session = ChatSession(SimpleNamespace(run=run))
    session.ask("Explique redes")
    session.ask("Explique DNS")
    assert session.ask("Explique SQL").text == "SQL permite consultar dados."
    assert len(calls) == 4 and calls[-1][0]["historico"] == []
    assert calls[-1][1]["allow_tools"] is False
