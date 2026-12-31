from contextlib import contextmanager
from pathlib import Path
import shutil
import uuid


@contextmanager
def test_folder():
    """Keep generated test projects separate from user projects."""
    folder = (
        Path(__file__).resolve().parents[1] / ".build" / ("ipc-" + uuid.uuid4().hex)
    )
    folder.mkdir(parents=True)
    try:
        yield folder
    finally:
        shutil.rmtree(folder)
