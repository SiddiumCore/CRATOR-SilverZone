# CRATOR Local Agent

The CRATOR Local Agent is a localhost HTTP service for the browser UI. It starts OMR processing, streams logs, opens folder pickers, and edits/previews the main and no-marker templates.

All processing happens on the user's machine.

## Development

```bat
python -m agent.run_server
```

Health check:

```bat
curl http://127.0.0.1:5757/health
```

## Packaging

Use the UI build script from the repository root:

```bat
agent\build_with_ui.bat
```

The next CRATOR package should include:

- `CRATOR.exe`
- `CRATOR_Files/CRATORRunner.exe`
- `CRATOR_Files/ui/`
- `CRATOR_Files/templates/`

The existing files in `dist/` may be stale until this script is run again.
