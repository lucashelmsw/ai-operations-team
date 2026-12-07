# AI Operations Team

**One person, one COO agent, about ten specialist agents, and a local AI cluster. That is how I run growth for a DTC e-commerce brand and an agency.**

I don't manage ten tools. I talk to one agent, the COO. It assigns work to specialists, checks what comes back, keeps standing rules consistent, and pulls me in only when something is broken, would spend money, or needs a yes. Anything that leaves the system arrives as a draft for me to approve.

This repo is a public snapshot of how the system is built. It covers the design, not the data: no account details, no client or brand names, no results.

## What it does

- **Delegates by lane.** Each specialist owns one job: ad strategy, copy, landing pages, comment moderation, test logging, internal tools, investing research, side-income projects, and local AI.
- **Reviews before it reports.** The COO checks specialist output against shared rules before I see it.
- **Runs on a schedule.** About 16 routines produce briefs, roll-ups, performance checks and audits without being asked.
- **Remembers.** Every agent reads a shared Obsidian vault first and writes lasting facts back to it.
- **Works overnight, locally.** A 3-Mac cluster handles transcription, drafting and research while I sleep, at no cloud cost.
- **Asks before acting.** Read-only access by default, approval for anything external.

## Architecture

```mermaid
flowchart TD
  Lucas["Lucas (decisions and review)"] <--> COO["COO agent"]
  COO -->|assigns and reviews| Specialists["Specialist agents (about 10)"]
  Specialists -->|handoffs| Specialists
  COO <-->|reads first, writes lasting facts| Vault[("Shared Obsidian vault")]
  Specialists <--> Vault
  COO -->|tracks work| Tasks["Task tracker"]
  Specialists -->|read-only| Platforms["Ad and store platforms"]
  Specialists -->|drafts only| Cards["Draft cards"]
  Cards -->|approve or reject| Lucas
  COO -->|schedules| Routines["Scheduled routines (about 16)"]
  COO -->|schedules overnight jobs| Cluster["Local AI cluster (3 Macs)"]
  Cluster -->|morning brief| Lucas
```

More detail in [docs/architecture.md](docs/architecture.md).

## Key numbers

| What | Value |
| --- | --- |
| Agents | About 10 specialists plus 1 COO |
| Scheduled routines | About 16 |
| Local cluster | 3 Macs, about 88GB combined memory |
| Cluster nodes | Mac mini M4 Pro 48GB, MacBook Pro M5 Pro about 24GB, Mac mini M4 16GB |
| Cluster software | [EXO](https://github.com/exo-explore/exo) |
| Thermal guard | Start at 70°C or below, cut a call at 85°C, trip at 90°C, stop the night after 6 trips |
| Shared knowledge | One [Obsidian](https://obsidian.md) vault that every agent reads first |

## Docs

- [Architecture](docs/architecture.md): the COO-plus-specialist pattern, handoffs, task tracking, memory layers
- [Guardrails](docs/guardrails.md): the human-in-the-loop design
- [Local AI](docs/local-ai.md): the cluster, overnight job pattern, thermal guard, jobs
- [Routines](docs/routines.md): the kinds of scheduled work, with cadence

## Code

- [overnight-runner](tools/overnight-runner/): open-source Python tool that runs local-LLM jobs overnight on Apple Silicon, with a thermal guard and guaranteed model cleanup. Tests included.

---

Lucas Helms · [GitHub](https://github.com/lucashelmsw) · [X](https://x.com/acosmicpatriot)
