# Local AI

## Why

Cloud agents are good at judgment and coordination, but repetitive, high-volume work shouldn't run on them. The local cluster takes on that work for free, so cloud usage goes to the things that need it.

## The cluster

Three Macs are linked as an [EXO](https://github.com/exo-explore/exo) cluster:

| Node | Memory |
| --- | --- |
| Mac mini M4 Pro | 48GB |
| MacBook Pro M5 Pro | about 24GB |
| Mac mini M4 | 16GB |

Combined, that is about 88GB, enough to run large open models that don't fit on any single machine.

## Overnight job pattern

Every job follows the same four steps:

1. **Check heat.** Start only if the machine is at or below 70°C.
2. **Load** the model it needs.
3. **Run** the job, writing output to a staging folder.
4. **Unload** the model and stop the local server, so nothing stays in memory.

Jobs run only when I'm not doing heavy work on the machines.

## Thermal guard

| Condition | Action |
| --- | --- |
| Start at 70°C or below | Allowed to begin |
| 85°C during a call | That call is cut |
| 90°C, or an OS thermal warning | Counts as a trip |
| 6 trips in a night | The rest of the night is stopped |

## Jobs

- **Whisper transcription of video ads.** Drop a reel in a folder. The transcript is waiting in the morning.
- **Rough-draft generation.** First-pass scripts and copy, which the cloud copywriter then edits and reviews.
- **Public-complaint miner.** Reads public complaints in product categories and groups them into recurring problems, as raw material for product ideas. Output is a short weekly list of ideas, not an action.
- **Morning brief.** A one-page summary of overnight work, ready by 6 AM and published to a shared folder.

## Hygiene

Machine-written files are kept out of the synced knowledge vault. Syncing a vault that is open on several devices can create duplicate copies, so working files live elsewhere.

## Goal

Move every repeatable job to a scheduled script on local hardware. The cloud agent sets the job up or fixes it, then steps out. Cloud usage should fall, and the work should keep getting done.
