# tools-work

Image and data tools with a **command line** and a **browser UI**:

| Tool | What it does |
|---|---|
| **compress** | Smaller JPG / PNG / WebP, format conversion, target file size. Never makes a file bigger. |
| **resize** | Resize to a box: contain (fit inside), cover (fill and crop) or stretch. |
| **gif** | Shrink animated GIFs, keeping every frame and its timing. |
| **excel** | Excel/CSV → `ip,trx_id` lines; repairs IPs Excel turned into numbers. |

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"            # installs the `tools-work` command + test tools
```

## Browser UI

```bash
tools-work web                     # opens http://127.0.0.1:8000
```

Pick a tool, adjust the settings (or keep the defaults), then drop files or whole
folders — or paste a screenshot with Ctrl+V. Compare before/after with the slider
and download each result or everything as a ZIP. Runs only on your computer.

## Command line

Every file command takes files and/or folders, mirrors the folder structure into
`output/<tool>/` (change with `-o`), skips outputs that already exist (`--overwrite`
to replace), and processes files in parallel (`-j`). Use `--dry-run` to preview and
`tools-work <command> --help` for all options.

```bash
tools-work compress photos                                   # keep format, quality 80
tools-work compress photos --format webp --max-size 1920 --target-kb 200
tools-work compress icons --png-colors 256                   # lossy PNG

tools-work resize photos --size 1080x1080 --fit cover --suffix _1080
tools-work resize photos --size 800x800 --format webp        # never enlarges unless --upscale

tools-work gif animation.gif --scale 0.5
tools-work gif animation.gif --width 200

tools-work excel ip_address.xlsx --dedup --validate-ip       # -> output/excel/ip_address.txt
```

Notes:
- Phone photos are rotated correctly; colour profiles are kept.
- EXIF metadata (including **GPS location**) is removed unless `--keep-metadata`.
- If two inputs would produce the same name (`a.png` + `a.jpg` → WebP), the second
  becomes `a-1.webp` instead of overwriting the first.
- `excel` repairs IPs like `192168100200` → `192.168.100.200` (Excel in Indonesian
  number settings treats `.` as a thousands separator). Turn off with `--no-fix-ip`.

## Architecture

```
src/tools_work/
├── core/                 DOMAIN — the actual processing (bytes in → bytes out)
│   ├── errors.py           ToolError + subclasses: problems the user can fix
│   ├── imaging.py          shared image helpers (open, rotate, colour modes, encode)
│   ├── compress.py         CompressOptions + compress()
│   ├── resize.py           ResizeOptions + resize()
│   ├── gif.py              GifOptions + resize_gif()
│   └── ip_export.py        ExportOptions + export_ip_trx()
├── services/             APPLICATION — use cases built on core
│   ├── tools.py            tool registry: accepted types, output naming, process()
│   └── batch.py            files/folders on disk: collisions, skip, parallel, write
├── cli/                  INTERFACE — `tools-work <command>` (argparse → services)
├── web/                  INTERFACE — Flask
│   ├── __init__.py         create_app() application factory
│   ├── api.py              /api blueprint: health, tools, tools/<name>
│   ├── forms.py            form fields (strings) → typed options
│   ├── errors.py           ToolError → HTTP status + JSON, in one place
│   ├── views.py            HTML page
│   ├── templates/          index.html
│   └── static/             css/ + js/ (ES modules: api, app, settings, dialogs, toast, format, zip)
└── config.py             settings from environment variables
tests/                    one folder per layer + test_architecture.py
```

**Dependency rule:** arrows only point inward. `cli` and `web` → `services` → `core`.
`core` never touches files, HTTP or the command line, so the same logic is used
everywhere and can be tested on its own. `tests/test_architecture.py` fails if an
import breaks this rule.

**Validation** lives in the option dataclasses (`CompressOptions`, …), so the CLI and
the web apply exactly the same rules. Interfaces only convert input types.

**Errors:** `core` raises `ToolError` subclasses with user-friendly messages. The CLI
prints them (exit code 2); the web maps them to 400/404/415/422 JSON. Anything else
is a bug: logged in full, shown to the user as a generic 500.

### Adding a tool

1. `core/<tool>.py` — an `Options` dataclass (with validation) and a function on bytes.
2. `services/tools.py` — register it: accepted extensions, run, output name.
3. `cli/commands.py` — an `add_<tool>` subcommand.
4. `web/forms.py` — a parser for its form fields; `web/templates/index.html` — a
   `<form data-tool="...">`; `web/static/js/app.js` — an entry in `UI`.
5. Tests in `tests/core`, `tests/services`, `tests/web`, `tests/cli`.

## Development

```bash
pytest              # all tests
ruff check src tests
```

## Configuration and deployment

| Environment variable | Default | Meaning |
|---|---|---|
| `TOOLS_WORK_MAX_UPLOAD_MB` | `100` | largest file the web UI accepts |
| `TOOLS_WORK_MAX_JOBS` | `0` (no limit) | files the web server processes at once; other requests wait. A 12 MP photo needs ~350 MB RAM while it is processed, so use `1` on a small server |
| `TOOLS_WORK_HOST` | `127.0.0.1` | address `tools-work web` listens on |
| `TOOLS_WORK_PORT` | `8000` | port for `tools-work web` |

`tools-work web` uses Flask's development server, which is fine on your own
computer. To serve other people, use a production server and put a login in front:

```bash
pip install -e ".[server]"
gunicorn -b 127.0.0.1:8000 --threads 4 --env TOOLS_WORK_MAX_JOBS=1 tools_work.web.wsgi:app
```

### Server (tools.stackfolio.web.id)

Deployed with [server-platform](https://github.com/dodi345/server-platform) (`type: "python"`, v1.6+):
every push to `main` that passes CI (`.github/workflows/ci.yml`) is built on GitHub (dependencies go into
`vendor/`, so the server never runs pip) and shipped to the server, which runs gunicorn with the settings in
`deploy.json`: one worker, 4 threads, one file processed at a time, 25 MB upload limit, 450 MB RAM limit.
The page has no login of its own, so put the domain behind Cloudflare Access.
