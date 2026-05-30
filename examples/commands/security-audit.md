---
allowed-tools: Bash(git commit:*), Read(*)
description: Audit staged changes for security issues
hide-from-slash-command-tool: "false"
---
## Context
- Git diff: !`git diff --cached --stat`
- Changed files:
!`git diff --cached --name-only`

## Your task
Review the staged changes for:
1. Hardcoded secrets (API keys, passwords, tokens)
2. SQL injection vulnerabilities
3. Unsafe file permissions
4. Debug code left in (console.log, print, pdb)
5. Large binary files being committed

Report findings before allowing the commit.
