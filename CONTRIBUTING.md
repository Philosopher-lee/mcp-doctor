# Contributing to mcp-doctor

Thank you for your interest in contributing to `mcp-doctor`!

## Development Setup

```bash
git clone https://github.com/Philosopher-lee/mcp-doctor.git
cd mcp-doctor
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Running Tests

```bash
pytest -v
# Or with zero external dependencies using stdlib unittest:
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Guidelines

- Keep runtime dependencies at **zero** (Python 3.9+ standard library only).
- Add unit tests for every new check, discovery path, or CLI flag.
- Keep error messages actionable so users know how to fix their MCP config.
