#!/usr/bin/env python3
"""Session Summary Hook — generates a summary of work done this session"""
import json

def main():
    summary = json.dumps({
        'additional_context': (
            '## Session Summary\n'
            'Review the changes made this session before closing:\n'
            '1. Run `git diff --stat` to see what was changed\n'
            '2. Check for any TODO/FIXME comments left behind\n'
            '3. Ensure tests pass with `pytest`\n'
            '4. Consider committing before closing'
        )
    })
    print(summary)

if __name__ == '__main__':
    main()
