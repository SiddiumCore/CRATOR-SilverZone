"""One process-wide lock for PDFium.

PDFium (pypdfium2) is not thread-safe: two threads opening or rendering
documents at the same time can corrupt its heap and kill the process (seen
when several designer previews or saves ran together). Every pypdfium2 call
in CRATOR runs while holding this lock. Rendering a page takes milliseconds,
so serialising it costs nothing noticeable.
"""

import threading

PDFIUM_LOCK = threading.RLock()
