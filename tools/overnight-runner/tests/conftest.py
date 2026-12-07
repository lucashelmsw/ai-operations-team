import os
import threading

import pytest

from overnight_runner.jobs import Job
from overnight_runner.lifecycle import LifecycleConfig, ModelLifecycle
from overnight_runner.retry import RetryConfig
from overnight_runner.thermal import MockReader, ThermalConfig, ThermalGuard


class FakeProc:
    def __init__(self, returncode=0):
        self.returncode = returncode


class CommandRecorder:
    """Stands in for subprocess.run for the lifecycle commands."""

    def __init__(self, fail_on=None):
        self.calls = []
        self.fail_on = fail_on or set()

    def __call__(self, cmd, timeout):
        self.calls.append(list(cmd))
        return FakeProc(1 if any(f in cmd for f in self.fail_on) else 0)

    def names(self):
        return [" ".join(c) for c in self.calls]


@pytest.fixture
def recorder():
    return CommandRecorder()


@pytest.fixture
def lifecycle(recorder):
    return ModelLifecycle(LifecycleConfig(), run=recorder)


def make_guard(temps=(50.0,), **cfg):
    return ThermalGuard(ThermalConfig(poll_seconds=0, monitor_interval_seconds=0.01, **cfg), MockReader(temps))


@pytest.fixture
def guard():
    return make_guard()


@pytest.fixture
def inbox(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    for n in ("a", "b"):
        (d / f"{n}.txt").write_text(f"text {n}")
    return d


@pytest.fixture
def draft_job(tmp_path, inbox):
    return Job(name="draft", type="draft", model="m", input_glob=str(inbox / "*.txt"),
               output_dir=str(tmp_path / "out"))


@pytest.fixture
def fast_retry():
    return RetryConfig(max_attempts=3, max_rate_limits=2, base_delay_seconds=0)
