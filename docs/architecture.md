# Architecture

## The pattern: one COO, many specialists

I talk to one agent. It talks to the rest. This keeps my attention on decisions instead of coordination.

The COO agent:

- breaks my requests into tasks and assigns each to the right specialist
- reviews the output against shared standing rules before passing it on
- decides what is worth my attention and what it can handle itself
- reports in plain, short language, and only when something is broken, would cost money, or needs a yes

## Specialist roles

Each specialist has one lane and a written scope.

| Role | Job |
| --- | --- |
| Ads strategists (two) | Read performance on separate ad platforms, propose changes as drafts |
| Copywriter | Writes scripts and ad copy to a fixed format and a shared rulebook |
| Page builder | Builds and iterates landing pages |
| Comment moderator | Drafts replies to ad comments and flags what needs a human |
| Testing log | Keeps a daily record of what is being tested and what was learned |
| Tool builder | Builds small internal tools that remove repeated manual work |
| Investing guide | Long-term investing research for my personal use |
| Side-income builder | Prototypes and tests small projects at no cost |
| Local AI builder | Runs the on-device cluster and the overnight pipeline |

## Agent-to-agent handoffs

Agents message each other directly through a structured send. Each handoff carries a priority flag: it is set only when the receiving agent must act or is waiting. Status updates and FYIs go without it. Handoffs are asynchronous, so they land on the receiver's next turn instead of forming a live back-and-forth. This keeps chatter, and cost, down.

## Task tracking

Work lives in a task tracker, not in chat.

- One task per person per day, with plain, short wording
- Scope and due date and time only: no padding
- Nudges and follow-ups go in task comments, so there is one place to look
- Status moves through draft, for review, and done; "for review" means waiting on me

## Memory layers

1. **Standing instructions.** A short file every agent reads first: identity, rules, what is off limits.
2. **Index of lasting notes.** A map of the vault, so an agent finds the right note without loading everything.
3. **Vault notes.** Lasting facts live in a shared [Obsidian](https://obsidian.md) vault. When an agent learns something that should stick, it writes it there and adds a line to a change log.
4. **Scratch.** Daily notes belong to me and agents leave them alone.
5. **Conversation context.** Short-lived. Anything worth keeping is moved to the vault.

The result: a rule given to one agent becomes the rule for all of them the next time they work.
