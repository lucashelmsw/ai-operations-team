"""The overnight loop: plan, guard, run, always clean up."""

import logging
import threading
import time
from datetime import datetime
from typing import Callable, List, Optional

from .executors import ThermalCut, run_draft, run_transcribe
from .jobs import Job
from .lifecycle import ModelLifecycle
from .log import log_event
from .retry import GaveUp, RetryConfig, call_with_retry
from .summary import JobResult, RunReport
from .thermal import ThermalGuard, ThermalMonitor


def default_execute(base_url: str, api_key: Optional[str] = None):
    def execute(job: Job, input_path: str, cancel: threading.Event) -> str:
        if job.type == "draft":
            return run_draft(job, input_path, base_url, cancel, api_key=api_key)
        return run_transcribe(job, input_path, cancel)
    return execute


def build_plan(jobs: List[Job]):
    """[(job, pending_inputs, already_done_inputs)] without touching any model."""
    return [(job, *job.pending_inputs()) for job in jobs]


class Runner:
    def __init__(self, jobs: List[Job], guard: ThermalGuard, lifecycle: ModelLifecycle,
                 execute: Callable[[Job, str, threading.Event], str],
                 retry: Optional[RetryConfig] = None, max_cut_retries: int = 1,
                 sleep: Callable[[float], None] = time.sleep, use_monitor: bool = True):
        self.jobs = jobs
        self.guard = guard
        self.lifecycle = lifecycle
        self.execute = execute
        self.retry = retry or RetryConfig()
        self.max_cut_retries = max_cut_retries
        self.sleep = sleep
        self.use_monitor = use_monitor

    def run(self) -> RunReport:
        report = RunReport()
        try:
            self._run_jobs(report)
        except KeyboardInterrupt:
            report.stop_reason = "interrupted (Ctrl-C)"
            log_event(logging.WARNING, "interrupted")
        except Exception as exc:  # unexpected: report it, still clean up below
            report.stop_reason = f"error: {exc}"
            log_event(logging.ERROR, "run_error", error=str(exc))
        finally:
            # Always: unload models and stop the server, no matter what happened above.
            self.lifecycle.shutdown()
            report.finished = datetime.now()
            report.peak_c = self.guard.peak_c
            report.trips = self.guard.trips
            report.warnings = self.guard.warnings_seen
        return report

    # ------------------------------------------------------------------
    def _run_jobs(self, report: RunReport) -> None:
        for job in self.jobs:
            result = JobResult(name=job.name)
            report.results.append(result)

            if report.stop_reason:
                result.status, result.reason = "skipped", "night ended early"
                continue

            pending, done = job.pending_inputs()
            result.already_done = len(done)
            if not pending:
                # No inputs: never load a model for nothing.
                result.status = "skipped"
                result.reason = "no new inputs" if not done else "all outputs exist"
                log_event(logging.INFO, "job_skipped", job=job.name, reason=result.reason)
                continue

            log_event(logging.INFO, "job_start", job=job.name, inputs=len(pending))
            for path in pending:
                if not self.guard.wait_until_cool(sleep=self.sleep):
                    report.stop_reason = ("too many thermal trips" if self.guard.should_stop_night
                                          else "could not cool down in time")
                    result.status = "partial" if result.processed else "aborted"
                    result.reason = report.stop_reason
                    break
                if job.needs_llm:
                    try:
                        self.lifecycle.ensure_ready(job.model)
                    except RuntimeError as exc:
                        result.failed = len(pending) - result.processed
                        result.status, result.reason = "failed", str(exc)
                        log_event(logging.ERROR, "model_unavailable", job=job.name, error=str(exc))
                        break
                self._process(job, path, result)
                if self.guard.should_stop_night:
                    report.stop_reason = "too many thermal trips"
                    result.reason = report.stop_reason
                    break
            else:
                result.status = "done" if not result.failed else "partial"
                continue
            if result.status == "pending":  # left the loop early without a verdict
                result.status = "partial" if result.processed else "aborted"

    def _process(self, job: Job, path: str, result: JobResult) -> None:
        cut_retries = 0
        while True:
            cancel = threading.Event()
            try:
                if self.use_monitor:
                    with ThermalMonitor(self.guard, cancel):
                        out = call_with_retry(lambda: self.execute(job, path, cancel), self.retry,
                                              sleep=self.sleep, label=job.name)
                else:
                    out = call_with_retry(lambda: self.execute(job, path, cancel), self.retry,
                                          sleep=self.sleep, label=job.name)
                result.processed += 1
                result.outputs.append(out)
                log_event(logging.INFO, "input_done", job=job.name, input=path.rsplit("/", 1)[-1])
                return
            except ThermalCut:
                result.cuts += 1
                log_event(logging.WARNING, "call_cut", job=job.name, input=path.rsplit("/", 1)[-1],
                          peak_c=self.guard.peak_c)
                cut_retries += 1
                if cut_retries > self.max_cut_retries or self.guard.should_stop_night:
                    result.failed += 1
                    return
                if not self.guard.wait_until_cool(sleep=self.sleep):
                    result.failed += 1
                    return
            except GaveUp as exc:
                result.failed += 1
                result.reason = exc.reason
                log_event(logging.ERROR, "input_gave_up", job=job.name, reason=exc.reason)
                return
            except Exception as exc:
                result.failed += 1
                result.reason = str(exc)[:120]
                log_event(logging.ERROR, "input_failed", job=job.name, error=str(exc))
                return
