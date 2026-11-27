"""tools-work: image and data tools with a command line and a browser UI.

Layers (inner layers never import outer ones):

    core      domain logic: bytes in, bytes out. No files, HTTP or CLI.
    services  use cases built on core: tool registry, output naming, folder batches.
    cli, web  interfaces: translate user input into service calls.
"""

__version__ = "1.0.0"
