"""Executors do the actual work for one input file. Both honour a cancel event."""

import json
import os
import shlex
import subprocess
import tempfile
import threading
import time
from typing import Callable, List, Optional

import requests

from .jobs import Job, render_prompt
from .retry import RateLimitError, TransientError


class ThermalCut(Exception):
    """The call was cancelled by the thermal guard."""


def _atomic_write(path: str, text: str) -> None:
    path = os.path.expanduser(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def chat_stream(base_url: str, model: str, messages: List[dict], cancel: threading.Event,
                timeout: float = 600.0, api_key: Optional[str] = None,
                temperature: float = 0.3, post: Callable = requests.post) -> str:
    """Stream a chat completion; abort between chunks if ``cancel`` is set."""
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        resp = post(f"{base_url.rstrip('/')}/chat/completions", headers=headers, timeout=timeout, stream=True,
                    json={"model": model, "messages": messages, "stream": True, "temperature": temperature})
    except (requests.ConnectionError, requests.Timeout) as exc:
        raise TransientError(str(exc)) from exc
    try:
        if resp.status_code == 429:
            raise RateLimitError("HTTP 429")
        if resp.status_code >= 500:
            raise TransientError(f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        parts: List[str] = []
        for raw in resp.iter_lines(decode_unicode=True):
            if cancel.is_set():
                raise ThermalCut("cancelled mid-stream")
            if not raw or not raw.startswith("data:"):
                continue
            data = raw[5:].strip()
            if data == "[DONE]":
                break
            try:
                delta = json.loads(data)["choices"][0].get("delta", {}).get("content")
            except (ValueError, KeyError, IndexError):
                continue
            if delta:
                parts.append(delta)
        if cancel.is_set():
            raise ThermalCut("cancelled at end of stream")
        return "".join(parts)
    except requests.RequestException as exc:
        raise TransientError(str(exc)) from exc
    finally:
        resp.close()


def run_draft(job: Job, input_path: str, base_url: str, cancel: threading.Event,
              api_key: Optional[str] = None, post: Callable = requests.post) -> str:
    with open(input_path, "r", encoding="utf-8", errors="replace") as fh:
        content = fh.read()
    messages = []
    if job.system_prompt:
        messages.append({"role": "system", "content": job.system_prompt})
    messages.append({"role": "user", "content": render_prompt(job, input_path, content)})
    text = chat_stream(base_url, job.model, messages, cancel, api_key=api_key,
                       timeout=float(job.options.get("timeout_seconds", 600)), post=post)
    if not text.strip():
        raise TransientError("empty completion")
    out = job.output_path(input_path)
    _atomic_write(out, text.strip() + "\n")
    return out


DEFAULT_WHISPER_CMD = ["whisper-cli", "-m", "{model}", "-f", "{input}", "-otxt", "-of", "{output_stem}"]


def run_transcribe(job: Job, input_path: str, cancel: threading.Event,
                   popen: Callable = subprocess.Popen) -> str:
    """Shell out to a whisper CLI. Command template comes from job.options['whisper_cmd']."""
    out = job.output_path(input_path)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    template = job.options.get("whisper_cmd", DEFAULT_WHISPER_CMD)
    if isinstance(template, str):
        template = shlex.split(template)
    cmd = [p.format(model=job.model, input=input_path, output_stem=os.path.splitext(out)[0], output=out)
           for p in template]
    proc = popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + float(job.options.get("timeout_seconds", 3600))
    while proc.poll() is None:
        if cancel.is_set() or time.monotonic() > deadline:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            if cancel.is_set():
                raise ThermalCut("whisper cancelled")
            raise TransientError("whisper timed out")
        time.sleep(0.25)
    if proc.returncode != 0:
        err = (proc.stderr.read() if proc.stderr else "")[-200:]
        raise RuntimeError(f"whisper exited {proc.returncode}: {err}")
    if not os.path.exists(out):
        raise RuntimeError(f"whisper produced no output at the expected path")
    return out
