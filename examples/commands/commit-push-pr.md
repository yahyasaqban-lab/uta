---
allowed-tools: Bash(git *), Read(*)
description: Commit all changes, push, and open a PR
argument-hint: "MESSAGE [--dry-run]"
---
## Context
- Current branch: !`git branch --show-current`
- Status: !`git status`
- Recent commits: !`git log --oneline -5`
- Current user: !`git config user.name`

## Your task
1. Stage all changes: `git add -A`
2. Commit with the provided message
3. Push to origin
4. Open a draft PR on GitHub
