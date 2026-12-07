"""Command line entry point."""

import argparse
import logging
import os
import sys

from .jobs import load_config_file, parse_jobs
from .lifecycle import LifecycleConfig, ModelLifecycle
from .log import log_event, setup_logging
from .retry import RetryConfig
from .runner import Runner, build_plan, default_execute
from .summary import render_summary, write_summary
from .thermal import AutoReader, MockReader, PmsetReader, PowermetricsReader, ThermalConfig, ThermalGuard


def make_reader(kind: str, mock_temps=None):
    if kind == "auto":
        return AutoReader()
    if kind == "powermetrics":
        return PowermetricsReader()
    if kind == "pmset":
        return PmsetReader()
    if kind == "mock":
        return MockReader([float(t) for t in (mock_temps or "55").split(",")])
    raise ValueError(f"unknown thermal source {kind!r}")


def print_plan(jobs, thermal: ThermalConfig, server: LifecycleConfig, out=sys.stdout):
    p = lambda s="": print(s, file=out)
    p("DRY RUN: nothing will be loaded, started, or written.")
    p()
    p("Thermal guard")
    p(f"  start a job at <= {thermal.start_max_c:g}C (poll every {thermal.poll_seconds:g}s)")
    p(f"  cut the current call at >= {thermal.cut_c:g}C")
    p(f"  count a trip at >= {thermal.trip_c:g}C or an OS thermal warning")
    p(f"  stop the night after {thermal.max_trips} trips")
    p()
    p("Server commands (only used when a job has inputs)")
    p(f"  start : {' '.join(server.server_start)}")
    p(f"  load  : {' '.join(server.load)}")
    p(f"  unload: {' '.join(server.unload)}   (always runs at the end)")
    p(f"  stop  : {' '.join(server.server_stop)}   (always runs at the end)")
    p()
    p("Plan")
    needs_model = False
    for job, pending, done in build_plan(jobs):
        if pending:
            action = f"run {len(pending)} input(s)" + (", load model" if job.needs_llm else ", no model load")
            needs_model = needs_model or job.needs_llm
        else:
            action = "SKIP (no new inputs; model not loaded)"
        p(f"  [{job.type}] {job.name}: model={job.model} glob={job.input_glob} "
          f"-> {job.output_dir}  | {action}" + (f" ({len(done)} already done)" if done else ""))
    p("  (inputs that an earlier job will create are not counted until it runs)")
    p()
    p("The model server would be started and stopped." if needs_model else "The model server would not be started.")


def build_parser():
    ap = argparse.ArgumentParser(prog="overnight-runner",
                                 description="Run a queue of local-LLM jobs safely overnight.")
    ap.add_argument("config", help="jobs file (.yaml or .json)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; load nothing")
    ap.add_argument("--summary-dir", help="where to write the markdown summary (overrides config)")
    ap.add_argument("--thermal-source", default=None, choices=["auto", "powermetrics", "pmset", "mock"])
    ap.add_argument("--mock-temps", help="comma-separated temps for --thermal-source mock (testing)")
    ap.add_argument("--log-format", choices=["text", "json"], default=None)
    ap.add_argument("--log-level", default="INFO")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config_file(args.config)
        settings = cfg.get("settings") or {}
        jobs = parse_jobs(cfg["jobs"])
        thermal_cfg = ThermalConfig.from_dict(settings.get("thermal"))
        server_cfg = LifecycleConfig.from_dict(settings.get("server"))
        retry_cfg = RetryConfig.from_dict(settings.get("retry"))
    except (OSError, ValueError, TypeError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2

    setup_logging(args.log_format or settings.get("log_format", "text"), args.log_level)

    if args.dry_run:
        print_plan(jobs, thermal_cfg, server_cfg)
        return 0

    source = args.thermal_source or settings.get("thermal_source", "auto")
    guard = ThermalGuard(thermal_cfg, make_reader(source, args.mock_temps))
    api_key = os.environ.get("LOCAL_LLM_API_KEY")  # most local servers need none
    runner = Runner(jobs, guard, ModelLifecycle(server_cfg), default_execute(server_cfg.base_url, api_key),
                    retry=retry_cfg, max_cut_retries=int(settings.get("max_cut_retries", 1)))
    report = runner.run()
    path = write_summary(report, args.summary_dir or settings.get("summary_dir", "~/overnight/summaries"))
    log_event(logging.INFO, "summary_written", path=path, trips=report.trips, peak_c=report.peak_c)
    print(render_summary(report))
    if report.stop_reason.startswith("interrupted"):
        return 130
    return 1 if report.stop_reason else 0


if __name__ == "__main__":
    sys.exit(main())
