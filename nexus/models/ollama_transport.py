import json
import socket
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
from threading import Event, Thread
from urllib.parse import urlsplit
from time import monotonic
from json import JSONDecodeError
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from nexus.config.local_endpoint import (
    normalize_local_http_origin,
)


class OllamaTransportError(RuntimeError):
    """
    Erro base do transporte Ollama.
    """


class OllamaUnavailableError(OllamaTransportError):
    """
    O servidor Ollama não pôde ser alcançado.
    """


class OllamaTimeoutError(OllamaTransportError):
    """
    A requisição ao Ollama excedeu o timeout.
    """


class OllamaHTTPError(OllamaTransportError):
    """Ollama local returned HTTP failure without exposing private response data."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class OllamaInvalidJSONError(OllamaTransportError):
    """O Ollama respondeu com JSON inválido."""


class OllamaCancelledError(OllamaTransportError):
    """A streamed response was interrupted before completion."""


class OllamaTransport:
    """
    Transporte HTTP para a API local do Ollama.
    """

    MAX_CHAT_RESPONSE_BYTES = 8 * 1024 * 1024
    MAX_STREAM_BYTES = 128 * 1024
    MAX_STREAM_LINE_BYTES = 4096
    MAX_STREAM_TEXT_CHARS = 8192

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        opener=urlopen,
    ) -> None:
        self.base_url = normalize_local_http_origin(
            base_url
        )
        self.opener = opener

    def chat(
        self,
        *,
        payload,
        timeout: float,
    ):
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with self.opener(
                request,
                timeout=timeout,
            ) as response:
                body = response.read(self.MAX_CHAT_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            raise OllamaHTTPError(
                f"Ollama respondeu HTTP {exc.code}",
                status_code=exc.code,
            ) from exc
        except TimeoutError as exc:
            raise OllamaTimeoutError(
                "timeout ao acessar o Ollama"
            ) from exc
        except URLError as exc:
            if isinstance(
                exc.reason,
                TimeoutError,
            ):
                raise OllamaTimeoutError(
                    "timeout ao acessar o Ollama"
                ) from exc

            raise OllamaUnavailableError(
                "Ollama indisponível"
            ) from exc

        except (HTTPException, OSError) as exc:
            raise OllamaUnavailableError("Comunicação com o Ollama interrompida.") from exc

        if len(body) > self.MAX_CHAT_RESPONSE_BYTES:
            raise OllamaInvalidJSONError("Resposta do Ollama excedeu o limite de tamanho")

        try:
            return json.loads(
                body.decode("utf-8")
            )
        except (
            UnicodeDecodeError,
            JSONDecodeError,
        ) as exc:
            raise OllamaInvalidJSONError(
                "Ollama retornou JSON inválido"
            ) from exc

    def chat_stream(self, *, payload, timeout: float, on_partial, is_cancelled):
        """Read bounded Ollama chat NDJSON."""
        return self._stream(payload=payload, timeout=timeout, on_partial=on_partial,
                            is_cancelled=is_cancelled, generate=False)

    def generate_stream(self, *, payload, timeout: float, on_partial, is_cancelled):
        """Use the model's native completion template and normalize response."""
        return self._stream(payload=payload, timeout=timeout, on_partial=on_partial,
                            is_cancelled=is_cancelled, generate=True)

    @contextmanager
    def _stream_response(self, request, timeout, deadline, is_cancelled):
        """Interrupt a blocked header or body read on this request only."""
        if self.opener is not urlopen:
            with self.opener(request, timeout=timeout) as response:
                yield response
            return

        origin = urlsplit(self.base_url)
        client = HTTPConnection(origin.hostname, origin.port, timeout=timeout)
        finished = Event()
        interrupted = Event()
        try:
            client.connect()
            connection = client.sock

            def watch():
                while not finished.wait(0.05):
                    if is_cancelled() or monotonic() >= deadline:
                        interrupted.set()
                        try:
                            connection.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass  # The response already closed its own socket.
                        return

            monitor = Thread(target=watch, name="nexus-stream-watch", daemon=True)
            monitor.start()
            try:
                if is_cancelled():
                    raise OllamaCancelledError("Solicitação cancelada.")
                client.request("POST", request.selector, body=request.data,
                               headers={"Content-Type": "application/json", "Connection": "close"})
                with client.getresponse() as response:
                    if not 200 <= response.status < 300:
                        raise OllamaHTTPError(f"Ollama respondeu HTTP {response.status}",
                                              status_code=response.status)
                    yield response
            except (HTTPException, OSError, OllamaInvalidJSONError) as exc:
                if is_cancelled():
                    raise OllamaCancelledError("Solicitação cancelada.") from exc
                if interrupted.is_set() or monotonic() >= deadline:
                    raise OllamaTimeoutError("timeout ao acessar o Ollama") from exc
                if isinstance(exc, HTTPException):
                    raise OllamaUnavailableError("Fluxo HTTP interrompido.") from exc
                raise
            finally:
                finished.set()
                monitor.join()
        finally:
            client.close()

    def _stream(self, *, payload, timeout, on_partial, is_cancelled, generate):
        endpoint = "/api/generate" if generate else "/api/chat"
        request = Request(
            f"{self.base_url}{endpoint}",
            data=json.dumps({**payload, "stream": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        chunks = []
        next_preview = 0.0
        published_chars = 0
        characters = total_bytes = 0
        deadline = monotonic() + timeout
        try:
            if is_cancelled():
                raise OllamaCancelledError("Solicitação cancelada.")
            with self._stream_response(request, timeout, deadline, is_cancelled) as response:
                # A socket timeout applies separately to each read.
                # Bound subsequent reads by the time left after model loading.
                raw = getattr(getattr(response, "fp", None), "raw", None)
                connection = getattr(raw, "_sock", None)
                while True:
                    if is_cancelled():
                        raise OllamaCancelledError("Solicitação cancelada.")
                    remaining = deadline - monotonic()
                    if remaining <= 0:
                        raise OllamaTimeoutError("timeout ao acessar o Ollama")
                    if connection is not None:
                        connection.settimeout(remaining)
                    line = response.readline(self.MAX_STREAM_LINE_BYTES + 1)
                    if is_cancelled():
                        raise OllamaCancelledError("Solicitação cancelada.")
                    now = monotonic()
                    if now >= deadline:
                        raise OllamaTimeoutError("timeout ao acessar o Ollama")
                    if not line:
                        raise OllamaInvalidJSONError("Fluxo do Ollama terminou sem conclusão")
                    total_bytes += len(line)
                    if (len(line) > self.MAX_STREAM_LINE_BYTES
                            or total_bytes > self.MAX_STREAM_BYTES or not line.endswith(b"\n")):
                        raise OllamaInvalidJSONError("Fluxo do Ollama excedeu o limite")
                    try:
                        frame = json.loads(line.decode("utf-8"))
                    except (UnicodeDecodeError, JSONDecodeError) as exc:
                        raise OllamaInvalidJSONError("Ollama retornou fluxo inválido") from exc
                    if not isinstance(frame, dict):
                        raise OllamaInvalidJSONError("Ollama retornou fluxo inválido")
                    if generate:
                        chunk = frame.get("response")
                    else:
                        if not isinstance(frame.get("message"), dict):
                            raise OllamaInvalidJSONError("Ollama retornou fluxo inválido")
                        chunk = frame["message"].get("content")
                    if type(chunk) is not str:
                        raise OllamaInvalidJSONError("Ollama retornou texto inválido")
                    characters += len(chunk)
                    if characters > self.MAX_STREAM_TEXT_CHARS:
                        raise OllamaInvalidJSONError("Resposta de texto excedeu o limite")
                    if chunk:
                        chunks.append(chunk)
                    if is_cancelled():
                        raise OllamaCancelledError("Solicitação cancelada.")
                    if frame.get("done") is True:
                        text = "".join(chunks)
                        if characters > published_chars:
                            on_partial(text)
                        return {**frame, "message": {"content": text}}
                    # Match the desktop poll interval. Joining on every token
                    # repeatedly copies a growing response during fast bursts.
                    if chunk and (published_chars == 0 or now >= next_preview):
                        preview = "".join(chunks)
                        # Retain the published prefix once instead of keeping
                        # every token object alive until the final frame.
                        chunks[:] = [preview]
                        on_partial(preview)
                        published_chars = characters
                        next_preview = now + 0.080
        except HTTPError as exc:
            raise OllamaHTTPError(f"Ollama respondeu HTTP {exc.code}", status_code=exc.code) from exc
        except TimeoutError as exc:
            raise OllamaTimeoutError("timeout ao acessar o Ollama") from exc
        except OSError as exc:
            if isinstance(getattr(exc, "reason", None), TimeoutError):
                raise OllamaTimeoutError("timeout ao acessar o Ollama") from exc
            raise OllamaUnavailableError("Ollama indisponível") from exc

    def list_models(self, *, timeout: float = 5.0) -> list[str]:
        """Read installed Ollama model names on loopback only (no pulls)."""
        models = self._local_model_entries(timeout=timeout)
        return [
            entry["name"] for entry in models
            if isinstance(entry, dict) and isinstance(entry.get("name"), str)
        ]

    def model_size(self, name: str, *, timeout: float = 5.0) -> int:
        """Read the installed model's disk size (a conservative RAM hint)."""
        for entry in self._local_model_entries(timeout=timeout):
            if isinstance(entry, dict) and entry.get("name") == name:
                size = entry.get("size")
                if type(size) is int and 0 < size <= 1 << 50:
                    return size
                break
        raise OllamaInvalidJSONError("Tamanho do modelo local indisponível.")

    def _local_model_entries(self, *, timeout: float) -> list:
        request = Request(f"{self.base_url}/api/tags", method="GET")
        try:
            with self.opener(request, timeout=timeout) as response:
                raw = response.read(512 * 1024 + 1)
        except HTTPError as exc:
            raise OllamaHTTPError(f"Ollama respondeu HTTP {exc.code}", status_code=exc.code) from exc
        except (HTTPException, TimeoutError, URLError, OSError) as exc:
            raise OllamaUnavailableError("Ollama local indisponível.") from exc
        if len(raw) > 512 * 1024:
            raise OllamaInvalidJSONError("Lista de modelos excedeu o limite.")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, JSONDecodeError) as exc:
            raise OllamaInvalidJSONError("Resposta dos modelos é inválida.") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
            raise OllamaInvalidJSONError("Ollama não retornou a lista de modelos.")
        return payload["models"]
