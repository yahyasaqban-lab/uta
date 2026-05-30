#!/usr/bin/env python3
"""Uta Security Scan Hook — scans staged changes for hardcoded secrets"""
import json
import subprocess
import re

SECRET_PATTERNS = [
    (r'(?i)(api[_-]?key|apikey)\s*[:=]\s*["\']?[A-Za-z0-9_\-]{16,}', 'API Key'),
    (r'(?i)(secret|token|password|passwd|pwd)\s*[:=]\s*["\']?[A-Za-z0-9_\-@#$%^&+=]{8,}', 'Secret/Token'),
    (r'(?i)-----BEGIN\s+(RSA|EC|DSA|OPENSSH|PGP)\s+PRIVATE\s+KEY-----', 'Private Key'),
    (r'(?i)ghp_[A-Za-z0-9]{36}', 'GitHub Token'),
    (r'(?i)sk-[A-Za-z0-9]{32,}', 'OpenAI Key'),
    (r'(?i)AKIA[0-9A-Z]{16}', 'AWS Access Key'),
    (r'(?i)AC[0-9a-fA-F]{32}', 'Azure Connection String'),
]

def scan_diff():
    result = subprocess.run(
        ['git', 'diff', '--cached', '-U0'],
        capture_output=True, text=True
    )
    diff = result.stdout
    
    findings = []
    for i, line in enumerate(diff.split('\n'), 1):
        for pattern, label in SECRET_PATTERNS:
            if re.search(pattern, line):
                findings.append({
                    'line': i,
                    'type': label,
                    'content': line[:80] + ('...' if len(line) > 80 else '')
                })
                break
    
    return findings

def main():
    findings = scan_diff()
    if findings:
        result = {
            'allow': False,
            'system_message': 'SECURITY BLOCK: Hardcoded secrets detected in staged changes.\n\n' +
                              '\n'.join(f'  ⚠ Line {f["line"]}: {f["type"]} — {f["content"]}' for f in findings) +
                              '\n\nRemove these secrets before committing, or use environment variables.'
        }
    else:
        result = {'allow': True}
    
    print(json.dumps(result))

if __name__ == '__main__':
    main()
