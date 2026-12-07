import os
import threading

import pytest

from overnight_runner.executors import ThermalCut, chat_stream
from overnight_runner.jobs import Job, parse_jobs
from overnight_runner.lifecycle import LifecycleConfig, ModelLifecycle
from overnight_runner.retry import GaveUp, RateLimitError, TransientError, call_with_retry
from overnight_runner.runner import Runner
from overnight_runner.summary import render_summary
from conftest import CommandRecorder, make_guard


def ok_execute(job, path, cancel):
    out = job.output_path(path)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w").write("done")
    return out


def run(jobs, execute, lifecycle, guard=None, retry=None, **kw):
    return Runner(jobs, guard or make_guard(), lifecycle, execute, retry=retry,
                  sleep=lambda s: None, use_monitor=False, **kw).run()


# ---- always unload

def test_happy_path_loads_once_then_unloads_and_stops(draft_job, lifecycle, recorder):
    report = run([draft_job], ok_execute, lifecycle)
    names = recorder.names()
    assert names == ["lms server start", "lms load m", "lms unload --all", "lms server stop"]
    assert report.results[0].processed == 2 and report.results[0].status == "done"


def test_unloads_and_stops_when_the_job_raises_unexpectedly(draft_job, lifecycle, recorder):
    def explode(job, path, cancel): raise ValueError("boom")
    report = run([draft_job], explode, lifecycle)
    assert recorder.names()[-2:] == ["lms unload --all", "lms server stop"]
    assert report.results[0].failed == 2


def test_unloads_and_stops_on_ctrl_c(draft_job, lifecycle, recorder):
    def interrupt(job, path, cancel): raise KeyboardInterrupt
    report = run([draft_job], interrupt, lifecycle)
    assert recorder.names()[-2:] == ["lms unload --all", "lms server stop"]
    assert report.stop_reason.startswith("interrupted")


def test_unloads_even_if_the_runner_itself_crashes(draft_job, lifecycle, recorder, monkeypatch):
    r = Runner([draft_job], make_guard(), lifecycle, ok_execute, sleep=lambda s: None, use_monitor=False)
    lifecycle.server_running, lifecycle.loaded_model = True, "m"  # pretend a model is up
    monkeypatch.setattr(r, "_run_jobs", lambda report: (_ for _ in ()).throw(RuntimeError("bug")))
    report = r.run()
    assert recorder.names() == ["lms unload --all", "lms server stop"]
    assert "bug" in report.stop_reason


def test_failed_load_still_cleans_up(draft_job, tmp_path):
    rec = CommandRecorder(fail_on={"load"})
    lc = ModelLifecycle(LifecycleConfig(), run=rec)
    report = run([draft_job], ok_execute, lc)
    assert rec.names()[-2:] == ["lms unload --all", "lms server stop"]
    assert report.results[0].status == "failed"


def test_shutdown_survives_a_failing_unload(lifecycle):
    calls = []
    def run_cmd(cmd, timeout):
        calls.append(cmd)
        if "unload" in cmd: raise OSError("lms not found")
        return type("P", (), {"returncode": 0})()
    lc = ModelLifecycle(LifecycleConfig(), run=run_cmd)
    lc.ensure_ready("m")
    lc.shutdown()  # must not raise
    assert ["lms", "server", "stop"] in calls


def test_commands_are_configurable(draft_job):
    rec = CommandRecorder()
    cfg = LifecycleConfig(server_start=["srv", "up"], load=["srv", "load", "--model={model}"],
                          unload=["srv", "free"], server_stop=["srv", "down"])
    run([draft_job], ok_execute, ModelLifecycle(cfg, run=rec))
    assert rec.names() == ["srv up", "srv load --model=m", "srv free", "srv down"]


# ---- skip load when there are no inputs

def test_no_inputs_means_no_model_is_loaded_and_no_server_started(tmp_path, lifecycle, recorder):
    job = Job(name="empty", type="draft", model="m", input_glob=str(tmp_path / "nothing" / "*.txt"),
              output_dir=str(tmp_path / "o"))
    report = run([job], ok_execute, lifecycle)
    assert recorder.names() == []
    assert report.results[0].status == "skipped"
    assert "Skipped:** empty" in render_summary(report)


def test_existing_outputs_are_not_redone(draft_job, lifecycle, recorder):
    run([draft_job], ok_execute, lifecycle)
    recorder.calls.clear()
    report = run([draft_job], ok_execute, lifecycle)
    assert recorder.names() == []
    assert report.results[0].already_done == 2


def test_switching_models_unloads_first(tmp_path, inbox, lifecycle, recorder):
    a = Job("a", "draft", "m1", str(inbox / "a.txt"), str(tmp_path / "o1"))
    b = Job("b", "draft", "m2", str(inbox / "b.txt"), str(tmp_path / "o2"))
    run([a, b], ok_execute, lifecycle)
    assert recorder.names() == ["lms server start", "lms load m1", "lms unload --all", "lms load m2",
                                "lms unload --all", "lms server stop"]


# ---- thermal behaviour in the loop

def test_night_stops_after_max_trips_and_remaining_jobs_are_skipped(tmp_path, inbox, lifecycle, recorder):
    guard = make_guard(max_trips=1)
    guard.trips = 1
    j1 = Job("j1", "draft", "m", str(inbox / "*.txt"), str(tmp_path / "o"))
    report = run([j1], ok_execute, lifecycle, guard=guard)
    assert report.stop_reason == "too many thermal trips"
    assert report.results[0].processed == 0
    assert recorder.names() == []


def test_cut_call_is_retried_once_after_cooldown(draft_job, lifecycle):
    state = {"n": 0}
    def flaky(job, path, cancel):
        state["n"] += 1
        if state["n"] == 1: raise ThermalCut("hot")
        return ok_execute(job, path, cancel)
    report = run([draft_job], flaky, lifecycle)
    r = report.results[0]
    assert r.cuts == 1 and r.processed == 2 and r.failed == 0


def test_repeated_cuts_fail_the_input(draft_job, lifecycle):
    def always_hot(job, path, cancel): raise ThermalCut("hot")
    r = run([draft_job], always_hot, lifecycle).results[0]
    assert r.failed == 2 and r.cuts == 4


def test_monitor_cancels_a_running_call(draft_job, lifecycle):
    guard = make_guard(temps=[50, 50, 87, 50])  # starts cool, heats up mid-call, cools again
    def slow(job, path, cancel):
        if cancel.wait(timeout=0.3): raise ThermalCut("cut")
        return ok_execute(job, path, cancel)
    report = Runner([draft_job], guard, lifecycle, slow, sleep=lambda s: None, max_cut_retries=0).run()
    r = report.results[0]
    assert r.cuts == 1 and r.failed == 1 and r.processed == 1


# ---- retry

def test_rate_limits_back_off_then_give_up(fast_retry):
    sleeps, n = [], {"n": 0}
    def limited(): n["n"] += 1; raise RateLimitError("429")
    with pytest.raises(GaveUp) as e:
        call_with_retry(limited, fast_retry, sleep=sleeps.append)
    assert n["n"] == fast_retry.max_rate_limits and "rate limits" in e.value.reason


def test_transient_errors_retry_then_succeed(fast_retry):
    n = {"n": 0}
    def fn():
        n["n"] += 1
        if n["n"] < 3: raise TransientError("503")
        return "ok"
    assert call_with_retry(fn, fast_retry, sleep=lambda s: None) == "ok"


def test_backoff_grows_and_is_capped():
    from overnight_runner.retry import RetryConfig
    c = RetryConfig(base_delay_seconds=2, factor=2, max_delay_seconds=10)
    assert [c.delay(i) for i in range(4)] == [2, 4, 8, 10]


def test_job_gives_up_after_n_rate_limits(draft_job, lifecycle, fast_retry):
    def limited(job, path, cancel): raise RateLimitError("429")
    r = run([draft_job], limited, lifecycle, retry=fast_retry).results[0]
    assert r.failed == 2 and "rate limits" in r.reason


# ---- http streaming

class FakeResp:
    def __init__(self, status=200, lines=()):
        self.status_code, self._lines, self.text = status, lines, ""
    def iter_lines(self, decode_unicode=True): return iter(self._lines)
    def close(self): pass


def test_chat_stream_assembles_deltas():
    lines = ['data: {"choices":[{"delta":{"content":"Hel"}}]}',
             'data: {"choices":[{"delta":{"content":"lo"}}]}', "data: [DONE]"]
    out = chat_stream("http://x/v1", "m", [], threading.Event(), post=lambda *a, **k: FakeResp(lines=lines))
    assert out == "Hello"


def test_chat_stream_maps_429_and_5xx():
    with pytest.raises(RateLimitError):
        chat_stream("http://x/v1", "m", [], threading.Event(), post=lambda *a, **k: FakeResp(429))
    with pytest.raises(TransientError):
        chat_stream("http://x/v1", "m", [], threading.Event(), post=lambda *a, **k: FakeResp(503))


def test_chat_stream_aborts_when_cancelled():
    cancel = threading.Event(); cancel.set()
    with pytest.raises(ThermalCut):
        chat_stream("http://x/v1", "m", [], cancel,
                    post=lambda *a, **k: FakeResp(lines=['data: {"choices":[{"delta":{"content":"x"}}]}']))


# ---- jobs

def test_parse_jobs_validates():
    with pytest.raises(ValueError, match="missing"):
        parse_jobs([{"name": "x"}])
    with pytest.raises(ValueError, match="type"):
        parse_jobs([{"name": "x", "type": "nope", "model": "m", "input_glob": "*", "output_dir": "o"}])


def test_transcribe_defaults_to_txt_extension():
    j = parse_jobs([{"name": "t", "type": "transcribe", "model": "m", "input_glob": "*", "output_dir": "o"}])[0]
    assert j.output_ext == ".txt" and not j.needs_llm
