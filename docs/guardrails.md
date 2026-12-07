# Guardrails

The system is built so that a mistake by an agent is cheap to catch. These are the design principles.

## Read-only by default

Ad accounts, analytics and the store backend are view-only for every agent. Agents read performance and draft proposals. A write of any kind needs my explicit yes.

## Nothing external without approval

No agent sends a message, publishes, or spends money on its own. That holds for email, chat, social and ads.

## Draft cards for outgoing messages

Anything addressed to another person is rendered as a draft card showing the recipient and full text. I approve or reject it. A rejected send is final and is not retried another way.

## Small-batch changes

When a change is approved, it goes out in small batches, so a bad one is visible before it is everywhere.

## Never pause winners

Agents do not turn ads off, and they do not pause or edit the ads that are working. Proposals are for new tests, not for tampering with proven performance.

## Credentials never printed

Agents never print or echo credentials in chat, logs, notes or files. Sign-ins are handled through an encrypted vault, and agents only fill the page.

## Scoped access per agent

Experimental agents work only with free tools and public data. They don't touch my personal accounts, employer data, or anything involving payouts or billing.

## Cost and usage audit

Usage is reviewed weekly, per agent. If one agent is using a disproportionate share, its habits get fixed: shorter messages, fewer round trips, and recurring work moved to scheduled scripts on local hardware.

## Shared rules, one place

Standing rules live in the shared vault, so every agent follows the same ones. I state a rule once.
