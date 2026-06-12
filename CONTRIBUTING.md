# Contributing to Uta

Thanks for your interest in Uta! 🐉

## How to Contribute

### 🐛 Bug Reports
Open an [issue](https://github.com/HayulaLab/uta/issues/new?template=bug_report.md) with:
- Clear reproduction steps
- Your environment (OS, Python version)
- Terminal output / logs

### 💡 Feature Requests
Open a [feature request](https://github.com/HayulaLab/uta/issues/new?template=feature_request.md) describing the use case.

### 🔧 Pull Requests

1. **Fork** the repo
2. **Create a branch**: `git checkout -b feature/your-feature`
3. **Make your changes**
4. **Test**: `python3 test_uta.py`
5. **Commit**: Use clear commit messages
6. **Push** and open a PR

### Development Setup
```bash
git clone https://github.com/HayulaLab/uta.git
cd uta
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt  # if available
python3 test_uta.py
```

### Code Style
- Python: follow PEP 8
- Rust (Tauri): follow `cargo fmt`
- Keep functions focused and documented
- Add type hints to Python code

## Code of Conduct
Be respectful, constructive, and collaborative. Harassment or toxic behavior will not be tolerated.

## Questions?
Open a [discussion](https://github.com/HayulaLab/uta/discussions) or ask in issues.
