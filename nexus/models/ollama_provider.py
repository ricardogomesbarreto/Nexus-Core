import math
import json
import re
import logging
from dataclasses import replace
from time import monotonic, sleep
from collections.abc import Mapping

from nexus.models.resource_budget import effective_cpu_capacity
from nexus.models.contracts import (
    ModelProtocolError,
    ModelProviderError,
    ModelProviderTimeoutError,
    ModelProviderUnavailableError,
    ModelProviderResourceError,
    ModelRequest,
    ModelResponse,
    ModelValidationError,
)
from nexus.models.ollama_transport import (
    OllamaHTTPError,
    OllamaInvalidJSONError,
    OllamaTimeoutError,
    OllamaTransportError,
    OllamaUnavailableError,
    OllamaCancelledError,
)


def _validate_non_blank_text(
    field_name: str,
    value: str,
) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ModelValidationError(
            f"{field_name} deve ser texto não vazio"
        )


def _validate_positive_number(
    field_name: str,
    value: float,
) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value <= 0
    ):
        raise ModelValidationError(
            f"{field_name} deve ser um número finito "
            "maior que zero"
        )


def _technical_context(question: str) -> str:
    """Short offline glossary, selected only from the current user turn."""
    if len(question) > 320:
        return ""
    terms = set(re.findall(r"\w+", question.casefold()))
    if terms & {"git", "github", "gitlab"}:
        glossary = (
            ({"issue", "issues"}, "Issue: registro de problema, tarefa ou melhoria."),
            ({"tag", "tags"}, "Tag Git: referência que identifica um commit, geralmente para marcar uma versão."),
            ({"label", "labels"}, "Label: rótulo para classificar issues e pull requests."),
            ({"branch", "branches"}, "Branch: referência móvel à ponta de uma linha de desenvolvimento."),
            ({"pull", "pr"}, "Pull request: proposta de integração de mudanças para revisão."),
            ({"commit", "commits"}, "Commit: registro de um estado do projeto e seu histórico de origem."),
        )
        return " ".join(note for names, note in glossary if names & terms)
    if "dns" in terms:
        return ("DNS: resolução de nomes de domínio. Registros A e AAAA associam "
                "nomes a endereços IP. A hospedagem dos arquivos cabe ao servidor web.")
    return ""


def _conversation_messages(request, context_limit):
    """Use native roles for bounded, read-only desktop conversation."""
    current = {"role": "user", "content": request.prompt}
    if not request.concise_if_compact or request.json_mode or request.writing_context:
        return [current]
    try:
        envelope = json.loads(request.prompt)
    except (ValueError, TypeError):
        return [current]
    if (not isinstance(envelope, dict)
            or not isinstance(envelope.get("mensagem_atual"), str)
            or not envelope["mensagem_atual"].strip()):
        return [current]
    question = envelope["mensagem_atual"]
    current = {"role": "user", "content": question}
    standalone = re.match(r"^(?:o que (?:é|e) (?:um |uma |o |a )?|defina |qual (?:é|e) a diferença entre )", question.strip(), re.I)
    reference = re.search(r"\b(?:isso|isto|esse|essa|esses|essas|anterior|mencionad[oa]|acima)\b", question, re.I)
    if standalone and not reference:
        return [current]
    history = envelope.get("historico")
    if not isinstance(history, list):
        return [current]
    # Conservative character budget for history, not exact token accounting.
    remaining = max(0, min(1200, context_limit - 384 - len(question)))
    messages = []
    for turn in reversed(history[-2:]):
        if not isinstance(turn, dict):
            continue
        user, assistant = turn.get("usuario"), turn.get("assistente")
        if not isinstance(user, str) or not isinstance(assistant, str):
            continue
        if not user.strip() or not assistant.strip():
            continue
        if len(user) + len(assistant) > remaining:
            # Keep the most recent subject for follow-ups on compact devices.
            # Never shorten the current question or splice in an older turn.
            if messages or remaining < 96:
                break
            user = user[:max(remaining // 2, remaining - len(assistant))]
            available = remaining - len(user)
            if len(assistant) > available:
                assistant = assistant[:available - 1].rstrip() + "…"
        remaining -= len(user) + len(assistant)
        messages[0:0] = [{"role": "user", "content": user},
                         {"role": "assistant", "content": assistant}]
    return [*messages, current]


class OllamaProvider:
    """
    Provider de modelos do Nexus Core para o runtime
    local Ollama.

    Traduz o contrato genérico do Nexus para o protocolo
    Ollama e converte a resposta do backend para
    ModelResponse.
    """

    def __init__(
        self,
        *,
        model: str,
        transport,
        timeout: float = 120.0,
    ) -> None:
        _validate_non_blank_text(
            "model",
            model,
        )

        _validate_positive_number(
            "timeout",
            timeout,
        )

        self.model = model
        self.transport = transport
        self.timeout = timeout
        self._compact_expiry = 0.0
        self.fallback_model = None

    @property
    def provider_id(self) -> str:
        return "ollama"

    def generate(
        self,
        request: ModelRequest,
    ) -> ModelResponse:
        return self._generate(request)

    def generate_stream(self, request: ModelRequest, *, on_partial,
                        is_cancelled) -> ModelResponse:
        """Stream only plain conversational replies; caller decides eligibility."""
        if request.json_mode:
            raise ModelValidationError("Streaming não aceita propostas de ferramentas.")
        return self._generate(request, on_partial=on_partial, is_cancelled=is_cancelled)

    def _compact_keep_alive(self, budget, *, streaming, is_cancelled, model=None):
        size_query = getattr(self.transport, "model_size", None)
        if not callable(size_query):
            if budget.text_memory_low():
                raise ModelProviderResourceError("Memória livre insuficiente para iniciar o modelo local.")
            return "0s"
        try:
            size = size_query(model or self.model)
        except OllamaTransportError as exc:
            raise ModelProviderResourceError(
                "Não foi possível verificar o tamanho do modelo local."
            ) from exc
        if type(size) is not int or size <= 0:
            raise ModelProviderResourceError("Tamanho do modelo inválido.")
        size_mib = (size + 1024**2 - 1) // 1024**2
        required = max(1024, size_mib + 512)
        # Even keep_alive=0s can return before the runner releases its pages.
        # Wait only after our own recent inference, on the worker; never
        # discount resident weights or bypass the cold-load guard.
        deadline = min(self._compact_expiry, monotonic() + 5)
        while True:
            if is_cancelled and is_cancelled():
                raise ModelProviderError("Solicitação cancelada.")
            available = budget.available_now_mib()
            if available is not None and available >= required:
                return "4s" if streaming and available >= size_mib + 1536 else "0s"
            remaining = deadline - monotonic()
            if available is None or remaining <= 0:
                raise ModelProviderResourceError(
                    "O modelo local não cabe com segurança na memória disponível "
                    f"para o perfil {budget.mode} (disponível: {available if available is not None else 'desconhecida'} MiB; "
                    f"mínimo estimado: {required} MiB). Libere RAM ou configure um modelo menor."
                )
            sleep(min(0.1, remaining))

    def _generate(self, request: ModelRequest, *, on_partial=None,
                  is_cancelled=None) -> ModelResponse:
        if not isinstance(request, ModelRequest):
            raise ModelValidationError(
                "request deve ser ModelRequest"
            )

        budget = getattr(self, "resource_budget", None)
        messages = []

        if request.system_prompt is not None:
            messages.append(
                {
                    "role": "system",
                    "content": (request.system_prompt + "\nPergunta simples: responda em 1 a 2 frases, até 35 palavras, sem repetir a pergunta. Se pedirem detalhes, explique o necessário."
                                if budget is not None and (budget.mode == "eco" or budget.compact)
                                and request.concise_if_compact and not request.json_mode
                                and not request.writing_context
                                else request.system_prompt),
                }
            )

        if request.concise_if_compact and not request.json_mode and not request.writing_context:
            identity = (
                "Você é o NEXUS CORE, assistente pessoal de inteligência artificial "
                "local para Linux, desenvolvido pelo Professor Ricardo Barreto. "
                "Não atribua a autoria do aplicativo a uma empresa ou ao criador do modelo. "
                "Auxilie por texto, voz e visão conforme os recursos disponíveis. "
                "Não afirme ter capacidades ou memórias que não estejam disponíveis."
            )
            if messages:
                messages[0]["content"] = identity + "\n" + messages[0]["content"]
            else:
                messages.append({"role": "system", "content": identity})

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": request.think,
            "options": {
                "num_ctx": request.context_length,
                "temperature": request.temperature,
            },
        }
        if request.json_mode:
            payload["format"] = request.response_schema or "json"
        if request.max_output_tokens is not None:
            payload["options"]["num_predict"] = request.max_output_tokens
        if budget is not None:
            # Balanced mode must not bypass admission on a busy 8 GB machine.
            # The default text fallback is local-only, never used for JSON
            # tool proposals, and never retries a partially generated reply.
            guarded = budget.mode == "eco" or budget.compact or callable(getattr(self.transport, "model_size", None))
            if guarded:
                try:
                    lease = self._compact_keep_alive(
                        budget, streaming=on_partial is not None, is_cancelled=is_cancelled,
                    )
                except ModelProviderResourceError as primary_error:
                    logging.getLogger("nexus.models").info("Admissão do modelo principal: %s", primary_error)
                    if (not self.fallback_model or self.fallback_model == self.model
                            or request.json_mode or request.think):
                        raise
                    if is_cancelled and is_cancelled():
                        raise ModelProviderError("Solicitação cancelada.") from primary_error
                    candidates = (self.fallback_model,)
                    if self.fallback_model == "qwen2.5:1.5b":
                        candidates += ("qwen3:0.6b",)
                    for candidate in candidates:
                        if candidate == self.model:
                            continue
                        if is_cancelled and is_cancelled():
                            raise ModelProviderError("Solicitação cancelada.") from primary_error
                        try:
                            lease = self._compact_keep_alive(
                                budget, streaming=False, is_cancelled=is_cancelled,
                                model=candidate,
                            )
                        except ModelProviderResourceError:
                            continue
                        payload["model"] = candidate
                        break
                    else:
                        raise primary_error
                    # Keep the fallback bounded even when normal mode was chosen.
                    budget = replace(budget, mode="eco", num_thread=min(budget.num_thread, 2),
                                     text_context=min(budget.text_context, 768),
                                     text_predict=min(budget.text_predict, 128))
                    logging.getLogger("nexus.models").info(
                        "Modelo de texto leve selecionado por memória: %s", payload["model"])
                payload["keep_alive"] = lease
            else:
                if budget.text_memory_low():
                    raise ModelProviderResourceError("Memória livre insuficiente para iniciar o modelo local.")
                payload["keep_alive"] = budget.text_keep_alive()
            # Bounded to avoid thermal load and simultaneous large models.
            payload["options"].update(budget.text_options(
                request.context_length, request.max_output_tokens,
            ))
            # Use both allowed workers when the effective CPU quota permits.
            # Retain a one-worker path on single-core or fractional quotas.
            # The independent UI latency gate must still pass.
            if (budget.compact and on_partial is not None
                    and request.concise_if_compact and not request.writing_context
                    and not request.json_mode):
                payload["options"]["num_thread"] = min(
                    budget.num_thread, effective_cpu_capacity(), 2
                )
            if request.writing_context and (budget.mode == "eco" or budget.compact):
                # Only short explicit writing requests. Retain the existing
                # threads, batch, keepalive and memory admission policy.
                payload["options"]["num_ctx"] = min(request.context_length, 1536)
                payload["options"]["num_predict"] = min(request.max_output_tokens or 192, 192)

        if (payload["model"] == "qwen2.5:1.5b" and request.concise_if_compact
                and not request.json_mode and not request.writing_context):
            # Conservative sampling for the compact instruct model.
            # No change to tool proposals, writing or user data.
            payload["options"]["repeat_penalty"] = 1.10
            payload["options"]["temperature"] = min(request.temperature, 0.1)
        turns = _conversation_messages(request, payload["options"]["num_ctx"])
        if (messages and request.concise_if_compact and not request.json_mode
                and not request.writing_context):
            reference = _technical_context(turns[-1]["content"])
            if reference:
                messages[0]["content"] += "\nUse estes conceitos técnicos: " + reference
        if (messages and request.concise_if_compact and not request.json_mode
                and not request.writing_context):
            question = turns[-1]["content"]
            if re.search(r"\b(?:resuma|resumir|sintetize|sintetizar)\b", question, re.I) and re.search(
                    r"\b(?:anterior|última|ultima)\b", question, re.I):
                previous = next((turn["content"] for turn in reversed(turns[:-1])
                                 if turn["role"] == "assistant"), None)
                if previous:
                    messages[0]["content"] += (
                        "\nResuma somente a última mensagem do assistente no histórico. "
                        "Não repita a solicitação do usuário nem misture assuntos anteriores."
                    )
                    # Keep only the most recent complete exchange for this explicit reference.
                    turns = turns[-3:]
                else:
                    messages[0]["content"] += (
                        "\nNão há resposta anterior disponível no contexto. "
                        "Informe essa limitação sem inventar conteúdo."
                    )
        messages.extend(turns)
        try:
            if on_partial is None:
                raw_response = self.transport.chat(
                    payload=payload, timeout=request.timeout_seconds or self.timeout,
                )
            else:
                raw_response = self.transport.chat_stream(
                    payload=payload, timeout=request.timeout_seconds or self.timeout,
                    on_partial=on_partial, is_cancelled=is_cancelled,
                )

        except OllamaUnavailableError as exc:
            raise ModelProviderUnavailableError(
                "provider Ollama indisponível"
            ) from exc

        except OllamaTimeoutError as exc:
            raise ModelProviderTimeoutError(
                "provider Ollama excedeu o timeout"
            ) from exc

        except OllamaInvalidJSONError as exc:
            raise ModelProtocolError(
                "provider Ollama retornou protocolo inválido"
            ) from exc

        except OllamaHTTPError as exc:
            raise ModelProviderError(
                "provider Ollama retornou erro HTTP"
            ) from exc

        except (OllamaCancelledError, OllamaTransportError) as exc:
            raise ModelProviderError(
                "falha no transporte do provider Ollama"
            ) from exc

        finally:
            if budget is not None and payload.get("keep_alive") in ("0s", "4s"):
                # The unload is asynchronous, including zero-second leases.
                # Do not extend the window on admission failure (before try).
                self._compact_expiry = monotonic() + 5

        response = self._parse_response(raw_response)
        # Ollama durations are nanoseconds. Do not log prompts or answers.
        metrics = {}
        for name in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration"):
            value = raw_response.get(name)
            if type(value) is int and value >= 0:
                metrics[name + "_ms"] = round(value / 1_000_000, 2)
        if metrics:
            logging.getLogger("nexus.models").info(
                "inferência local modelo=%s threads=%s tokens_entrada=%s tokens_saida=%s métricas=%s",
                response.model, payload["options"].get("num_thread"),
                response.prompt_tokens, response.output_tokens, metrics,
            )
        return response

    @staticmethod
    def _parse_response(
        raw_response,
    ) -> ModelResponse:
        if not isinstance(raw_response, Mapping):
            raise ModelProtocolError(
                "provider retornou uma resposta inválida"
            )

        try:
            message = raw_response["message"]

            if not isinstance(message, Mapping):
                raise ModelProtocolError(
                    "provider retornou message inválido"
                )

            response = ModelResponse(
                content=message["content"],
                model=raw_response["model"],
                done=raw_response["done"],
                prompt_tokens=(
                    raw_response["prompt_eval_count"]
                ),
                output_tokens=(
                    raw_response["eval_count"]
                ),
                truncated=raw_response.get("done_reason") == "length",
            )

            if response.done is not True:
                raise ModelProtocolError(
                    "provider retornou resposta incompleta "
                    "para requisição não-streaming"
                )

        except ModelProtocolError:
            raise

        except (
            KeyError,
            TypeError,
            ModelValidationError,
        ) as exc:
            raise ModelProtocolError(
                "provider retornou uma resposta "
                "incompatível com o protocolo esperado"
            ) from exc

        return response
