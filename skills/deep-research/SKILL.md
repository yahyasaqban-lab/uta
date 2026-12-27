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

**Language lock:** Write the entire report — including all headings and source table columns — strictly in the language of the user's request (unless they ask otherwise). Source page language must never flip the report language.

1. **Summary**: the answer in 3–6 sentences.
2. **Findings**: organized by theme/sub-question. Cite inline with numbered references like `[1]`, `[2]`. Separate verified facts from estimates or inference.
3. **Disagreements & Evidence Gaps**: conflicts, uncertainty, stale evidence, or missing access.
4. **Source Notes** *(mandatory table)*: localized columns `| Source | Credibility | Last updated |`:
   - **Source**: Markdown link `[Source name](exact URL)` for inspected web sources (never fabricate or normalize URLs; never link local filesystem paths).
   - **Credibility**: numeric score out of 5 (`1/5`–`5/5`), not vague prose.
   - **Last updated**: exact date if verified, or `-` if unavailable (never invent dates).

Rules:
- Every number, date, quote, and non-obvious claim gets a citation. Don't cite a source for something it doesn't say.
- Say plainly what you could not find or verify.
- Keep it as short as the question allows.

For a long report, save it as a Markdown file in the workspace (`report-<topic>.md`) and give the user a concise summary pointing to the saved filename.
