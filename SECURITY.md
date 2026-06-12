# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| 7.x     | ✅ Active |
| < 7.0   | ❌        |

## Reporting a Vulnerability

Uta runs with local system access. If you discover a security vulnerability, **do not open a public issue**.

Please report privately via one of:
- **GitHub Security Advisory**: https://github.com/HayulaLab/uta/security/advisories
- **Email**: security@hayula.xyz

We aim to respond within 48 hours and release a fix as soon as possible.

## Scope

Uta is a self-hosted tool. By design, it has access to your filesystem and can execute commands. Security issues include, but are not limited to:
- Prompt injection that leads to unauthorized command execution
- Sandbox escape (if running in restricted mode)
- Credential leakage via tool output
- MCP server vulnerabilities

## Preferences

- Coordinated disclosure: we prefer you work with us on a fix before public disclosure
- Credit: we will acknowledge security researchers in release notes
