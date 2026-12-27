---
name: deep-research
description: Research a question across many sources and write a structured report with citations. Use for "research", "investigate", "compare", market or literature reviews, or any question that needs more than a quick search.
---

# Deep research

Goal: a report the user can trust: every important claim traced to a source, disagreements shown, and gaps admitted.

## 1. Plan

- Restate the question in one sentence and decide what the report must answer. If the request is ambiguous in a way that changes the research (which country, which time period, which product), ask one short question first.
- Split it into 3–6 sub-questions that can be researched independently.
- Prefer recent sources for anything that changes (prices, laws, versions, people in roles). Note today's date.

## 2. Research

- Prefer Uta's built-in `deep_research(topic="...", depth="standard", save_report=True)` tool (or `/research <topic>`), which automatically plans sub-questions, searches and fetches primary pages in parallel, compresses evidence with `hayula-siyaq`, and synthesizes a cited report.
- For manual follow-up verification or JS-heavy sites, use `web_search`, `web_fetch`, and `browser_action` (`navigate` / `snapshot` / `text`). Search in the language of the topic too (Arabic for Arabic-world topics), not only English.
- Read the actual page before citing it; search snippets are not enough. Prefer primary sources (official sites, papers, filings, statistics offices) over summaries and blogs.
- When sources disagree, keep both and note which seems more reliable and why.

## 3. Write the report

Write it in the user's language. Unless the user asked for something else:

1. **Summary**: the answer in 3–6 sentences.
2. **Findings**: one section per sub-question. Cite inline with numbered references like [1], [2].
3. **Where sources disagree or evidence is thin**.
4. **Sources**: numbered list: title, publisher, date, URL.

Rules:
- Every number, date, quote and non-obvious claim gets a citation. Don't cite a source for something it doesn't say.
- Say plainly what you could not find or verify.
- Keep it as short as the question allows.

For a long report, also save it as a Markdown file in the workspace with `write` (e.g. `report-<topic>.md`) and give the user the path.
