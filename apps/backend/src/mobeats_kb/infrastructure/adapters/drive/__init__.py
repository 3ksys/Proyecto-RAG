"""Google Drive adapters — the ONLY place in the codebase that talks to Google.

``google``/``boto3``/``httpx`` are forbidden in ``domain``/``application``/
``ports``/``rag`` by the import-linter contract in ``pyproject.toml``; they are
legal here because this package is infrastructure.
"""
