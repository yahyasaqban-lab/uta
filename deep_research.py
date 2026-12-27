"""Uta — Multi-step Deep Research workflow.

Pipeline: Plan -> Parallel Search/Fetch -> Siyaq Compression -> Language-Locked Cited Report.
Enforces language lock (e.g. Arabic requests stay Arabic even with English sources),
numeric 1-5/5 source credibility scoring, non-fabricated dates, and strict URL/path hygiene.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

_ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
_ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_LOCAL_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((?:file://|/home/|/Users/|/tmp/|[A-Za-z]:\\)[^)]*\)")

_TIER5_DOMAINS = (
    ".gov", ".edu", "arxiv.org", "rfc-editor.org", "w3.org", "ietf.org",
    "nist.gov", "who.int", "nature.com", "science.org", "ieee.org", "acm.org",
)
_TIER4_DOMAINS = (
    "github.com", "gitlab.com", "huggingface.co", "pypi.org", "npmjs.com",
    "wikipedia.org", "mozilla.org", "python.org", "rust-lang.org",
)
_TIER2_DOMAINS = (
    "reddit.com", "quora.com", "medium.com", "x.com", "twitter.com",
    "facebook.com", "tiktok.com", "news.ycombinator.com",
)


def _slugify(text: str, max_len: int = 48) -> str:
    slug = re.sub(r"[^a-zA-Z0-9\u0600-\u06FF]+", "-", str(text or "").strip().lower()).strip("-")
    return (slug[:max_len].strip("-") or "topic")


def detect_language(topic: str) -> str:
    """Detect output language from user topic ('ar' if Arabic script present, else 'en')."""
    return "ar" if _ARABIC_RE.search(topic or "") else "en"


def sanitize_public_url(url: str) -> str:
    """Allow only exact http(s) URLs; reject file:// and local filesystem paths."""
    u = str(url or "").strip()
    if not u:
        return ""
    parsed = urlparse(u)
    if parsed.scheme in ("http", "https") and parsed.netloc:
        return u
    return ""


def score_credibility(url: str) -> str:
    """Return a deterministic numeric credibility rating ('1/5' .. '5/5') for a source URL."""
    clean = sanitize_public_url(url)
    if not clean:
        return "1/5"
    parsed = urlparse(clean)
    host = (parsed.hostname or "").lower()
    if any(host == d or host.endswith("." + d) or (d.startswith(".") and host.endswith(d)) for d in _TIER5_DOMAINS):
        return "5/5"
    if host.startswith(("docs.", "developer.", "developers.", "spec.")) or any(
        host == d or host.endswith("." + d) for d in _TIER4_DOMAINS
    ):
        return "4/5"
    if any(host == d or host.endswith("." + d) for d in _TIER2_DOMAINS):
        return "2/5"
    if parsed.scheme != "https":
        return "2/5"
    return "3/5"


def extract_last_updated(text: str) -> str:
    """Extract an explicit YYYY-MM-DD date from source text if present, else '-'."""
    m = _ISO_DATE_RE.search(text or "")
    return m.group(1) if m else "-"


def sanitize_report_links(report: str) -> str:
    """Ensure local filesystem paths are never rendered as clickable Markdown links."""
    return _LOCAL_MD_LINK_RE.sub(r"\1", report)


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

        base = topic.strip()
        lang = detect_language(base)
        year = date.today().year
        if lang == "ar":
            templates = [
                f"{base} نظرة عامة وتوثيق رسمي",
                f"{base} أحدث المعايير والمقارنات {year}",
                f"{base} المزايا والبدائل والمفاضلات",
                f"{base} القيود والتحديات المعروفة",
                f"{base} أفضل الممارسات والتطبيق العملي",
            ]
        else:
            templates = [
                f"{base} overview official documentation",
                f"{base} latest benchmarks architecture {year}",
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
        url = sanitize_public_url(src.get("url", ""))
        text = ""
        if url:
            try:
                raw = self.web_tools.fetch(url)
                if isinstance(raw, str) and not raw.startswith("fetch error:"):
                    text = raw
            except Exception as e:
                text = f"(fetch failed: {e})"
        last_updated = src.get("last_updated") or extract_last_updated(text or src.get("snippet", ""))
        if text and self.siyaq is not None:
            text = self.siyaq.compress_text(text, preserve_newlines=False)
        return {
            "title": str(src.get("title") or url or "Source").replace("|", "-").strip(),
            "url": url,
            "credibility": score_credibility(url),
            "last_updated": last_updated,
            "snippet": src.get("snippet", ""),
            "subquestion": src.get("subquestion", ""),
            "excerpt": (text or src.get("snippet", ""))[:2400],
        }

    def _format_source_table(self, sources: list[dict[str, str]], lang: str) -> list[str]:
        if not sources:
            return ["*(لم يتم استرجاع مصادر خارجية.)*"] if lang == "ar" else ["*(No external sources retrieved.)*"]
        if lang == "ar":
            rows = ["| المصدر | الموثوقية | آخر تحديث |", "| --- | --- | --- |"]
        else:
            rows = ["| Source | Credibility | Last updated |", "| --- | --- | --- |"]
        for i, s in enumerate(sources, 1):
            title = s["title"]
            url = s.get("url", "")
            cell = f"[{i}. {title}]({url})" if url else f"{i}. {title}"
            rows.append(f"| {cell} | {s.get('credibility', '3/5')} | {s.get('last_updated', '-')} |")
        return rows

    def synthesize_report(
        self,
        topic: str,
        subquestions: list[str],
        sources: list[dict[str, str]],
        *,
        language: str | None = None,
    ) -> str:
        """Synthesize compressed source evidence into a language-locked, cited Markdown report."""
        today = date.today().isoformat()
        lang = language or detect_language(topic)
        lang_label = "Arabic" if lang == "ar" else "English"

        source_catalog = "\n".join(
            f"[{i}] {s['title']} — {s['url']} (Credibility: {s.get('credibility', '3/5')}, Last updated: {s.get('last_updated', '-')})"
            for i, s in enumerate(sources, 1)
        )
        evidence_blocks = []
        for i, s in enumerate(sources, 1):
            evidence_blocks.append(
                f"### Source [{i}]: {s['title']}\n"
                f"URL: {s['url']}\n"
                f"Credibility: {s.get('credibility', '3/5')} | Last updated: {s.get('last_updated', '-')}\n"
                f"Sub-question: {s.get('subquestion', '')}\n"
                f"Content:\n{s['excerpt'][:1600]}"
            )
        evidence_text = "\n\n".join(evidence_blocks) if evidence_blocks else "(No live web sources could be retrieved.)"

        if self.llm_call is not None and sources:
            system = (
                "You are a rigorous research analyst. Write an accurate, well-cited Markdown report "
                "grounded strictly in the provided sources. Cite inline using numbered brackets like [1], [2]. "
                "Never invent facts, dates, or URLs; never link local filesystem paths. "
                f"LANGUAGE LOCK: Write the entire report, including all section headings and source table columns, strictly in {lang_label}, regardless of source language."
            )
            source_table_hint = (
                "| المصدر | الموثوقية | آخر تحديث |" if lang == "ar" else "| Source | Credibility | Last updated |"
            )
            prompt = (
                f"Date: {today}\n"
                f"Topic: {topic}\n"
                f"Required output language: {lang_label}\n\n"
                f"Sub-questions:\n" + "\n".join(f"- {q}" for q in subquestions) + "\n\n"
                f"Sources:\n{source_catalog}\n\n"
                f"Evidence:\n{evidence_text[:18000]}\n\n"
                f"Write the report strictly in {lang_label} with these sections:\n"
                "1. Executive Summary (3-6 sentences)\n"
                "2. Findings (organized by theme/sub-question with inline [1], [2] citations)\n"
                "3. Disagreements & Evidence Gaps\n"
                f"4. Sources (mandatory Markdown table with columns `{source_table_hint}`, numeric X/5 credibility scores, exact inspected URLs, and '-' when date is unknown)"
            )
            try:
                synthesized = sanitize_report_links((self.llm_call(system, prompt) or "").strip())
                if synthesized:
                    return synthesized
            except Exception:
                pass

        # Extractive fallback report (language-locked, works offline or without LLM)
        if lang == "ar":
            lines = [
                f"# بحث معمّق: {topic}",
                f"*التاريخ: {today} · الأسئلة الفرعية: {len(subquestions)} · المصادر المسترجعة: {len(sources)}*",
                "",
                "## الملخص",
            ]
            if sources:
                lines.append(
                    f"تم جمع {len(sources)} مصدرًا عبر {len(subquestions)} أسئلة فرعية حول **{topic}**. "
                    "النتائج أدناه مستخلصة مباشرة من الصفحات المفحوصة مع الاستشهادات المرقّمة."
                )
            else:
                lines.append(
                    f"تم التخطيط لـ {len(subquestions)} أسئلة فرعية حول **{topic}**، "
                    "لكن تعذّر استرجاع مصادر حية (وضع غير متصل أو قيود مزود البحث)."
                )
            lines.extend(["", "## النتائج"])
            for sq in subquestions:
                lines.append(f"\n### {sq}")
                matched = [(i, s) for i, s in enumerate(sources, 1) if s.get("subquestion") == sq]
                if not matched:
                    lines.append("- لم يتم استرجاع مصدر مباشر لهذا السؤال الفرعي.")
                else:
                    for idx, s in matched:
                        body = (s.get("snippet") or s.get("excerpt") or "").replace("\n", " ").strip()[:320]
                        lines.append(f"- **{s['title']}** [{idx}]: {body}")

            lines.extend([
                "",
                "## التضاربات وفجوات الأدلة",
                "- تم التلخيص بالوضع الاستخلاصي المحلي (بدون نموذج تركيب نشط)."
                if self.llm_call is None
                else "- يُنصح بمراجعة المصادر الأولية مباشرة للأرقام سريعة التغيّر.",
                "",
                "## المصادر",
            ])
            lines.extend(self._format_source_table(sources, "ar"))
            return sanitize_report_links("\n".join(lines))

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
        lines.extend(self._format_source_table(sources, "en"))
        return sanitize_report_links("\n".join(lines))

    def run(
        self,
        topic: str,
        *,
        depth: str = "standard",
        save_report: bool = True,
        max_sources: int = 8,
        language: str | None = None,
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

        # Deduplicate valid public http(s) URLs preserving order
        seen_urls: set[str] = set()
        deduped: list[dict[str, str]] = []
        for c in raw_candidates:
            u = sanitize_public_url(c.get("url") or "")
            if u and u not in seen_urls:
                seen_urls.add(u)
                c["url"] = u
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
        report = self.synthesize_report(topic, subquestions, sources, language=language)

        if save_report:
            fname = f"report-{_slugify(topic)}.md"
            out_path = (self.cwd / fname).resolve()
            if out_path == self.cwd or self.cwd in out_path.parents:
                out_path.write_text(report + "\n", encoding="utf-8")
                report = f"{report}\n\n---\n*Saved report to `{fname}`*"

        return report
