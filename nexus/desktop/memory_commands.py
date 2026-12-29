"""Explicit typed commands, separate from chat history and voice playback."""

import json
import re
import unicodedata

from nexus.config.settings import settings
from nexus.memory.store import PostgreSQLMemoryStore


HELP = ("Digite /memoria seguido de uma opção\n"
        "ativar ID (texto) · voz ID (texto e voz) · desativar · estado\n"
        "guardar TEXTO (90 dias) · listar · buscar TERMO · conversas TERMO\n"
        "corrigir ID TEXTO · apagar ID · usar ID PERGUNTA (modelo local, sem ferramentas)")


def folded(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold())
                   if not unicodedata.combining(c))


def is_memory(message):
    return folded(message.split(maxsplit=1)[0]) == "/memoria"


def command(message, session, factory=PostgreSQLMemoryStore):
    parts = message.split(maxsplit=2)
    op = parts[1].casefold() if len(parts) > 1 else ""
    arg = parts[2].strip() if len(parts) == 3 else ""
    if op == "desativar" and not arg:
        session.memory_id = None
        session.voice_memory = False
        return "Consulta automática desativada."
    if op == "estado" and not arg:
        return (f"Memória {session.memory_id} · " + ("texto e voz" if session.voice_memory else "texto")
                if session.memory_id else "Consulta automática desativada.")
    if op == "conversas" and arg:
        return session.search_turns(arg)
    if op not in {"voz", "ativar", "guardar", "listar", "buscar", "corrigir", "apagar", "usar"}:
        return HELP
    if (op == "listar") != (not arg):
        return HELP
    if op in {"voz", "ativar", "corrigir", "apagar", "usar"}:
        match = re.fullmatch(r"([1-9][0-9]{0,17})(?:\s+(.+))?", arg, re.S)
        if not match or (op in {"apagar", "ativar", "voz"}) != (match[2] is None):
            return HELP
        key, text = int(match[1]), match[2]
    store = factory(settings)
    try:
        store.initialize()
        if op == "guardar":
            entry = store.add(arg)
            return f"Memória {entry.id} salva por 90 dias."
        if op == "apagar":
            deleted = store.delete(key)
            if getattr(session, "memory_id", None) == key:
                session.memory_id = None
            return "Memória apagada." if deleted else "Memória indisponível."
        if op == "corrigir":
            entry = store.replace(key, text)
            if getattr(session, "memory_id", None) == key:
                session.memory_id = None
            return (f"Memória {key} substituída pela {entry.id}. Prazo original mantido."
                    if entry else "Memória indisponível.")
        if op in {"listar", "buscar"}:
            rows = store.list_entries(8) if op == "listar" else store.search(arg, limit=8)
            return "\n".join(f"#{r.id} · {r.content}" for r in rows) or "Nenhuma memória encontrada."
        entry = store.get(key)
    finally:
        store.close()
    if not entry:
        return "Memória indisponível."
    if op in {"ativar", "voz"}:
        session.voice_memory = op == "voz"
        session.memory_id = key
        return f"Memória {key} autorizada nesta sessão. Para interromper, digite /memoria desativar."
    prompt = memory_prompt(entry.content, text)
    outcome = session.agent.run(prompt, allow_tools=False, is_cancelled=session._closed.is_set)
    return (outcome.content or "Não foi possível responder com a memória selecionada.")[:12000]

def memory_prompt(content, question):
    return json.dumps({
        "modo": "sugestao_sem_ferramentas",
        "historico": [],
        "memoria_autorizada": content,
        "mensagem_atual": question,
    }, ensure_ascii=False)


def relevant_memory(session, question):
    """Recheck expiration and deletion. Never retain a second copy of the record."""
    if not session.memory_id:
        return None
    try:
        store = PostgreSQLMemoryStore(settings)
        try:
            store.initialize()
            entry = store.get(session.memory_id)
        finally:
            store.close()
    except (RuntimeError, ValueError):
        session.memory_id = None
        return None
    if not entry:
        session.memory_id = None
        return None
    words = lambda text: set(re.findall(r"[a-z0-9]{4,}", folded(text)))
    saved, asked = words(entry.content), words(question)
    shared = (saved & asked) - {"para", "como", "quero", "esta", "esse", "sobre", "qual",
                               "voce", "isso", "meus", "mais", "minha", "pode", "deve"}
    teaching = (saved & {"professor", "professora", "docente", "instrutor", "instrutora"}
                and asked & {"aula", "aulas", "ensinar", "turma", "alunos", "prova", "atividade"})
    style = saved & {"respostas", "responda", "resumos"} and saved & {
        "curtas", "breves", "detalhadas", "exemplos", "objetivas", "portugues"}
    return entry.content if shared or teaching or style else None
