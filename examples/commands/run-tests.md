---
allowed-tools: Bash(python3 *), Write(*)
description: Run Python tests and fix failures
argument-hint: "TEST_PATH [--watch]"
---
## Context
- Test files found: !`find . -name "*test*" -o -name "*spec*" | head -20`
- Current Python: !`python3 --version 2>/dev/null || echo "No Python"`

## Your task
1. Run the tests: `python3 -m pytest {ARGUMENTS} -v 2>&1 | head -50`
2. If tests fail, analyze the output
3. Fix the failing tests
4. Re-run to confirm green
