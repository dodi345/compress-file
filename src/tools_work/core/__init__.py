"""Domain layer: the actual image and data processing.

Rules for this package (checked by tests/test_architecture.py):
- work on bytes and option dataclasses only; never read/write files
- never import flask, werkzeug, argparse, or tools_work.services/cli/web
- report expected problems by raising tools_work.core.errors.ToolError subclasses
"""
