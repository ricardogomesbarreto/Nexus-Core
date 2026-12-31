import json
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from nexus.models.ollama_transport import (
    OllamaCancelledError, OllamaTimeoutError, OllamaTransport, OllamaInvalidJSONError,
)


@pytest.fixture
def stream_server():
    stalled = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            mode = json.loads(self.rfile.read(int(self.headers['Content-Length'])))['model']
            if mode != 'headers':
                self.send_response(200)
                self.end_headers()
                if mode == "interrupted":
                    self.wfile.write(b'{"message":{"content":"parte"},"response":"parte","done":false}\n')
                    return
                if mode == 'normal':
                    self.wfile.write(b'{"done":true,"message":{"content":"OK"},"response":"OK"}\n')
                    return
                self.wfile.write(b'{"message":')
                self.wfile.flush()
            stalled.set()
            self.connection.settimeout(5)
            try:
                self.connection.recv(1)
            except OSError:
                pass

    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.02,))
        thread.start()
        try:
            yield OllamaTransport(base_url=f'http://127.0.0.1:{server.server_port}'), stalled
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize('method', ['chat_stream', 'generate_stream'])
@pytest.mark.parametrize('mode', ['headers', 'partial'])
def test_cancel_blocked_read_and_reuse(stream_server, method, mode):
    transport, stalled = stream_server
    cancel = threading.Event()
    previews = []

    def call(model):
        return getattr(transport, method)(
            payload={'model': model}, timeout=5,
            on_partial=previews.append if model == mode else lambda _: None,
            is_cancelled=cancel.is_set if model == mode else lambda: False,
        )['message']['content']

    with ThreadPoolExecutor(1) as pool:
        pending = pool.submit(call, mode)
        assert stalled.wait(2)
        assert call('normal') == 'OK'
        cancel.set()
        with pytest.raises(OllamaCancelledError):
            pending.result(timeout=1)
    assert not previews
    assert call('normal') == 'OK'
    assert not any(t.name == 'nexus-stream-watch' for t in threading.enumerate())


@pytest.mark.parametrize('mode', ['headers', 'partial'])
def test_blocked_read_expires(stream_server, mode):
    transport, stalled = stream_server
    with pytest.raises(OllamaTimeoutError):
        transport.chat_stream(payload={'model': mode}, timeout=0.25,
                              on_partial=pytest.fail, is_cancelled=lambda: False)
    assert stalled.is_set()


@pytest.mark.parametrize("method", ["chat_stream", "generate_stream"])
def test_reuse_after_midstream_disconnect_rc66(stream_server, method):
    transport, _ = stream_server
    seen = []
    send = getattr(transport, method)
    options = dict(timeout=2, on_partial=seen.append, is_cancelled=lambda: False)
    with pytest.raises(OllamaInvalidJSONError):
        send(payload={"model": "interrupted"}, **options)
    assert seen == ["parte"]
    response = send(payload={"model": "normal"}, **options)
    assert response["message"]["content"] == "OK"
    assert seen == ["parte", "OK"]
    assert not any(t.name == "nexus-stream-watch" for t in threading.enumerate())
