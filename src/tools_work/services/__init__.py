"""Application layer: use cases built on the core.

- tools: registry of every tool, its accepted file types and output naming rules
- batch: process files and folders on disk with any tool

May import tools_work.core; must never import flask, argparse, or tools_work.cli/web.
"""
