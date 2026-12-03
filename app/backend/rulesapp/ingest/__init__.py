"""Game preparation, fast stage part 1 (SPEC 5.2): download, text-layer check, parse, chunk -> `chunks` table."""
from .pipeline import (  # noqa: F401
    DEFAULT_METHOD, default_method, download_document, ingest_document, prepare_game_documents,
    prepare_game_handler,
)
