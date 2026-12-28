"""Local Ollama HTTP client with streaming, model discovery, and graceful offline handling."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Iterator

logger = logging.getLogger("jarvis.brain.ollama")


class OllamaUnavailableError(RuntimeError):
    """Raised when the local Ollama server or requested model cannot be reached."""


@dataclass
class OllamaStatus:
    reachable: bool
    host: str
    models: list[str] = field(default_factory=list)
    active_model_available: bool = False
    error: str = ""


class OllamaClient:
    """Zero-paid-API client for local Ollama inference (Qwen, Llama, etc.)."""

    def __init__(
        self,
        host: str = "http://127.0.0.1:11434",
        model: str = "qwen2.5:7b",
        fallback_model: str = "llama3.2:3b",
        timeout_sec: int = 90,
        temperature: float = 0.3,
    ) -> None:
        self.host = host.rstrip("/")
        self.model = model
        self.fallback_model = fallback_model
        self.timeout_sec = timeout_sec
        self.temperature = temperature

    def check_status(self) -> OllamaStatus:
        """Probe local Ollama daemon and list installed models."""
        try:
            models = self.list_models()
            available = self._match_model(models, self.model) is not None or (
                bool(self.fallback_model) and self._match_model(models, self.fallback_model) is not None
            )
            return OllamaStatus(
                reachable=True,
                host=self.host,
                models=models,
                active_model_available=available,
            )
        except OllamaUnavailableError as exc:
            return OllamaStatus(reachable=False, host=self.host, error=str(exc))

    def list_models(self) -> list[str]:
        url = f"{self.host}/api/tags"
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise OllamaUnavailableError(
                f"Ollama is not reachable at {self.host}. Start Ollama and try again ({exc.reason})."
            ) from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise OllamaUnavailableError(f"Failed to query Ollama models: {exc}") from exc

        raw_models = payload.get("models", [])
        return [str(m.get("name", "")) for m in raw_models if m.get("name")]

    def resolve_model(self) -> str:
        """Select primary model if installed, otherwise fallback model."""
        models = self.list_models()
        if not models:
            raise OllamaUnavailableError(
                f"Ollama is running, but no models are installed. Run: ollama pull {self.model}"
            )
        primary = self._match_model(models, self.model)
        if primary:
            return primary
        fallback = self._match_model(models, self.fallback_model)
        if fallback:
            logger.warning("Primary model '%s' missing; using fallback '%s'", self.model, fallback)
            return fallback
        raise OllamaUnavailableError(
            f"Model '{self.model}' is not installed. Available: {', '.join(models)}. "
            f"Install with: ollama pull {self.model}"
        )

    @staticmethod
    def _match_model(installed: list[str], target: str) -> str | None:
        if not target:
            return None
        t = target.lower()
        for name in installed:
            if name.lower() == t:
                return name
        base = t.split(":")[0]
        for name in installed:
            if name.lower().split(":")[0] == base:
                return name
        return None

    def chat(
        self,
        messages: list[dict[str, str]],
        stream_callback: Callable[[str], None] | None = None,
        temperature: float | None = None,
        format_json: bool = False,
        cancel_check: Callable[[], bool] | None = None,
    ) -> str:
        """Send chat messages to Ollama and return the full assistant response."""
        model_name = self.resolve_model()
        body: dict[str, Any] = {
            "model": model_name,
            "messages": messages,
            "stream": bool(stream_callback),
            "options": {"temperature": self.temperature if temperature is None else temperature},
        }
        if format_json:
            body["format"] = "json"

        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            f"{self.host}/api/chat",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                if not stream_callback:
                    payload = json.loads(resp.read().decode("utf-8"))
                    return str(payload.get("message", {}).get("content", "")).strip()

                chunks: list[str] = []
                for raw_line in self._iter_lines(resp):
                    if cancel_check and cancel_check():
                        break
                    if not raw_line:
                        continue
                    try:
                        event = json.loads(raw_line)
                    except json.JSONDecodeError:
                        continue
                    token = str(event.get("message", {}).get("content", ""))
                    if token:
                        chunks.append(token)
                        stream_callback(token)
                    if event.get("done"):
                        break
                return "".join(chunks).strip()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")[:300]
            raise OllamaUnavailableError(f"Ollama returned HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise OllamaUnavailableError(
                f"Lost connection to Ollama at {self.host}: {exc.reason}"
            ) from exc
        except OSError as exc:
            raise OllamaUnavailableError(f"Ollama request timed out or failed: {exc}") from exc

    @staticmethod
    def _iter_lines(resp: Any) -> Iterator[str]:
        while True:
            line = resp.readline()
            if not line:
                break
            yield line.decode("utf-8", errors="ignore").strip()
