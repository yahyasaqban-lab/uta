"""Uta — Git tools: status, diff, log, commit, push PR"""

import json, subprocess, tempfile, os, sys, re
from pathlib import Path

# Try to import gh CLI handler
try:
    import requests
except ImportError:
    requests = None


class GitTools:
    def __init__(self, cwd: Path, perm):
        self.cwd = cwd

    def status(self) -> str:
        """Show git status (short format)."""
        try:
            r = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, timeout=10, cwd=self.cwd)
            if r.returncode != 0:
                return "Not a git repo"
            return r.stdout.strip() or "Clean working tree"
        except Exception:
            return "git unavailable"

    def diff(self) -> str:
        """Show uncommitted diff."""
        try:
            r = subprocess.run(["git", "diff"], capture_output=True, text=True, timeout=10, cwd=self.cwd)
            return r.stdout[:5000] or "No changes"
        except Exception:
            return "git unavailable"

    def log(self, n: int = 10) -> str:
        """Show recent commits with graph."""
        try:
            r = subprocess.run(
                ["git", "log", f"--max-count={n}", "--oneline", "--graph", "--decorate"],
                capture_output=True, text=True, timeout=10, cwd=self.cwd)
            return r.stdout.strip() or "No commits"
        except Exception:
            return "git unavailable"

    def commit(self, message: str, add_all: bool = True) -> str:
        """
        Stage and commit changes.
        - add_all=True: git add -A first
        - message: commit message
        """
        try:
            if add_all:
                r = subprocess.run(["git", "add", "-A"], capture_output=True, text=True, timeout=10, cwd=self.cwd)
                if r.returncode != 0:
                    return f"git add failed: {r.stderr[:500]}"
            r = subprocess.run(
                ["git", "commit", "-m", message],
                capture_output=True, text=True, timeout=10, cwd=self.cwd)
            if r.returncode == 0:
                return f"✅ {r.stdout.strip()}"
            if "nothing to commit" in r.stdout.lower():
                return "Nothing to commit — clean working tree"
            return f"Commit failed: {r.stderr[:500]}"
        except Exception as e:
            return f"git commit error: {e}"

    def push_pr(self, title: str, body: str = "", branch: str = "", base: str = "main") -> str:
        """
        Create a fork, push branch, and open a PR via gh CLI.
        - title: PR title
        - body: PR description (optional)
        - branch: branch name (auto-derived from title if empty)
        - base: target branch (default: main)

        Requires: gh CLI installed and authenticated.
        """
        try:
            # Check gh is available
            r = subprocess.run(["gh", "--version"], capture_output=True, text=True, timeout=5)
            if r.returncode != 0:
                return "gh CLI not found. Install GitHub CLI: https://cli.github.com/"

            # Check auth
            r = subprocess.run(["gh", "auth", "status"], capture_output=True, text=True, timeout=5)
            if r.returncode != 0:
                return "gh CLI not authenticated. Run: gh auth login"

            # Derive branch name from title if not provided
            if not branch:
                branch = title.lower().replace(" ", "-").replace("/", "-")[:40]
                branch = re.sub(r'[^a-z0-9_-]', '', branch)

            # Ensure we're on a clean state
            r = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, timeout=5, cwd=self.cwd)
            if r.stdout.strip():
                return "Uncommitted changes. Run git_commit first."

            # Get remote info
            r = subprocess.run(["git", "remote", "-v"], capture_output=True, text=True, timeout=5, cwd=self.cwd)
            remote_url = ""
            for line in r.stdout.split("\n"):
                if "origin" in line and "(push)" in line:
                    remote_url = line.split("\t")[1].split(" ")[0]
                    break

            # Determine if we're on a fork or need to fork
            current_branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True, text=True, timeout=5, cwd=self.cwd).stdout.strip()

            # Create and switch to new branch
            subprocess.run(["git", "checkout", "-B", branch], capture_output=True, text=True, timeout=10, cwd=self.cwd)

            # Push to origin
            r = subprocess.run(
                ["git", "push", "-u", "origin", branch],
                capture_output=True, text=True, timeout=30, cwd=self.cwd)

            # Create PR
            cmd = ["gh", "pr", "create", "--title", title, "--base", base, "--head", branch]
            if body:
                # Write body to temp file for gh
                with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
                    f.write(body)
                    body_path = f.name
                cmd.extend(["--body-file", body_path])
            else:
                cmd.append("--body")
                cmd.append("Automated PR by Uta")

            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, cwd=self.cwd)

            if body:
                os.unlink(body_path)

            if r.returncode == 0:
                # Extract PR URL from gh output
                pr_url = r.stdout.strip()
                # Switch back to original branch
                subprocess.run(["git", "checkout", current_branch], capture_output=True, text=True, timeout=5, cwd=self.cwd)
                return f"✅ PR created: {pr_url}"
            return f"PR creation failed: {r.stderr[:500]}"

        except Exception as e:
            return f"push_pr error: {e}"
