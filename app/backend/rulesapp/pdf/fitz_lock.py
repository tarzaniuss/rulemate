"""One process-wide lock for every PyMuPDF (MuPDF) call made from request threads.

MuPDF is not thread-safe: two threads rendering or searching pages at the same time (even different documents) can
crash the whole process with an access violation. Page images are rendered once and then served from the disk cache,
so serialising the renders costs little."""
import threading

FITZ_LOCK = threading.RLock()
