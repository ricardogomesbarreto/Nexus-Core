"""Backup/restore of real application records, only in the disposable CI service."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from uuid import uuid4

import psycopg
from psycopg import sql

from nexus.config.settings import Settings
from nexus.database.factory import build_database_provider
from nexus.knowledge.store import PostgreSQLKnowledgeBase
from nexus.memory.store import PostgreSQLMemoryStore
from nexus.notes.store import PostgreSQLNotes
from nexus.security.paths import PathSecurity


def main():
    # Never accept a production DSN, arbitrary database name or remote host.
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Only the disposable GitHub Actions service is supported")
    container = os.environ["NEXUS_RC42_POSTGRES_CONTAINER"]
    if not re.fullmatch(r"[0-9a-f]{64}", container):
        raise RuntimeError("Invalid CI service container ID")
    password = os.environ["NEXUS_TEST_POSTGRES_PASSWORD"]
    suffix = uuid4().hex[:12]
    source, restored = ("nexus_rc42_src_" + suffix, "nexus_rc42_dst_" + suffix)
    common = dict(host="127.0.0.1", port=5432, user="nexus_test",
                  password=password, connect_timeout=5)
    created = []

    def connect(name, **kwargs):
        return psycopg.connect(dbname=name, **common, **kwargs)

    def settings(name):
        return Settings(database_host="127.0.0.1", database_port=5432,
                        database_name=name, database_user="nexus_test",
                        database_password=password)

    def snapshot(name):
        with connect(name) as conn:
            tables = conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename"
            ).fetchall()
            rows = {}
            for (table,) in tables:
                query = sql.SQL("SELECT to_jsonb(t)::text FROM public.{} AS t ORDER BY 1").format(
                    sql.Identifier(table))
                rows[table] = [r[0] for r in conn.execute(query).fetchall()]
            sequences = conn.execute(
                "SELECT sequencename, last_value FROM pg_sequences "
                "WHERE schemaname='public' ORDER BY sequencename"
            ).fetchall()
            indexes = conn.execute(
                "SELECT indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY indexname"
            ).fetchall()
            return rows, sequences, indexes

    def docker_pg(command, *args, **kwargs):
        subprocess.run(["docker", "exec", "-i", container, command,
                        "-U", "nexus_test", *args],
                       check=True, timeout=90, **kwargs)

    with connect("nexus_test", autocommit=True) as admin:
        user, db, version = admin.execute(
            "SELECT current_user,current_database(),current_setting('server_version_num')::int"
        ).fetchone()
        assert (user, db) == ("nexus_test", "nexus_test") and 160000 <= version < 170000
        try:
            for name in (source, restored):
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                created.append(name)
            with tempfile.TemporaryDirectory(prefix="nexus-rc42-") as work:
                root = Path(work).resolve()
                policy = PathSecurity()
                policy.home = root
                policy.protected_paths = []
                doc = root / "recovery.md"
                doc.write_text("# Documento local\nRecuperação íntegra de redes e Python.\n",
                               encoding="utf-8")
                conf = settings(source)
                services = [build_database_provider(conf), PostgreSQLMemoryStore(conf),
                            PostgreSQLNotes(conf), PostgreSQLKnowledgeBase(conf, policy)]
                try:
                    for service in services:
                        service.initialize()
                    events, memory, notes, knowledge = services
                    assert events.healthcheck()
                    events.add_event("TEST", "Evento de recuperação")
                    entry = memory.add("Memória sintética: revisão de redes", retention_days=7)
                    note = notes.create("Nota de recuperação", "Texto original: R$ 120,50")
                    document = knowledge.ingest(doc)
                    assert document.added and document.chunk_count >= 1
                finally:
                    for service in reversed(services):
                        service.close()

                before = snapshot(source)
                required = {"system_events", "nexus_memories", "nexus_memory_audit",
                            "nexus_knowledge_chunks", "nexus_knowledge_audit"}
                assert required.issubset(before[0]) and all(before[0][t] for t in required - {"nexus_knowledge_audit"})
                # Force a failed transaction and ensure no partial data survives.
                with connect(source) as conn:
                    try:
                        with conn.transaction():
                            conn.execute("INSERT INTO system_events(event_type,message) VALUES ('TEST','rollback')")
                            raise ValueError("intentional rollback")
                    except ValueError:
                        pass
                after_rollback = snapshot(source)
                # PostgreSQL sequences need not roll back; rows and indexes must.
                assert before[0] == after_rollback[0] and before[2] == after_rollback[2]
                dump = root / "recovery.dump"
                with dump.open("wb") as output:
                    docker_pg("pg_dump", "-Fc", "--no-owner", "--no-acl", "-d", source, stdout=output)
                assert dump.stat().st_size > 0
                with dump.open("rb") as input_file:
                    docker_pg("pg_restore", "--exit-on-error", "--single-transaction",
                              "--no-owner", "--no-acl", "-d", restored, stdin=input_file)
                assert snapshot(restored) == after_rollback, "Restored rows/sequences/indexes differ"
                # Reopen through production stores and verify restored IDs/content.
                conf = settings(restored)
                services = [build_database_provider(conf), PostgreSQLMemoryStore(conf),
                            PostgreSQLNotes(conf), PostgreSQLKnowledgeBase(conf, policy)]
                try:
                    for service in services:
                        service.initialize()
                    events, memory, notes, knowledge = services
                    assert events.healthcheck()
                    assert any(m.id == entry.id and m.content == entry.content
                               for m in memory.search("revisão de redes"))
                    assert notes.get(note.id).body == note.body
                    assert any(h.document_id == document.id for h in knowledge.search("Python"))
                    assert memory.add("Nova memória após restauração").id > entry.id
                    assert notes.create("Nova nota", "Após restauração").id > note.id
                    events.add_event("TEST", "Após restauração")
                finally:
                    for service in reversed(services):
                        service.close()
                assert snapshot(source) == after_rollback, "Recovery altered the source"
                print(json.dumps({"benchmark": "postgres_recovery_rc42",
                                  "passed": True, "tables": len(before[0]),
                                  "sequences": len(before[1]), "indexes": len(before[2]),
                                  "backup_bytes": dump.stat().st_size,
                                  "source_unchanged": True, "transaction_rollback": True,
                                  "application_reopen_and_new_writes": True}), flush=True)
        finally:
            for name in reversed(created):
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    main()
