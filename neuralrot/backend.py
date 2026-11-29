import http.client
import ipaddress
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from contextlib import closing
from urllib.parse import urlsplit

from .settings import MODELS, WINDOWS

MAX_LINE = 65536
MAX_REPLY = 2400
WINDOWS_ENDPOINT = "http://127.0.0.1:11434"
# Install the death signal before exec without using preexec_fn in a threaded app.
PARENT_GUARD = """
import ctypes, os, signal, sys
parent = int(sys.argv[1])
if ctypes.CDLL(None).prctl(1, signal.SIGTERM, 0, 0, 0) != 0 or os.getppid() != parent:
    sys.exit(1)
os.execv(sys.argv[2], sys.argv[2:])
"""


class BackendError(Exception):
    pass


class ModelMissing(BackendError):
    pass


class ServerUnavailable(BackendError):
    pass


class Ollama:
    def __init__(self, settings):
        self.settings = settings
        self.stats = {}
        self.output_limited = False
        self.process = None
        endpoint = settings.endpoint or (WINDOWS_ENDPOINT if WINDOWS else "")
        self.address = self.parse_endpoint(endpoint) if endpoint else None
        self.private = self.address is None
        self.executable = shutil.which("ollama") if self.private else None
        if self.private and self.executable is None:
            raise ValueError("Ollama executable missing from PATH")

    @staticmethod
    def parse_endpoint(value):
        url = urlsplit(value)
        host = url.hostname
        try:
            local = host is not None and (host == "localhost" or ipaddress.ip_address(host).is_loopback)
        except ValueError:
            local = False
        if (not local or url.scheme != "http" or url.username is not None or url.path not in ("", "/")
                or url.query or url.fragment):
            raise ValueError("endpoint must be a loopback HTTP URL")
        return ("127.0.0.1" if host == "localhost" else host, url.port or 80)

    def available(self, timeout=0.5):
        client = http.client.HTTPConnection(*self.address, timeout=timeout)
        try:
            client.request("GET", "/api/version")
            with client.getresponse() as response:
                return response.status == 200
        except (OSError, http.client.HTTPException):
            return False
        finally:
            client.close()

    def require_windows_server(self):
        if WINDOWS and not self.available():
            host, port = self.address
            raise ServerUnavailable(f"Ollama is unavailable at {host}:{port}. Start Ollama for Windows and try again.")

    def start(self):
        if not self.private or (self.process is not None and self.process.poll() is None):
            return
        self.close()
        MODELS.mkdir(parents=True, exist_ok=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.address = listener.getsockname()
        env = {key: value for key, value in os.environ.items() if not key.startswith("OLLAMA_")}
        env.update(
            HOME=str(MODELS.parent), OLLAMA_MODELS=str(MODELS),
            OLLAMA_HOST=f"{self.address[0]}:{self.address[1]}",
            OLLAMA_NO_CLOUD="1", OLLAMA_VULKAN="0",
            OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1", OLLAMA_MAX_QUEUE="1",
            CUDA_VISIBLE_DEVICES="-1", HIP_VISIBLE_DEVICES="-1", ROCR_VISIBLE_DEVICES="-1",
        )
        self.process = subprocess.Popen(
            [sys.executable, "-c", PARENT_GUARD, str(os.getpid()), self.executable, "serve"],
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def close(self):
        if self.process is None:
            return
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.process.pid, sig)
            except ProcessLookupError:
                break
            try:
                self.process.wait(timeout=1)
            except subprocess.TimeoutExpired:
                continue
            # The runner belongs to the same process group.
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            break
        self.process.wait()
        self.process = None

    def ready(self):
        if not self.private:
            return
        process = self.process
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if process is None or process.poll() is not None:
                break
            if self.available(0.4) and process.poll() is None:
                return
            time.sleep(0.12)
        raise BackendError("private Ollama did not start")

    def stream(self, route, payload, timeout, max_frames):
        conn = http.client.HTTPConnection(*self.address, timeout=timeout)
        deadline = time.monotonic() + timeout if route != "/api/pull" else float("inf")
        try:
            conn.request("POST", route, json.dumps(payload).encode(), {"Content-Type": "application/json"})
            with conn.getresponse() as response:
                if response.status != 200:
                    try:
                        detail = json.loads(response.read(4096)).get("error", response.reason)
                    except (ValueError, AttributeError):
                        detail = response.reason
                    failure = ModelMissing if route != "/api/pull" and response.status == 404 and "model" in str(detail) else BackendError
                    raise failure(str(detail)[:180])
                for _ in range(max_frames):
                    if time.monotonic() >= deadline:
                        raise BackendError("inference deadline exceeded")
                    line = response.readline(MAX_LINE + 1)
                    if not line:
                        return
                    if len(line) > MAX_LINE:
                        raise BackendError("oversized inference frame")
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise BackendError("invalid inference frame")
                    if event.get("error"):
                        raise BackendError(str(event["error"])[:180])
                    yield event
                raise BackendError("too many inference frames")
        except (OSError, ValueError, RecursionError, http.client.HTTPException) as error:
            raise BackendError(str(error)[:180]) from error
        finally:
            conn.close()

    def respond(self, messages, role, labels, rejected, *, token_limit=None, raw_prompt=None):
        settings = self.settings
        self.stats = {}
        self.output_limited = False
        tokens = min(settings.tokens, settings.explorer_tokens) if role == "explorer" else settings.tokens
        if token_limit is not None:
            tokens = min(tokens, token_limit)
        temperature = min(2, max(0, settings.temperature + (settings.surrealism - 0.5) * 0.6))
        if rejected and 0 < temperature < 1.65:
            temperature = min(1.65, temperature + rejected * 0.12)
        payload = {
            "model": settings.model, "think": False,
            "stream": True, "keep_alive": "90s",
            "options": {
                "num_gpu": 0, "num_thread": settings.threads, "num_ctx": settings.context,
                "num_predict": tokens, "temperature": temperature,
                "top_k": settings.top_k, "top_p": settings.top_p,
                "repeat_penalty": settings.repeat_penalty,
            },
        }
        chat = settings.format == "chat" and raw_prompt is None
        if raw_prompt is not None:
            route = "/api/generate"
            payload.update(prompt=raw_prompt, raw=True)
            payload["options"]["stop"] = ["\n\n\n", "<|im_end|>", "<|endoftext|>"]
        elif chat:
            route = "/api/chat"
            payload["messages"] = messages
        else:
            route = "/api/generate"
            peer, speaker = labels
            log = [messages[0]["content"], "", "=== I/O LOG ==="]
            for message in messages[1:]:
                label = speaker if message["role"] == "assistant" else peer
                log.append(f"{label}> {message['content']}")
            log.append(f"{speaker}>")
            payload.update(prompt="\n".join(log), raw=True)
            payload["options"]["stop"] = [f"\n{peer}>", f"\n{speaker}>", "\n\n\n", "<|im_end|>", "<|endoftext|>"]
        with_stream = self.stream(route, payload, settings.timeout, tokens * 4 + 64)
        with closing(with_stream) as frames:
            for frame in frames:
                if chat:
                    message = frame.get("message", {})
                    fragment = message.get("content", "") if isinstance(message, dict) else None
                else:
                    fragment = frame.get("response", "")
                if not isinstance(fragment, str):
                    raise BackendError("invalid message content")
                if fragment:
                    yield fragment
                if frame.get("done") is True:
                    self.stats = {key: frame[key] for key in ("eval_count", "prompt_eval_count")
                                  if type(frame.get(key)) is int and 0 <= frame[key] < 2**31}
                    reason = frame.get("done_reason")
                    self.output_limited = reason == "length" or (
                        reason is None and self.stats.get("eval_count", 0) >= tokens
                    )
                    return
        raise BackendError("carrier dropped before end of turn")

    def pull(self):
        self.require_windows_server()
        self.start()
        try:
            self.ready()
            status = None
            for frame in self.stream("/api/pull", {"model": self.settings.model, "stream": True}, 60, 100000):
                current = frame.get("status")
                if current != status:
                    status = current
                    print(status, flush=True)
            if status != "success":
                raise BackendError("model download ended before verification")
        finally:
            self.close()
