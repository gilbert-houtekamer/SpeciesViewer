"""Files a Mac leaves beside the real ones.

ONE JOB: say whether a file name is a macOS shadow file ('._<name>').

A Mac writes one beside every file it writes on a drive that is not formatted
for the Mac (a card, an exFAT or Windows drive such as the T7): it holds what
that file system cannot, Finder info and extended attributes. It is never a
picture, a sidecar, a page or a backup, however its name ends: '._X.jpg' is
4 KB of Mac data. Found on the demo master (2026-12-20): Read SD Card on the
Mac gave every copied file one, and the picture grid showed them as pictures
with no image; one ._ page was published to the website.

INVARIANT: every listing that turns folder contents into pictures, sidecars or
website files leaves these out. They are never deleted here: the Mac owns them.
"""
from __future__ import annotations


def is_mac_shadow(name) -> bool:
    """True for a macOS shadow file '._<name>' (a str, a Path or a path string)."""
    from pathlib import PurePath
    return PurePath(str(name)).name.startswith("._")


def rmtree(path) -> None:
    """shutil.rmtree that does not stop on a file that is already gone.

    On a drive that is not formatted for the Mac, deleting 'X' makes macOS delete
    its '._X' too. rmtree has listed '._X' already, finds it missing, and gave up
    the whole folder: Reset Trip said "Could not remove …/review/2018-11-20 after
    10 attempts" on the T7 (2026-12-20). A file that is gone is what we wanted;
    any other error still stops the delete, as before."""
    import shutil

    def _onexc(func, p, exc):
        if isinstance(exc, FileNotFoundError):
            return
        raise exc

    shutil.rmtree(path, onexc=_onexc)
