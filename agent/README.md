# CRATOR Local Agent

The CRATOR Local Agent is a localhost HTTP service (FastAPI) for the browser UI. It runs sheet processing, reports
progress, opens folder pickers, and serves the templates, results, evaluation, designer and drawer APIs. The UI is
progress-first: it asks for a bounded 20-line log snapshot only on request (ADR-010); the legacy
`/session/{id}/logs/stream` event stream is kept only for older cached UIs.

All processing happens on the user's machine.

## Development

```bat
conda run -n omr python -m agent.run_server
```

The agent listens on `127.0.0.1:5757` (`CRATOR_AGENT_PORT` selects another port; 5757 is the owner's own agent, so
tests use other ports). Health check:

```bat
curl http://127.0.0.1:5757/health
```

## Packaging

Releases are built with Nuitka from the repository root (`build/nuitka/README.md`):

```bat
.\build\nuitka\build_release.ps1 -Production -Unsigned -Entitlement paid -ReleaseKeyId rel-2026a
```

The owner then signs and publishes with `build\nuitka\Publish-CRATOR.ps1`. The 1.x PyInstaller script
`agent\build_with_ui.bat` is retired; never use it for a release.

### 1.x packaging (superseded 2026-10-23)

Superseded (2026-10-23): the 1.x packaging text below is kept unchanged as history; the Nuitka build above replaced
it.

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
