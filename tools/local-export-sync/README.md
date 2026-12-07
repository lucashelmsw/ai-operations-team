# Local Export Sync

Inspect extracted conversation exports and checkpoint reviewed revisions, offline. A small, runnable example of a larger agent system's memory-ingestion and human-review pattern. This is a fresh example, not a copy of a private importer or a vault integration.

## Try it

Python 3.10+; no dependencies. Run from this directory:

```sh
python3 sync.py plan fixtures --state .local-checkpoint.json
python3 sync.py apply fixtures --state .local-checkpoint.json --approve 'DIGEST_FROM_PLAN'
python3 sync.py plan fixtures --state .local-checkpoint.json
python3 -m unittest discover -s tests -v
```

Expect two new revisions in the fixture and zero after applying. Plan first, inspect changes locally, then replace the placeholder with the approval digest. Never hand that digest back automatically if a human approval is required. A changed input or checkpoint rejects a stale digest.

## What it does and does not do

- Accepts a single `conversations.json` or numbered `conversations-1.json` / `conversations_1.json` style files in a single extracted folder. Numbering checks cannot detect a missing last part. Only top-level arrays are supported.
- Uses canonical whole-record hashes for exact revision dedupe; a changed row is a new revision. Does not infer facts, resolve conflicts, index dates, or write notes. Counts and hashes are not proof that input is anonymous. Keep the checkpoint and real exports out of version control.
- The digest ties apply to reviewed input and checkpoint content; it is not authentication. Use a trusted extracted folder with one operator, and keep the folder unchanged while applying. Nothing runs from conversation text. No model, network, source deletion or archive step. This example is not a hardened parser for hostile or very large archives.
- Writes only the checkpoint after validation and approval, using a same-directory atomic replacement and a writer lock. If interrupted and a lock remains, verify no process is running before removing it.

See [reusable workflows](workflows.md) for prompting and a public demo plan. The included inputs are fictional.
