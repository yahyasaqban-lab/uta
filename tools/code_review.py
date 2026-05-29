"""Uta — Code Review Agent.

Automatically reviews pull requests when opened/updated.
Works with GitHub via gh CLI or webhook.

Modes:
1. poll: Periodically check for open PRs and review them
2. webhook: Listen for PR webhook events (requires public URL)
3. manual: uta --review-pr <pr-url>

Usage:
  uta --review-pr https://github.com/owner/repo/pull/123
  uta --review-watch                          # Poll for new PRs every 5min
"""

import json, os, re, subprocess, sys, time
from pathlib import Path
from typing import Any

UTA_DIR = Path(__file__).resolve().parent.parent
if str(UTA_DIR) not in sys.path:
    sys.path.insert(0, str(UTA_DIR))

from core import Agent
from config import Config


class CodeReviewer:
    """Reviews PRs by fetching diff and running AI analysis."""

    def __init__(self, cwd: Path | None = None, cfg: Config | None = None):
        self.cwd = cwd or Path.cwd()
        self.cfg = cfg or Config(self.cwd)

    def review_pr(self, pr_url: str) -> dict:
        """
        Review a GitHub PR by URL.
        Returns {status, summary, issues[], suggestions[], score}
        """
        print(f"🔍 Reviewing PR: {pr_url}")
        pr_info = self._get_pr_info(pr_url)
        if "error" in pr_info:
            return pr_info

        diff = self._get_pr_diff(pr_url)
        if not diff:
            return {"error": "Could not fetch diff"}

        # Run AI review
        review = self._ai_review(pr_info, diff)

        # Post review as comment
        self._post_review(pr_url, review)

        return review

    def review_local(self, base_branch: str = "main", head_branch: str = "") -> dict:
        """
        Review local unmerged changes between branches.
        """
        if not head_branch:
            r = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"],
                              capture_output=True, text=True, timeout=5, cwd=self.cwd)
            head_branch = r.stdout.strip()

        print(f"🔍 Reviewing {head_branch} → {base_branch}")
        r = subprocess.run(["git", "diff", f"{base_branch}...{head_branch}"],
                          capture_output=True, text=True, timeout=30, cwd=self.cwd)
        diff = r.stdout[:20000]
        if not diff:
            return {"error": "No diff found between branches"}

        pr_info = {
            "title": f"Local diff: {head_branch} → {base_branch}",
            "branch": head_branch,
            "base": base_branch,
            "files_changed": diff.count("diff --git"),
        }
        return self._ai_review(pr_info, diff)

    def _get_pr_info(self, url: str) -> dict:
        """Extract PR metadata via gh CLI."""
        try:
            # Normalize URL
            m = re.match(r'https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)', url)
            if not m:
                return {"error": f"Invalid PR URL: {url}"}
            owner, repo, pr_num = m.group(1), m.group(2), m.group(3)

            r = subprocess.run(
                ["gh", "pr", "view", pr_num, "--repo", f"{owner}/{repo}", "--json",
                 "title,body,author,headRefName,baseRefName,additions,deletions,files,comments"],
                capture_output=True, text=True, timeout=15)
            if r.returncode != 0:
                return {"error": f"gh CLI error: {r.stderr[:200]}"}
            data = json.loads(r.stdout)
            return {
                "title": data.get("title", ""),
                "author": data.get("author", {}).get("login", "?"),
                "branch": data.get("headRefName", ""),
                "base": data.get("baseRefName", ""),
                "additions": data.get("additions", 0),
                "deletions": data.get("deletions", 0),
                "files": [f.get("path", "") for f in data.get("files", [])],
                "comment_count": len(data.get("comments", [])),
                "owner": owner,
                "repo": repo,
                "number": int(pr_num),
            }
        except Exception as e:
            return {"error": str(e)}

    def _get_pr_diff(self, url: str) -> str:
        """Fetch the PR diff."""
        try:
            url = url.rstrip("/")
            r = subprocess.run(
                ["curl", "-s", "-L", f"{url}.diff"],
                capture_output=True, text=True, timeout=30)
            return r.stdout[:25000]
        except Exception as e:
            print(f"  ⚠️ curl error: {e}")
            return ""

    def _ai_review(self, pr_info: dict, diff: str) -> dict:
        """Run AI review on the PR diff."""
        try:
            agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)
        except Exception:
            # Try loading API key from Hermes
            hermes_cfg = Path.home() / ".hermes" / "config.yaml"
            in_ds = False
            for line in hermes_cfg.read_text().split('\n'):
                if 'name: deepseek' in line:
                    in_ds = True
                    continue
                if in_ds and 'api_key:' in line:
                    os.environ["DEEPSEEK_API_KEY"] = line.split(':', 1)[1].strip()
                    break
            agent = Agent(cwd=self.cwd, mode="allow", cfg=self.cfg)

        prompt = f"""## Code Review Request

### PR: {pr_info.get('title', 'Untitled')}
- Author: @{pr_info.get('author', '?')}
- Branch: {pr_info.get('branch', '?')} → {pr_info.get('base', 'main')}
- Files changed: {len(pr_info.get('files', []))}
- Changes: +{pr_info.get('additions', 0)} / -{pr_info.get('deletions', 0)}

### Diff:
```diff
{diff[:18000]}
```

### Review Requirements:
1. **Critical Issues**: Bugs, security vulns, logic errors, crashes
2. **Code Quality**: Readability, maintainability, patterns, naming
3. **Suggestions**: Concrete improvements with code examples
4. **Overall Score**: 1-10 (1=redesign needed, 10=merge immediately)

Format your response as:
```
## Summary
<brief overview>

## Critical Issues
- issue 1
- issue 2

## Code Quality Notes
- note 1

## Suggestions
- suggestion 1

## Score: X/10
```

Say DONE when finished."""

        result = agent.run(prompt)
        return {
            "pr_title": pr_info.get("title", ""),
            "pr_url": f"https://github.com/{pr_info.get('owner', '')}/{pr_info.get('repo', '')}/pull/{pr_info.get('number', '')}",
            "review": result,
            "score": self._extract_score(result),
        }

    def _extract_score(self, text: str) -> int:
        """Extract numeric score from review text."""
        m = re.search(r'Score[:\s]*(\d+)\s*(?:\/?\s*10|out\s*of\s*10)?', text, re.IGNORECASE)
        if m:
            return int(m.group(1))
        return 0

    def _post_review(self, pr_url: str, review: dict):
        """Post the review as a PR comment via gh CLI."""
        m = re.match(r'https?://github\.com/([^/]+)/([^/]+)/pull/(\d+)', pr_url)
        if not m:
            return
        owner, repo, pr_num = m.group(1), m.group(2), m.group(3)
        body = f"## 🤖 Uta Code Review\n\n{review.get('review', '')[:3000]}"
        body += f"\n\n**Score: {review.get('score', '?')}/10**"

        # Check if we already posted a review
        r = subprocess.run(
            ["gh", "pr", "comment", pr_num, "--repo", f"{owner}/{repo}", "--body", body],
            capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            print(f"  ✅ Review posted to {pr_url}")
        else:
            print(f"  ⚠️ Could not post review: {r.stderr[:100]}")

    def watch_prs(self, repos: list[str], interval: int = 300):
        """
        Watch repos for new PRs and review them automatically.

        repos: list of "owner/repo" strings
        interval: seconds between checks (default 5min)
        """
        reviewed = set()

        print(f"👀 Watching PRs in: {', '.join(repos)} (every {interval}s)")
        while True:
            for repo in repos:
                try:
                    r = subprocess.run(
                        ["gh", "pr", "list", "--repo", repo, "--json", "number,title,updatedAt,author",
                         "--limit", "5"],
                        capture_output=True, text=True, timeout=15)
                    if r.returncode != 0:
                        continue
                    prs = json.loads(r.stdout)
                    for pr in prs:
                        pr_id = f"{repo}#{pr['number']}"
                        if pr_id not in reviewed:
                            print(f"\n🔍 New PR detected: {pr['title']} ({pr_id})")
                            pr_url = f"https://github.com/{repo}/pull/{pr['number']}"
                            review = self.review_pr(pr_url)
                            reviewed.add(pr_id)
                            print(f"   Score: {review.get('score', '?')}/10")
                except Exception as e:
                    print(f"  ⚠️ Error checking {repo}: {e}")

            time.sleep(interval)
