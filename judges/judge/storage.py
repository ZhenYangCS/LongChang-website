from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile


@contextmanager
def _atomic_output(path, *, overwrite):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="wb", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp",
                                         delete=False) as stream:
            temporary = Path(stream.name)
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
        if overwrite:
            temporary.replace(path)
        else:
            os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_json_atomic(path, value, *, overwrite=True):
    content = json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8", errors="backslashreplace")
    with _atomic_output(path, overwrite=overwrite) as stream:
        stream.write(content)
