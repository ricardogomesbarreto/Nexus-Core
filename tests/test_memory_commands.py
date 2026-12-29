import json
from types import SimpleNamespace

import pytest

from nexus.desktop.chat_archive import ChatArchive
from nexus.desktop.conversation import ChatSession
from nexus.desktop.memory_commands import command, HELP, is_memory


def test_search_respects_archive_switch_and_deduplicates(tmp_path):
    archive = ChatArchive(tmp_path / "history.json")
    archive.append("Qual é a disciplina?", "Programação Web")
    session = ChatSession(None, archive=archive)
    assert command("/memória conversas programacao web", session).count("Programação") == 1
    session.set_archive(None)
    session.forget_context()
    assert "Nenhuma" in command("/memoria conversas web", session)


@pytest.mark.parametrize("request_text", ["apagar 0", "usar 5", "corrigir x", "listar extra",
                                         "apagar 1 depois", "buscar", "guardar"])
def test_invalid_memory_request_never_opens_db(request_text):
    assert command("/memoria " + request_text, None, lambda _: pytest.fail()) == HELP


def test_explicit_use_is_one_turn_only():
    events = []

    class Store:
        def initialize(self):
            events.append("open")

        def get(self, key):
            assert key == 4
            return SimpleNamespace(content="Use exemplos de redes")

        def close(self):
            events.append("close")

    def run(prompt, **kwargs):
        assert events == ["open", "close"]
        assert not kwargs["allow_tools"]
        data = json.loads(prompt)
        assert data["mensagem_atual"] == "Explique DNS"
        assert data["historico"][0]["usuario"] == "Use exemplos de redes"
        return SimpleNamespace(content="Resposta")

    session = ChatSession(SimpleNamespace(run=run))
    assert command("/memoria usar 4 Explique DNS", session, lambda _: Store()) == "Resposta"
    assert not session.history


def test_only_explicit_prefix_routes_to_memory():
    assert is_memory("/MEMÓRIA listar")
    assert not is_memory("Explique /memoria listar")
