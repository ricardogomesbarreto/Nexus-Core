"""Real PostgreSQL integration: persistence across sessions and lifecycle."""

import os
from uuid import uuid4

import psycopg
import pytest

from nexus.config.settings import Settings
from nexus.memory.store import PostgreSQLMemoryStore


pytestmark = pytest.mark.skipif(
    not os.environ.get("NEXUS_TEST_POSTGRES_PASSWORD"),
    reason="PostgreSQL 16 test service is required",
)


def memory_settings():
    return Settings(
        database_host="127.0.0.1",
        database_name="nexus_test",
        database_user="nexus_test",
        database_password=os.environ["NEXUS_TEST_POSTGRES_PASSWORD"],
    )


def test_real_memory_crud_retention_and_metadata_only_audit():
    store = PostgreSQLMemoryStore(memory_settings())
    store.initialize()
    prefix = str(uuid4())
    try:
        store.clear()
        first = store.add(f"{prefix} gosta de azul %", retention_days=7)
        second = store.add(f"{prefix} prefere alpha_beta", retention_days=30)
        third = store.add(f"{prefix} prefere alphaXbeta", retention_days=30)
        assert first.id < second.id < third.id
        assert first.content.endswith("%")
        assert first.expires_at > first.created_at
        assert [x.id for x in store.list_entries()] == [third.id, second.id, first.id]
        assert [x.id for x in store.search("alpha_beta")] == [second.id]
        assert [x.id for x in store.search("%")] == [first.id]
        assert store.search("' OR 1=1 --") == []
        assert store.delete(second.id)
        assert not store.delete(second.id)
        assert {row.id for row in store.list_entries()} == {first.id, third.id}
        metrics = store.stats()
        assert metrics["active"] == 2
        assert metrics["audit_events"] >= 1
        with psycopg.connect(
            host="127.0.0.1", dbname="nexus_test", user="nexus_test",
            password=os.environ["NEXUS_TEST_POSTGRES_PASSWORD"],
        ) as verify:
            with verify.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'nexus_memory_audit'"
                )
                columns = {row[0] for row in cur.fetchall()}
                assert "content" not in columns
                assert "query" not in columns
        store.close()
        store.initialize()
        assert {row.id for row in store.list_entries()} == {first.id, third.id}
        with store._connection.cursor() as cur:
            cur.execute(
                "UPDATE nexus_memories SET created_at = CURRENT_TIMESTAMP - "
                "INTERVAL '3 days', expires_at = CURRENT_TIMESTAMP - "
                "INTERVAL '1 day' WHERE id = %s",
                (first.id,),
            )
        store._connection.commit()
        assert store.purge_expired() == 1
        assert all(entry.id != first.id for entry in store.list_entries())
        assert store.clear() == 1
        assert store.list_entries() == []
    finally:
        store.clear()
        store.close()


def test_explicit_memory_transaction_commits_and_survives_restart():
    store = PostgreSQLMemoryStore(memory_settings())
    store.initialize()
    key = f"mem-{uuid4()}"
    try:
        created = store.add(key)
        store.close()
        store.initialize()
        assert any(m.id == created.id for m in store.search(key))
        assert store.delete(created.id)
        store.close()
        store.initialize()
        assert store.search(key) == []
    finally:
        store.close()


def test_memory_replacement_preserves_expiration_across_sessions():
    store = PostgreSQLMemoryStore(memory_settings())
    store.initialize()
    try:
        first = store.add("Prefiro respostas longas", 7)
        second = store.replace(first.id, "Prefiro respostas breves")
        assert second.id != first.id and second.expires_at == first.expires_at
        assert store.replace(first.id, "Correção atrasada") is None
    finally:
        store.close()
    reopened = PostgreSQLMemoryStore(memory_settings())
    reopened.initialize()
    try:
        assert reopened.get(first.id) is None
        assert reopened.get(second.id).content == "Prefiro respostas breves"
        assert reopened.delete(second.id)
        assert reopened.get(second.id) is None
    finally:
        reopened.close()


def test_desktop_memory_explicit_commands_across_connections():
    from nexus.desktop.memory_commands import command

    marker = str(uuid4())

    def execute(request):
        return command("/memoria " + request, None, lambda _: PostgreSQLMemoryStore(memory_settings()))

    key = execute("guardar " + marker).split()[1]
    assert marker in execute("buscar " + marker)
    revised = execute(f"corrigir {key} atualizado " + marker).split()[4].rstrip(".")
    assert f"#{revised} · atualizado" in execute("buscar " + marker)
    assert execute("apagar " + revised) == "Memória apagada."
    assert marker not in execute("buscar " + marker)


def test_session_preference_reaches_ollama_payload_and_stops_after_delete(monkeypatch):
    from types import SimpleNamespace
    from nexus.agent.planner import AgentPlanner
    from nexus.desktop import memory_commands
    from nexus.desktop.conversation import ChatSession
    from nexus.models.ollama_provider import OllamaProvider

    sent = []

    def chat(*, payload, timeout):
        sent.append(payload["messages"])
        return {"model": "qwen3:1.7b", "done": True, "prompt_eval_count": 40, "eval_count": 4, "message": {"content": "Exemplo local."}}

    config = memory_settings()
    monkeypatch.setattr(memory_commands, "settings", config)
    provider = OllamaProvider(model="qwen3:1.7b", transport=SimpleNamespace(chat=chat))
    registry = SimpleNamespace()
    agent = AgentPlanner(SimpleNamespace(generate=provider.generate), registry,
                         SimpleNamespace(registry=registry))
    session = ChatSession(agent)
    store = PostgreSQLMemoryStore(config)
    store.initialize()
    try:
        entry = store.add("Sou professor de informática.")
        memory_commands.command(f"/memoria ativar {entry.id}", session)
        assert session.ask("Prepare uma aula sobre redes").text == "Exemplo local."
        assert entry.content in sent[0][-1]["content"]
        assert not session.history
        store.delete(entry.id)
        session.ask("Como ensinar redes?")
        assert len(sent) == 2 and session.memory_id is None
        assert entry.content not in str(sent[1])
    finally:
        store.close()
