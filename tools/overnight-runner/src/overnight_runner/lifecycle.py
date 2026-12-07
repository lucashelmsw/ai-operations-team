"""Model/server lifecycle for an OpenAI-compatible local server (defaults: LM Studio's `lms` CLI)."""

import logging
import subprocess
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from .log import log_event


@dataclass
class LifecycleConfig:
    base_url: str = "http://localhost:1234/v1"
    server_start: List[str] = field(default_factory=lambda: ["lms", "server", "start"])
    server_stop: List[str] = field(default_factory=lambda: ["lms", "server", "stop"])
    load: List[str] = field(default_factory=lambda: ["lms", "load", "{model}"])
    unload: List[str] = field(default_factory=lambda: ["lms", "unload", "--all"])
    command_timeout_seconds: float = 600.0
    manage_server: bool = True  # False: assume the server is already running, only load/unload

    @classmethod
    def from_dict(cls, data: Optional[Dict]):
        data = data or {}
        unknown = set(data) - set(cls.__dataclass_fields__)
        if unknown:
            raise ValueError(f"unknown server settings: {sorted(unknown)}")
        return cls(**data)


def _default_run(cmd, timeout):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


class ModelLifecycle:
    """Starts the server and loads models lazily; ``shutdown`` always unloads and stops."""

    def __init__(self, config: Optional[LifecycleConfig] = None,
                 run: Callable = _default_run):
        self.config = config or LifecycleConfig()
        self._run = run
        self.server_running = False
        self.loaded_model: Optional[str] = None

    def _exec(self, template: List[str], **fmt) -> bool:
        cmd = [part.format(**fmt) for part in template]
        try:
            proc = self._run(cmd, self.config.command_timeout_seconds)
        except Exception as exc:
            log_event(logging.ERROR, "lifecycle_command_error", cmd=cmd, error=str(exc))
            return False
        ok = getattr(proc, "returncode", 0) == 0
        log_event(logging.INFO if ok else logging.ERROR, "lifecycle_command", cmd=cmd, ok=ok)
        return ok

    def ensure_ready(self, model: str) -> None:
        """Start the server if needed and make sure ``model`` is the loaded one."""
        if self.config.manage_server and not self.server_running:
            # mark first so shutdown() cleans up even if start half-succeeded
            self.server_running = True
            if not self._exec(self.config.server_start):
                raise RuntimeError("could not start the local model server")
        if self.loaded_model != model:
            if self.loaded_model is not None:
                self._exec(self.config.unload)
                self.loaded_model = None
            self.loaded_model = model  # mark first: a failed load may still hold memory
            if not self._exec(self.config.load, model=model):
                raise RuntimeError(f"could not load model {model!r}")

    def shutdown(self) -> None:
        """Unload everything and stop the server. Never raises."""
        if self.loaded_model is not None or self.server_running:
            self._exec(self.config.unload)
            self.loaded_model = None
        if self.server_running and self.config.manage_server:
            self._exec(self.config.server_stop)
        self.server_running = False
