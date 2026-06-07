"""Infrastructure tokenizers package.

Contains BgeTokenCounter — a real BGE-m3 tokenizer implementation of the
TokenCounter Protocol defined in application/services/chunking.py.

The `tokenizers` (HuggingFace) library is CONFINED to this package by the
import-linter contract "Domain is pure" (forbidden_modules: tokenizers).
Domain/application/ports NEVER import from here directly — injection via
the Protocol is the contract boundary.

ADR-025: BgeTokenCounter in infrastructure/tokenizers/ (D6, design §6/§7).
"""
