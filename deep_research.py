"""Uta — Multi-step Deep Research workflow (Plan -> Parallel Search/Fetch -> Siyaq Compression -> Cited Report)."""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Callable


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", str(text or "").strip().lower()).strip("-")
    return (slug[:max_len].strip("-") or "topic")


class DeepResearchRunner:
    """Executes the structured deep-research pipeline inside Uta's agent loop."""

    def __init__(
        self,
        cwd: Path,
        web_tools: Any,
        siyaq: Any = None,
        llm_call: Callable[[str, str], str] | None = None,
    ):
        self.cwd = Path(cwd).resolve()
        self.web_tools = web_tools
        self.siyaq = siyaq
        self.llm_call = llm_call

    def plan_subquestions(self, topic: str, depth: str = "standard") -> list[str]:
        """Split a research topic into 3-5 focused, independent sub-questions."""
        count = 3 if depth == "quick" else (5 if depth == "deep" else 4)
        today = date.today().isoformat()
        if self.llm_call is not None:
            system = (
                "You are a research planner. Decompose the user's topic into concise, "
                "independent web search sub-questions. Return ONLY a JSON array of strings."
            )
            prompt = (
                f"Today is {today}. Topic: {topic}\n"
                f"Return exactly {count} specific, non-overlapping search sub-questions as a JSON list of strings."
            )
            try:
                raw = self.llm_call(system, prompt) or ""
                m = re.search(r"\[[\s\S]*\]", raw)
                if m:
                    parsed = json.loads(m.group(0))
                    qs = [str(q).strip() for q in parsed if isinstance(q, str) and q.strip()]
                    if len(qs) >= 2:
                        return qs[:count]
            except Exception:
                pass

        # Deterministic offline/fallback decomposition
        base = topic.strip()
        templates = [
            f"{base} overview official documentation",
            f"{base} latest benchmarks architecture {date.today().year}",
            f"{base} comparison alternatives tradeoffs",
            f"{base} limitations known issues criticism",
            f"{base} implementation examples best practices",
        ]
        return templates[:count]

    def _research_subquestion(self, query: str, per_query_results: int) -> list[dict[str, str]]:
        if hasattr(self.web_tools, "search_structured"):
            try:
                rows = self.web_tools.search_structured(query, max_results=per_query_results)
                if rows:
                    return rows
            except Exception:
                pass
        # Fallback if custom/mock web_tools only implements search()
        try:
            raw = self.web_tools.search(query)
            if isinstance(raw, str) and raw.strip().startswith("["):
                parsed = json.loads(raw)
                if isinstance(parsed, list):
                    return [r for r in parsed if isinstance(r, dict) and r.get("url")][:per_query_results]
        except Exception:
            pass
        return []

    def _fetch_source(self, src: dict[str, str]) -> dict[str, str]:
        url = src.get("url", "")
        text = ""
        try:
            raw = self.web_tools.fetch(url)
            if isinstance(raw, str) and not raw.startswith("fetch error:"):
                text = raw
        except Exception as e:
            text = f"(fetch failed: {e})"
        if text and self.siyaq is not None:
            text = self.siyaq.compress_text(text, preserve_newlines=False)
        return {
            "title": src.get("title") or url,
            "url": url,
            "snippet": src.get("snippet", ""),
            "subquestion": src.get("subquestion", ""),
            "excerpt": (text or src.get("snippet", ""))[:2400],
        }

    def synthesize_report(
        self,
        topic: str,
        subquestions: list[str],
        sources: list[dict[str, str]],
    ) -> str:
        """Synthesize compressed source evidence into a cited Markdown report."""
        today = date.today().isoformat()
        source_catalog = "\n".join(
            f"[{i}] {s['title']} — {s['url']}" for i, s in enumerate(sources, 1)
        )
        evidence_blocks = []
        for i, s in enumerate(sources, 1):
            evidence_blocks.append(
                f"### Source [{i}]: {s['title']}\n"
                f"URL: {s['url']}\n"
                f"Sub-question: {s.get('subquestion', '')}\n"
                f"Content:\n{s['excerpt'][:1600]}"
            )
        evidence_text = "\n\n".join(evidence_blocks) if evidence_blocks else "(No live web sources could be retrieved.)"

        if self.llm_call is not None and sources:
            system = (
                "You are a rigorous research analyst. Write an accurate, well-cited Markdown report "
                "grounded strictly in the provided sources. Cite inline using numbered brackets like [1], [2]. "
                "Never invent facts or citations; clearly state any gaps or disagreements."
            )
            prompt = (
                f"Date: {today}\n"
                f"Topic: {topic}\n\n"
                f"Sub-questions:\n" + "\n".join(f"- {q}" for q in subquestions) + "\n\n"
                f"Sources:\n{source_catalog}\n\n"
                f"Evidence:\n{evidence_text[:18000]}\n\n"
                "Write the report in the same language as the topic with these sections:\n"
                "1. ## Summary (3-6 sentences)\n"
                "2. ## Findings (one subsection per sub-question with inline [1], [2] citations)\n"
                "3. ## Disagreements & Evidence Gaps\n"
                "4. ## Sources (numbered list matching the inline citations)"
            )
            try:
                synthesized = (self.llm_call(system, prompt) or "").strip()
                if synthesized:
                    return synthesized
            except Exception:
                pass

        # Extractive fallback report (works offline or when no LLM client is active)
        lines = [
            f"# Deep Research: {topic}",
            f"*Date: {today} · Sub-questions: {len(subquestions)} · Sources retrieved: {len(sources)}*",
            "",
            "## Summary",
        ]
        if sources:
            lines.append(
                f"Collected {len(sources)} web source(s) across {len(subquestions)} planned sub-questions "
                f"for **{topic}**. Findings below are extracted from retrieved pages with inline citations."
            )
        else:
            lines.append(
                f"Planned {len(subquestions)} sub-questions for **{topic}**, but no live web sources "
                "could be retrieved (offline environment or search provider rate limit)."
            )
        lines.extend(["", "## Findings"])
        for sq in subquestions:
            lines.append(f"\n### {sq}")
            matched = [(i, s) for i, s in enumerate(sources, 1) if s.get("subquestion") == sq]
            if not matched:
                lines.append("- No direct source retrieved for this sub-question.")
            else:
                for idx, s in matched:
                    body = (s.get("snippet") or s.get("excerpt") or "").replace("\n", " ").strip()[:320]
                    lines.append(f"- **{s['title']}** [{idx}]: {body}")

        lines.extend([
            "",
            "## Disagreements & Evidence Gaps",
            "- Synthesized in extractive mode (no active LLM synthesis call or limited live search results)."
            if self.llm_call is None
            else "- Verify primary sources directly for any fast-changing figures or benchmarks.",
            "",
            "## Sources",
        ])
        if sources:
            for i, s in enumerate(sources, 1):
                lines.append(f"{i}. [{s['title']}]({s['url']})")
        else:
            lines.append("*(No external sources retrieved.)*")
        return "\n".join(lines)

    def run(
        self,
        topic: str,
        *,
        depth: str = "standard",
        save_report: bool = True,
        max_sources: int = 8,
        on_output: Callable[[str, str], None] | None = None,
        stop_event: Any = None,
    ) -> str:
        """Execute full deep-research pipeline and optionally save report-<slug>.md in workspace."""
        topic = str(topic or "").strip()
        if not topic:
            return "Error: deep_research requires a non-empty topic."

        def emit(msg: str) -> None:
            if on_output:
                try:
                    on_output("deep_research", msg)
                except Exception:
                    pass

        max_src = max(1, min(int(max_sources or 8), 16))
        per_q = 2 if depth == "quick" else (4 if depth == "deep" else 3)

        emit(f"Planning sub-questions for: {topic[:60]}")
        subquestions = self.plan_subquestions(topic, depth=depth)
        emit(f"Planned {len(subquestions)} sub-questions; searching in parallel…")

        # Parallel search across sub-questions
        raw_candidates: list[dict[str, str]] = []
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(subquestions)))) as ex:
            futs = {ex.submit(self._research_subquestion, sq, per_q): sq for sq in subquestions}
            for fut in as_completed(futs):
                if stop_event is not None and stop_event.is_set():
                    return "[stopped by user]"
                sq = futs[fut]
                try:
                    for item in fut.result():
                        item = dict(item)
                        item["subquestion"] = sq
                        raw_candidates.append(item)
                except Exception:
                    continue

        # Deduplicate URLs preserving order
        seen_urls: set[str] = set()
        deduped: list[dict[str, str]] = []
        for c in raw_candidates:
            u = str(c.get("url") or "").strip()
            if u and u not in seen_urls:
                seen_urls.add(u)
                deduped.append(c)
            if len(deduped) >= max_src:
                break

        # Parallel page fetching + Siyaq compression
        sources: list[dict[str, str]] = []
        if deduped:
            emit(f"Fetching & compressing {len(deduped)} source(s)…")
            with ThreadPoolExecutor(max_workers=min(4, len(deduped))) as ex:
                futs = [ex.submit(self._fetch_source, c) for c in deduped]
                for fut in futs:
                    if stop_event is not None and stop_event.is_set():
                        return "[stopped by user]"
                    try:
                        sources.append(fut.result())
                    except Exception:
                        continue

        emit(f"Synthesizing cited report from {len(sources)} source(s)…")
        report = self.synthesize_report(topic, subquestions, sources)

        if save_report:
            fname = f"report-{_slugify(topic)}.md"
            out_path = (self.cwd / fname).resolve()
            if out_path == self.cwd or self.cwd in out_path.parents:
                out_path.write_text(report + "\n", encoding="utf-8")
                report = f"{report}\n\n---\n*Saved report to `{fname}`*"

        return report
