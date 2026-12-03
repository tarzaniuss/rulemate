"""Page rendering and highlighting share one process-wide lock (MuPDF is not thread-safe)."""
import threading

from rulesapp.pdf import api
from rulesapp.pdf.fitz_lock import FITZ_LOCK


def test_render_holds_the_global_lock(monkeypatch, tmp_path):
    seen = []

    class Doc:
        page_count = 1

        def __enter__(self):
            seen.append(FITZ_LOCK._is_owned())          # the RLock is held by this thread while the PDF is open
            return self

        def __exit__(self, *a):
            return False

        def __getitem__(self, i):
            class P:
                def get_pixmap(self, **kw):
                    class X:
                        def tobytes(self, *a, **k):
                            return b"jpg"
                    return X()
            return P()

    monkeypatch.setattr(api.fitz, "open", lambda p: Doc())
    assert api._render(tmp_path / "x.pdf", 1, 1.0, tmp_path / "out" / "1.jpg")
    assert seen == [True]


def test_two_threads_never_render_at_once(monkeypatch, tmp_path):
    active, peak, lock = [0], [0], threading.Lock()

    class Doc:
        page_count = 5

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __getitem__(self, i):
            class P:
                def get_pixmap(self, **kw):
                    with lock:
                        active[0] += 1
                        peak[0] = max(peak[0], active[0])
                    import time
                    time.sleep(0.02)
                    with lock:
                        active[0] -= 1

                    class X:
                        def tobytes(self, *a, **k):
                            return b"jpg"
                    return X()
            return P()

    monkeypatch.setattr(api.fitz, "open", lambda p: Doc())
    ts = [threading.Thread(target=api._render, args=(tmp_path / "x.pdf", i + 1, 1.0, tmp_path / f"{i}.jpg"))
          for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert peak[0] == 1
