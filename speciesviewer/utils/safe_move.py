"""Move one file, or leave everything as it was.

ONE JOB: move `src` to `dest`. INVARIANT: never overwrites, and after a failure
the file is where it was, with no half copy at the destination.

Not shutil.move: for a file another program holds open (PhotoLab), Windows
refuses the rename, shutil.move then COPIES the file and fails on removing the
original, so the file ends up in both places.
"""
import errno
import os
import shutil
from pathlib import Path

_OTHER_DISK = {errno.EXDEV}
_WIN_OTHER_DISK = 17                 # ERROR_NOT_SAME_DEVICE


def move_file(src, dest) -> Path:
    """Move `src` to the full path `dest`; returns it. Raises OSError when the
    file did not move, FileExistsError when `dest` is taken."""
    src, dest = Path(src), Path(dest)
    if dest.exists():
        raise FileExistsError(errno.EEXIST, "a file with this name is already there",
                              str(dest))
    size = src.stat().st_size
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(src, dest)
    except OSError as e:
        if e.errno not in _OTHER_DISK and getattr(e, "winerror", None) != _WIN_OTHER_DISK:
            raise
        try:
            shutil.copy2(src, dest)
            if dest.stat().st_size != size:
                raise OSError(errno.EIO, "the copy is not complete", str(dest))
            os.remove(src)
        except OSError:
            if src.exists():
                dest.unlink(missing_ok=True)
            raise
    if src.exists() or not dest.exists() or dest.stat().st_size != size:
        raise OSError(errno.EIO, "the file did not move", str(src))
    return dest
