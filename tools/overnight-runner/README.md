# overnight-runner

A small Python tool that runs a queue of **local-LLM jobs on Apple Silicon Macs overnight, without cooking the machine**. It watches temperature, cuts work that runs too hot, and always unloads the model and stops the server when it is done, even after an error or Ctrl-C.

## Why

Repetitive work (transcribing recordings, drafting from templates, summarizing batches of text) does not need a cloud model. Moving it to hardware you already own turns a recurring cloud bill into electricity. The catch is that a laptop or mini running a large model for hours gets hot and can leave memory pinned all day. This tool makes the overnight pattern safe enough to leave unattended:

- **Thermal guard** with configurable start, cut, and trip limits.
- **Guaranteed cleanup**: `unload` and `server stop` run in a `finally` block.
- **No wasted loads**: a job with no new input never loads a model or starts the server.
- **Retries** with exponential backoff, and a cap on rate limits per job.
- **A morning summary** in markdown: what ran, what was skipped, peak temperature, trips.

Dependencies: Python 3.9+, `pyyaml`, `requests`. Nothing else.

## Quick start

```bash
cd tools/overnight-runner
pip install -e ".[dev]"            # or: pip install -r requirements.txt

cp jobs.example.yaml jobs.yaml     # edit paths and model names
overnight-runner jobs.yaml --dry-run    # print the plan, load nothing
overnight-runner jobs.yaml              # run the night

pytest                              # run the tests (no Mac or model needed)
```

You need an OpenAI-compatible local server for `draft` jobs. The defaults drive [LM Studio](https://lmstudio.ai)'s `lms` CLI, and every command is configurable. `transcribe` jobs shell out to a whisper CLI (default: whisper.cpp's `whisper-cli`) and do not need the LLM server.

## Thermal guard

| Condition | Action |
| --- | --- |
| Temperature at or below **70°C** (`start_max_c`) | A job may start |
| Above 70°C, or an OS thermal warning | Wait and poll every `poll_seconds`; give up after `max_wait_seconds` |
| At or above **85°C** (`cut_c`) during a call | Cut the call; wait to cool; retry once (`max_cut_retries`) |
| At or above **90°C** (`trip_c`) or an OS thermal warning | Cut the call and count one **trip** (one per hot spell) |
| **6 trips** (`max_trips`) | Stop the night; remaining jobs are skipped; cleanup still runs |

Temperature sources, tried in this order under `thermal_source: auto`:

1. `sudo -n powermetrics --samplers smc`: real temperature. Needs passwordless sudo for that one command.
2. `pmset -g therm`: no temperature, only the OS thermal-warning state. The 70/85/90 limits are skipped and the warning flag drives the guard instead.

Readers are pluggable: subclass `Reader` and implement `read() -> ThermalReading`. `MockReader` replays a scripted list of temperatures, which is how the tests (and `--thermal-source mock --mock-temps 55,72,91`) run without hardware.

Note that some macOS versions do not expose die temperatures through `powermetrics`; in that case `auto` falls back to `pmset`. If you set `require_reading: true`, a run with no usable reading is treated as too hot instead of proceeding.

## Config

```yaml
settings:
  summary_dir: ~/overnight/summaries
  thermal:
    start_max_c: 70
    cut_c: 85
    trip_c: 90
    max_trips: 6
  server:
    base_url: http://localhost:1234/v1
    load: [lms, load, "{model}"]
    unload: [lms, unload, --all]
  retry:
    max_attempts: 4      # transient errors
    max_rate_limits: 3   # give up on the job after this many 429s

jobs:
  - name: transcribe
    type: transcribe     # shells out to a whisper CLI, no LLM needed
    model: ~/models/ggml-base.en.bin
    input_glob: ~/overnight/inbox/*.mp4
    output_dir: ~/overnight/transcripts

  - name: draft
    type: draft          # one prompt per input file, sent to the local server
    model: my-local-model
    input_glob: ~/overnight/transcripts/*.txt
    output_dir: ~/overnight/drafts
    prompt_template: "Summarize in five bullets:\n\n{content}"
```

See [`jobs.example.yaml`](jobs.example.yaml) for every setting. JSON works too. Prompt templates may use `{content}`, `{filename}` and `{stem}`; write literal braces as `{{` and `}}`. Jobs run in file order, so a later job can read what an earlier one wrote. Inputs whose output file already exists are skipped, so reruns are safe.

## How a night runs

```
for each job:
    no new inputs?            -> skip (no model load, no server start)
    for each input:
        wait until <= 70C     -> else stop the night on timeout / 6 trips
        start server + load model (draft jobs only, once per model)
        call with retry/backoff, a background monitor watching temperature
            >= 85C            -> cancel mid-stream, cool down, retry once
            >= 90C / warning  -> same, and count a trip
finally:
    lms unload --all ; lms server stop   # always, even on Ctrl-C or a crash
write summary-YYYY-MM-DD.md
```

Exit codes: `0` finished, `1` ended early (trips, cool-down timeout, error), `2` bad config, `130` Ctrl-C.

## Layout

```
src/overnight_runner/
  thermal.py     readers (powermetrics, pmset, mock), guard, call monitor
  lifecycle.py   server start/load/unload/stop, configurable commands
  retry.py       backoff, rate-limit cap
  jobs.py        job schema, YAML/JSON loading, prompt templates
  executors.py   streaming chat call, whisper subprocess (both cancellable)
  runner.py      the loop and the finally-block cleanup
  summary.py     markdown morning report
  log.py         structured logging (text or JSON lines)
tests/           pytest, all mocked
```

## Logging

`--log-format json` writes one JSON object per line (`ts`, `level`, `event`, plus fields), which is easy to grep or ship somewhere. The default is human-readable text.

## License

MIT. See [LICENSE](LICENSE).
