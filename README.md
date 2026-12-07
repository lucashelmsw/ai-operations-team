# A Grok Bot team for growth work

I run growth for an ecommerce brand and an agency. Most of the day-to-day is handled by a team of [Grok Bots](https://grok.com) I set up, each with one job.

I talk to one bot: **Grok · COO**. It assigns work, checks what comes back, and pulls me in only when something is broken, would spend money, or needs a yes. Drafts come to me for review. Nothing goes live on its own.

This page is a public snapshot of that system. It describes how the pieces fit together. It does not include employer names, account data, or private results.

## Architecture

```mermaid
flowchart TD
  Lucas[Lucas] -->|decisions and review| COO[Grok · COO]
  COO -->|assigns and reviews work| Bots[Specialist and personal bots]
  COO <-->|reads first, writes lasting facts| Vault[Shared Obsidian vault]
  Bots <--> Vault
  COO -->|schedules overnight jobs| Cluster[Local AI cluster]
  Cluster -->|by 6 AM| Brief[Morning Brief in Google Drive]
  Brief --> Lucas
```

## The bots

Each bot owns one lane:

- Meta ads strategy
- Google Ads strategy
- Ad comment replies and moderation
- Copywriting
- Landing pages
- A daily ad-testing log
- Internal tools
- Local AI, including the overnight pipeline

There are also personal bots for long-term investing and side-income projects.

The COO bot is the only one I work with day to day. It hands work to the specialists, reviews their output, and keeps standing rules consistent across the team.

Connected tools include Meta Ads, Google Ads, Triple Whale, Shopify, Asana, Slack, Gmail, Google Drive, Google Sheets, Lovable, and the Obsidian CLI.

## Guardrails

Ad accounts and the store are view-only for the bots. They can read performance and draft work. They cannot spend, launch ads, change live campaigns, or edit the store unless I explicitly say yes.

The same rule applies outside those accounts: no messages to people, no publishing, and no spending without my approval. Drafts come to me first.

Standing copy and operating rules are shared across every bot, so a rule I give one of them is the rule the rest follow.

## Shared memory

The team shares a private Obsidian vault.

Before work, bots read a standing instructions file, then an index of lasting notes. When they learn something that should stick, they write it into the vault and add a line to a change log. Daily scratch notes stay mine and are left alone.

That is how a decision made with one bot shows up for the others the next time they work.

## Local AI pipeline

Three of my Macs are linked as an [EXO](https://github.com/exo-explore/exo) cluster: a Mac mini M4 Pro with 48GB of memory, a MacBook Pro M5 Pro, and a Mac mini M4.

A local AI bot runs open models on that cluster overnight, when I am not using the machines for heavy work. The jobs are text-only drafts: competitor ad research, script drafts, customer language, and quality-check flags. By 6 AM, a Morning Brief is published to Google Drive.

Thermal limits protect the hardware:

- A job starts only if the machine is at or below 70°C
- A running call is cut at 85°C
- A 90°C reading, or a macOS thermal warning, counts as a trip
- A sixth trip stops the rest of the night

When a run finishes, models are unloaded and the local server is stopped. Nothing is left sitting in memory.

There is also a guard against iCloud creating duplicate copies of machine-written files when the vault is open on more than one device.

## What's next

The overnight Morning Brief is now on a regular schedule. Next is keeping that pipeline reliable, keeping the shared vault current, and using the same setup more for my own investing and side-income work.

---

Lucas Helms · [GitHub](https://github.com/lucashelmsw) · [X](https://x.com/acosmicpatriot)
