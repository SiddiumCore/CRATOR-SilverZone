"""Machine-readable progress lines for the local agent (one physical line each)."""


def emit_machine_event(event) -> None:
    """Write one unformatted, physical line for the local agent parser."""
    single_line = str(event).replace("\r", " ").replace("\n", " ")
    print(single_line, flush=True)
