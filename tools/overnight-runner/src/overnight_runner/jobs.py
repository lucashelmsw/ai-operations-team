"""Job definitions, loaded from YAML or JSON."""

import glob
import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

JOB_TYPES = ("draft", "transcribe")


@dataclass
class Job:
    name: str
    type: str  # "draft" (local LLM) or "transcribe" (whisper CLI)
    model: str  # LLM id for draft; whisper model name/path for transcribe
    input_glob: str
    output_dir: str
    prompt_template: str = "{content}"
    system_prompt: str = ""
    output_ext: str = ".md"
    max_input_chars: int = 24000
    options: Dict[str, Any] = field(default_factory=dict)

    @property
    def needs_llm(self) -> bool:
        return self.type == "draft"

    def resolve_inputs(self) -> List[str]:
        pattern = os.path.expanduser(self.input_glob)
        return sorted(p for p in glob.glob(pattern, recursive=True) if os.path.isfile(p))

    def output_path(self, input_path: str) -> str:
        stem = os.path.splitext(os.path.basename(input_path))[0]
        return os.path.join(os.path.expanduser(self.output_dir), stem + self.output_ext)

    def pending_inputs(self):
        """(pending, already_done): inputs whose output file does not / does exist."""
        pending, done = [], []
        for p in self.resolve_inputs():
            (done if os.path.exists(self.output_path(p)) else pending).append(p)
        return pending, done


_REQUIRED = ("name", "type", "model", "input_glob", "output_dir")


def parse_jobs(raw: List[Dict[str, Any]]) -> List[Job]:
    jobs, seen = [], set()
    for i, item in enumerate(raw or []):
        missing = [k for k in _REQUIRED if k not in item]
        if missing:
            raise ValueError(f"job #{i + 1} is missing: {', '.join(missing)}")
        if item["type"] not in JOB_TYPES:
            raise ValueError(f"job {item['name']!r}: type must be one of {JOB_TYPES}")
        if item["name"] in seen:
            raise ValueError(f"duplicate job name {item['name']!r}")
        seen.add(item["name"])
        known = {k: v for k, v in item.items() if k in Job.__dataclass_fields__}
        extra = {k: v for k, v in item.items() if k not in Job.__dataclass_fields__}
        job = Job(**known)
        job.options = {**job.options, **extra}
        if job.type == "transcribe" and "output_ext" not in item:
            job.output_ext = ".txt"
        jobs.append(job)
    return jobs


def load_config_file(path: str) -> Dict[str, Any]:
    with open(os.path.expanduser(path), "r", encoding="utf-8") as fh:
        text = fh.read()
    if path.lower().endswith(".json"):
        data = json.loads(text)
    else:
        import yaml

        data = yaml.safe_load(text)
    if not isinstance(data, dict) or "jobs" not in data:
        raise ValueError("config must be a mapping with a 'jobs' list")
    return data


def render_prompt(job: Job, input_path: str, content: str) -> str:
    try:
        return job.prompt_template.format(
            content=content[: job.max_input_chars],
            filename=os.path.basename(input_path),
            stem=os.path.splitext(os.path.basename(input_path))[0],
        )
    except KeyError as exc:
        raise ValueError(f"job {job.name!r}: unknown placeholder {exc} in prompt_template "
                         "(use {content}, {filename}, {stem})") from exc
