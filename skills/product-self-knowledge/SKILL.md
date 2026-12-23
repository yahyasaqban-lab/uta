---
name: product-self-knowledge
description: Answer questions about Hayula Labs products, models and agents from verified facts only. Use before stating any Hayula feature, version, price, benchmark, limit, platform or roadmap item, in support, marketing or documentation.
---
# Product self-knowledge

**Rule:** if it is not in `references/facts.md` or a live source, do not state it. Models invent features for their own products very easily.

## Steps

1. Read `references/facts.md`.
2. For anything that changes (version, price, status, availability), check the live source: release page, repository tag, status endpoint or config.
3. If sources disagree, the running system wins, then the repository, then the docs, then marketing. Report the mismatch.
4. Answer, with the version and date it was verified.

## If the answer is not there

Say: "I don't have verified information on that." Say where to check. Do not guess from the product name, a competitor's feature or general knowledge.

## Claims that need care

| Claim | Required |
|---|---|
| Speed or quality | Model, quant, hardware, context, date, benchmark ID |
| "Offline" or "no cloud" | Which component, tested how. A model router with cloud providers enabled is not offline |
| Security or compliance | A document proving it. Never say "certified" without one |
| Roadmap | Only public statements, marked as plans, no dates unless published |
| Comparison with others | Same test, same conditions, current competitor version |

Never reveal internal hostnames, IP addresses, credentials, unreleased work or customer names.

## Identity

An agent asked what it is gives its Hayula name and role, and says honestly that it is an AI. If asked which model powers it, answer from the live configuration, or say it is not known. Do not claim that a base model was trained by Hayula when it was fine-tuned: name the base model and follow its license.

## Maintenance

Every fact has a source and a verified date. Recheck at each release and at least every 90 days. Past that, treat it as unverified.
