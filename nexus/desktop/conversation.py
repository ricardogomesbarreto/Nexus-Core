"""Conversa efêmera: um pedido e no máximo uma ação por turno."""

import json
import re
from difflib import SequenceMatcher
from inspect import signature
from dataclasses import dataclass
from threading import Event, Lock

from nexus.agent import AgentOutcome
from nexus.desktop.local_replies import local_conversation_answer
from nexus.desktop.chat_archive import ChatArchive, ChatArchiveError
from nexus.desktop.tool_labels import action_label


def _normalized(text):
    return " ".join(re.findall(r"\w+", text.casefold()))


def _same_reply(left, right):
    a, b = _normalized(left), _normalized(right)
    # Brief acknowledgements and opaque outputs are often legitimately equal.
    # Require actual prose, not a single long token or repeated padding.
    aw, bw = a.split(), b.split()
    if min(len(aw), len(bw)) < 4 or min(len(set(aw)), len(set(bw))) < 3:
        return False
    if a == b:
        return True
    # Bound the quadratic matcher on long output. Preserve exact comparisons.
    if (max(len(aw), len(bw)) > 256 or max(len(a), len(b)) > 2000
            or 2 * min(len(a), len(b)) < 0.92 * (len(a) + len(b))
            or 2 * min(len(aw), len(bw)) < 0.85 * (len(aw) + len(bw))):
        return False
    return (min(len(a), len(b)) >= 40
            and SequenceMatcher(None, aw, bw, autojunk=False).ratio() >= 0.85
            and SequenceMatcher(None, a, b).ratio() >= 0.92)


@dataclass(frozen=True)
class ChatReply:
    text: str
    outcome: AgentOutcome


class ChatSession:
    """Keeps six-turn context; optional local archive stores ordinary text only."""

    MAX_TURNS = 6
    MAX_MESSAGE = 4000
    MAX_CONTEXT_ITEM = 1200
    MAX_DISPLAY = 4000

    def __init__(self, agent, archive: ChatArchive | None = None, *,
                 prompt_turn_limit: int = MAX_TURNS,
                 prompt_item_limit: int = MAX_CONTEXT_ITEM):
        if not (1 <= prompt_turn_limit <= self.MAX_TURNS
                and 1 <= prompt_item_limit <= self.MAX_CONTEXT_ITEM):
            raise ValueError("Limites de contexto inválidos.")
        self.agent = agent
        self.memory_id = None
        self.voice_memory = False
        self.prompt_turn_limit = prompt_turn_limit
        self.prompt_item_limit = prompt_item_limit
        self._archive_lock = Lock()
        self._archive_epoch = 0
        self._archive = archive
        self.history: list[tuple[str, str]] = (
            archive.load()[-self.MAX_TURNS:] if archive is not None else []
        )
        self.last_archive_error: str | None = None
        self._previous_was_advisory = False
        self._closed = Event()
        self._cancelled = Event()
        self._lock = Lock()

    def set_archive(self, archive: ChatArchive | None) -> None:
        """Enable/disable future text storage without replaying old turns."""
        with self._archive_lock:
            self._archive_epoch += 1
            self._archive = archive
            self.last_archive_error = None

    def search_turns(self, query: str) -> str:
        from nexus.desktop.memory_commands import folded
        terms = set(folded(query).split())
        if not terms:
            return "Informe um termo de busca."
        with self._lock:
            with self._archive_lock:
                turns = (self._archive.load() if self._archive else []) + self.history
        results = []
        seen = set()
        for question, answer in reversed(turns):
            pair = folded(question + "\n" + answer)
            if pair in seen or not all(term in pair for term in terms):
                continue
            seen.add(pair)
            results.append(f"Você · {question[:600]}\nNexus · {answer[:1600]}")
            if len(results) == 5:
                break
        return "\n\n".join(results) or "Nenhuma conversa encontrada."

    def forget_context(self) -> None:
        """Clear volatile LLM context after the user clears stored history."""
        with self._lock:
            self.history.clear()
            self.memory_id = None
            self.voice_memory = False
            self._previous_was_advisory = False

    def close(self) -> None:
        self._closed.set()
        self._cancelled.set()

    def cancel_current(self) -> None:
        """Best effort cancellation; blocks later actions, not actions already begun."""
        self._cancelled.set()

    def prepare_turn(self) -> None:
        """Called by the UI before a new worker starts, never during a live turn."""
        if self._closed.is_set():
            raise RuntimeError("A conversa foi encerrada.")
        self._cancelled.clear()

    def ask(self, message: str, *, advisory_only: bool = False,
            on_partial=None, read_only: bool = False, use_memory: bool = True) -> ChatReply:
        if not isinstance(message, str) or not message.strip():
            raise ValueError("Escreva uma mensagem antes de enviar.")
        if len(message) > self.MAX_MESSAGE:
            raise ValueError("A mensagem excede o limite de 4000 caracteres.")
        with self._lock:
            if self._closed.is_set():
                raise RuntimeError("A conversa foi encerrada.")
            with self._archive_lock:
                epoch = self._archive_epoch
            context = [
                {"usuario": user[:self.prompt_item_limit],
                 "assistente": assistant[:self.prompt_item_limit]}
                for user, assistant in self.history[-self.prompt_turn_limit:]
            ]
            prompt = json.dumps(
                {"historico": context, "mensagem_atual": message},
                ensure_ascii=False,
            )
            cancelled = lambda: self._closed.is_set() or self._cancelled.is_set()
            progress = ({"on_partial": on_partial} if on_partial is not None
                        and "on_partial" in signature(self.agent.run).parameters else {})
            local_reply = None if advisory_only else local_conversation_answer(message)
            if (self.memory_id and use_memory and not advisory_only and local_reply is None
                    and not cancelled()):
                from nexus.agent.planner import _conversation_only
                from nexus.desktop.memory_commands import relevant_memory, memory_prompt
                if _conversation_only(prompt) or re.match(
                        r"^(?:prepare|elabore|monte) (?:uma |um )?(?:aula|atividade|prova)\b",
                        message.strip(), re.I):
                    memory = relevant_memory(self, message)
                    if memory and not cancelled():
                        result = self.agent.run(memory_prompt(memory, message),
                                                is_cancelled=cancelled, allow_tools=False, **progress)
                        if cancelled():
                            return ChatReply("Solicitação cancelada.", AgentOutcome(
                                False, error_code="CANCELLED"))
                        # No personalized reply in future prompts or optional archive.
                        return ChatReply(self._describe(result), result)
            if local_reply is not None:
                # Local answers never invoke the model or a system tool.
                outcome = AgentOutcome(True, content=local_reply)
            elif advisory_only:
                # Independent hard authorization gate: even if the model proposes
                # a tool despite the prompt, AgentPlanner must refuse execution.
                prompt = json.dumps({
                    "modo": "sugestao_sem_ferramentas",
                    "historico": context,
                    "mensagem_atual": message,
                    "diretriz": "Responda com sugestões concretas; não use ferramentas.",
                }, ensure_ascii=False)
                outcome = self.agent.run(
                    prompt, is_cancelled=cancelled, allow_tools=False,
                    **progress,
                )
            else:
                # Queued questions cannot acquire authority from a later
                # context or a hallucinated tool proposal.
                if read_only:
                    outcome = self.agent.run(prompt, is_cancelled=cancelled,
                                             allow_tools=False, **progress)
                else:
                    outcome = self.agent.run(prompt, is_cancelled=cancelled,
                                             **progress)
            if cancelled():
                return ChatReply(
                    "Solicitação cancelada.",
                    AgentOutcome(False, error_code="CANCELLED"),
                )
            reply = self._describe(outcome)
            if (not advisory_only and not self._previous_was_advisory
                    and outcome.success and outcome.content and outcome.tool_result is None
                    and local_reply is None and self.history and len(reply) >= 12):
                # A user can explicitly request the same text again.
                repeat_requested = re.match(
                    r"^(?:nexus[,:]?\s+)?(?:repita|repetir|diga de novo|responda novamente|"
                    r"mostre novamente|leia novamente)\b", message.strip(), re.I)
                recent = self.history[-3:]
                current_key = _normalized(message)

                def stale(candidate):
                    return any(_same_reply(candidate, answer) for _, answer in recent)

                if (not repeat_requested and all(current_key != _normalized(q) for q, _ in recent)
                        and stale(reply)):
                    retry = self.agent.run(
                        json.dumps({"historico": [], "mensagem_atual": message},
                                   ensure_ascii=False),
                        is_cancelled=cancelled, allow_tools=False,
                    )
                    if cancelled():
                        return ChatReply(
                            "Solicitação cancelada.",
                            AgentOutcome(False, error_code="CANCELLED"),
                        )
                    if (retry.success and retry.content and retry.tool_result is None
                            and not stale(retry.content)):
                        outcome = retry
                        reply = self._describe(outcome)
                    else:
                        outcome = AgentOutcome(
                            False, error="O modelo local não produziu uma resposta "
                                         "nova. Tente outra pergunta ou verifique o Ollama.",
                            error_code="STALE_REPLY",
                        )
                        reply = outcome.error
            if (outcome.success and not self._closed.is_set()
                    and not self._cancelled.is_set()):
                self.history.append((
                    message[:self.MAX_CONTEXT_ITEM],
                    reply[:self.MAX_CONTEXT_ITEM],
                ))
                self.history = self.history[-self.MAX_TURNS:]
                self._previous_was_advisory = advisory_only
                with self._archive_lock:
                    if (epoch == self._archive_epoch and self._archive is not None
                            and outcome.tool_result is None and not cancelled()):
                        try:
                            self._archive.append(message, reply)
                            self.last_archive_error = None
                        except ChatArchiveError:
                            self.last_archive_error = (
                                "Não foi possível salvar esta conversa no disco local."
                            )
            return ChatReply(reply, outcome)

    def note_visual(self, question: str, description: str) -> None:
        """Keep only bounded ephemeral text from a user-authorized vision reply.

        Image bytes are never retained; this text permits follow-up questions.
        """
        if not isinstance(question, str) or not isinstance(description, str):
            raise ValueError("Contexto visual inválido.")
        with self._lock:
            if self._closed.is_set():
                return
            self.history.append((
                ("[Análise visual autorizada] " + question)[:self.MAX_CONTEXT_ITEM],
                ("[Descrição visual local, não verificada] " + description)[:self.MAX_CONTEXT_ITEM],
            ))
            self.history = self.history[-self.MAX_TURNS:]

    @classmethod
    def _describe(cls, outcome: AgentOutcome) -> str:
        if outcome.content:
            return outcome.content
        result = outcome.tool_result
        if result is None:
            return outcome.error or "Não foi possível concluir a solicitação."
        if not result.success:
            return f"{action_label(result.tool_name)}: {result.error}"
        data = result.data
        if result.tool_name == "create_directory" and isinstance(data, dict):
            return f"Pasta criada: {data['path']}"
        if result.tool_name == "launch_application" and isinstance(data, dict):
            return f"Solicitei a abertura de {data['application']} no desktop."
        if result.tool_name == "open_default_browser" and isinstance(data, dict):
            return f"Solicitei a abertura do navegador padrão ({data['browser_id']})."
        if result.tool_name in {"edit_image_local", "image_geometry_local", "create_graphic_local", "craft_convert_local", "pdf_extract_pages_local", "pdf_combine_local", "pdf_organize_local", "pdf_render_local"} and isinstance(data, dict):
            return f"Arquivo criado no computador: {data['path']}"
        if result.tool_name == "image_colors_local" and isinstance(data, dict):
            return (f"Imagem com {data['width']} por {data['height']} pixels. "
                    f"Luminosidade média: {data['brightness']} de 255; "
                    f"{data['dark_percent']}% de pixels escuros e "
                    f"{data['light_percent']}% de pixels claros.")
        if result.tool_name == "system_info" and isinstance(data, dict):
            parts = [
                f"Sistema operacional: {data.get('system', 'desconhecido')}",
                f"Kernel: {data.get('release', 'desconhecido')}",
                f"Arquitetura: {data.get('machine', 'desconhecida')}",
                f"Python: {data.get('python', 'desconhecido')}",
            ]
            return "Informações deste computador:\n" + "\n".join(parts)
        if result.tool_name == "terminal_sandbox" and isinstance(data, dict):
            output = "".join(str(data.get(key) or "") for key in ("stdout", "stderr"))
        else:
            output = json.dumps(data, ensure_ascii=False, default=str)
        if len(output) > cls.MAX_DISPLAY:
            output = output[:cls.MAX_DISPLAY] + "\n… saída abreviada."
        return f"Ação concluída: {action_label(result.tool_name)}.\n{output}" if output else (
            f"Ação concluída: {action_label(result.tool_name)}."
        )
