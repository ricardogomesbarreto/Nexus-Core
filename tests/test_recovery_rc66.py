import io
import os
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest

from nexus.config.settings import Settings
from nexus.database.errors import DatabaseLifecycleError
from nexus.database.postgresql import PostgreSQLProvider
from nexus.knowledge.store import PostgreSQLKnowledgeBase
from nexus.memory.store import MemoryStoreError, PostgreSQLMemoryStore
from nexus.models.ollama_transport import OllamaTransport, OllamaUnavailableError
from nexus.notes.store import PostgreSQLNotes
from nexus.study.store import PostgreSQLStudyCards


@pytest.fixture
def config():
    password = os.environ.get("NEXUS_TEST_POSTGRES_PASSWORD")
    if not password:
        pytest.skip("Requires the disposable PostgreSQL service")
    return Settings(database_host="127.0.0.1", database_name="nexus_test",
                    database_user="nexus_test", database_password=password)


@pytest.mark.parametrize("store_type,method", [
    (PostgreSQLMemoryStore, "_transaction"),
    (PostgreSQLKnowledgeBase, "_transaction"),
    (PostgreSQLNotes, "_run"),
    (PostgreSQLStudyCards, "_run"),
])
def test_concurrent_recovery_after_disconnect(config, store_type, method):
    store = store_type(config)
    store.initialize()
    run = getattr(store, method)
    try:
        store._connection.close()
        connect = store._connect
        store._connect = Mock(wraps=connect)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: run(
                lambda cur: cur.execute("SELECT 1").fetchone()[0]), range(12)))
        assert results == [1] * 12
        store._connect.assert_called_once()
    finally:
        store.close()
    with pytest.raises(DatabaseLifecycleError):
        run(lambda cur: None)


def test_no_replay_if_commit_ack_is_lost(config, monkeypatch):
    store = PostgreSQLMemoryStore(config)
    store.initialize()
    marker = str(uuid4())
    first = store._connection
    commit = first.commit

    def lost_ack():
        commit()
        first.close()
        raise psycopg.OperationalError("lost acknowledgement")

    try:
        with monkeypatch.context() as patch:
            patch.setattr(type(first), "commit", lambda self: lost_ack())
            with pytest.raises(MemoryStoreError) as error:
                store.add(marker)
            assert str(error.value.__cause__) == "lost acknowledgement"
        entries = store.search(marker)
        assert len(entries) == 1
        assert store.delete(entries[0].id)
    finally:
        store.close()


def test_provider_recovers_but_respects_explicit_close(config):
    provider = PostgreSQLProvider(host=config.database_host, port=config.database_port,
                                  database=config.database_name, user=config.database_user,
                                  password=config.database_password, connect_timeout=3)
    provider.initialize()
    try:
        provider._connection.close()
        assert provider.healthcheck()
        assert provider._connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE
    finally:
        provider.close()
    with pytest.raises(DatabaseLifecycleError):
        provider.healthcheck()


@pytest.mark.parametrize("failure", [ConnectionResetError(), IncompleteRead(b"")])
@pytest.mark.parametrize("operation", ["chat", "list_models"])
def test_transport_survives_interrupt_without_resending(operation, failure):
    opener = Mock(side_effect=[failure, io.BytesIO(b'{"models":[],"done":true}')])
    client = OllamaTransport(opener=opener)
    request = getattr(client, operation)
    kwargs = {"timeout": 1, "payload": {}} if operation == "chat" else {}
    with pytest.raises(OllamaUnavailableError):
        request(**kwargs)
    assert opener.call_count == 1
    assert request(**kwargs) == ([] if operation == "list_models" else {"models": [], "done": True})
    assert opener.call_count == 2
