# Product brief: AI Integration Builder

## Problem
CloudEagle's value depends on seeing **who has access to each SaaS app and whether they use it**. Every new app needs an integration. Each app has its own APIs, auth model, pagination, rate limits and data shapes, so each integration is engineering work. Customers use hundreds of apps (CloudEagle lists 500+ integrations), and there's a **long tail** of niche apps no vendor will ever build an integration for. Those apps stay invisible, so their unused licenses are never found.

## Who it's for
| Persona | Need | What they are *not* |
|---|---|---|
| **IT / SaaS ops admin** at a CloudEagle customer (primary) | get users and usage for a niche app into CloudEagle without waiting for engineering | not a developer; won't debug Python |
| **Security / compliance reviewer** | trust that the integration can't change or leak data | not involved day to day |
| **CloudEagle integrations team** (internal) | build connectors for the catalog 10× faster | they do read code |

**Job to be done:** *"When we find an app we can't see into, I want to connect it myself in minutes, safely, so I can find unused seats before the renewal."*

## Solution (MVP in this prototype)
Docs URL → AI reads the docs and shows what it understood, with evidence → admin confirms → AI writes a **read-only** connector → automatic sandbox tests and **self-repair** → admin approves → production sync → **license insights**.

Key principle: **the customer reviews outcomes, not code.** They confirm plain-language facts ("auth is a Bearer token", "these 3 endpoints") and see test results and sample data. Code is available for people who want it.

## Success metrics
| Metric | Target (MVP) | Why |
|---|---|---|
| Time from docs to first successful sync | < 15 min (vs. weeks today) | core promise |
| Connectors passing all checks after self-healing | ≥ 90% | quality |
| Passing on first try | track; ≥ 60% | model and prompt quality |
| Admin edits needed on the AI profile | ≤ 1 per connector | extraction quality |
| Approved → production failure rate (30 days) | < 5% | reliability |
| AI cost per connector | < $1 | unit economics |
| **Business:** new apps with usage data per customer; $ of unused seats found in those apps | ↑ | ties to CloudEagle revenue and NPS |
| **Safety:** sandbox policy violations reaching prod | 0 | trust |

## Scope
**In:** users and usage for REST/JSON APIs; API key and Bearer auth; cursor, page, offset and link pagination; unified schema; sandbox; approval; on-demand sync; insights; audit.
**Out (later):** OAuth authorization-code flow, SCIM and provisioning (write access), GraphQL, scheduled syncs, multi-tenant connector marketplace.

## Risks and mitigations
| Risk | Mitigation |
|---|---|
| AI hallucinates API details | grounding check against the docs, human confirmation, sandbox tests |
| AI code does damage | read-only platform client, host allowlist, sandbox process, static scan, approval |
| Wrong data leads to wrong license cuts | pagination-completeness and schema checks; "review" (not "reclaim") for admins; email users first |
| Vendor API changes | drift alerts, keep last good data, one-click regenerate and re-approve |
| Customers distrust AI-written code | transparency: evidence quotes, test results, sample data, audit log, code download |

## Roadmap
1. **MVP (this prototype):** the flow above with demo mode, benchmark and safeguards.
2. **v1:** OAuth, scheduled syncs, Slack or email alerts, microVM sandbox, connectors for 20 long-tail apps from customer requests.
3. **v2:** **shared connector library.** Connectors approved by one customer are reviewed by CloudEagle and published for all, creating a network effect. Auto-regenerate when an API changes.
4. **v3:** actions beyond reading: deprovisioning and license downgrade, with stronger approvals; fine-tune on the approved connector corpus.

## Why this helps CloudEagle's business
- **Coverage:** visibility into long-tail apps → more savings found → stronger ROI story at renewal.
- **Speed:** new integrations in minutes instead of a sprint → faster onboarding for new customers.
- **Differentiation:** an AI-native capability competitors with fixed catalogs don't have.
