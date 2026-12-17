"""Right-click ▸ Get crop from the RAW file.

ONE JOB: look what crops the camera maker's program left inside the selected
RAWs, say what was found, and write them when you agree. A crop that is there
already is only replaced when you tick the box for it."""

from PyQt6.QtWidgets import QCheckBox, QMessageBox, QProgressDialog

from engine import raw_crop


def _n(count, one, many):
    return f"{count} picture {one}" if count == 1 else f"{count} pictures {many}"


def summary_text(found: dict, same: int = 0, differ: int = 0) -> str:
    """`found`: {key: Found} of the pictures without a crop of their own. Of the
    pictures that have one, `same` have the crop of the RAW already, and in
    `differ` the RAW holds another one."""
    count = lambda state: sum(f.state == state for f in found.values())
    lines = []
    if count("crop"):
        lines.append(_n(count("crop"), "has a crop made in the camera maker's "
                        "program.", "have a crop made in the camera maker's program."))
    turned = sum(f.state == "crop" and f.turned for f in found.values())
    if turned:
        lines.append("The horizon was straightened too" + ("" if count("crop") == 1
                     else f" in {turned} of these") + ". That comes over with the crop.")
    if same:
        lines.append(_n(same, "already has the crop of the RAW file.",
                        "already have the crop of the RAW file."))
    if differ:
        lines.append(_n(differ, "has a different crop now. It stays, unless you tick "
                                "the box below.",
                        "have a different crop now. Those stay, unless you tick the "
                        "box below."))
    if count("none"):
        lines.append(_n(count("none"), "has no crop in the RAW file.",
                        "have no crop in the RAW file."))
    left = count("rotated") + count("old")
    if left:
        lines.append(_n(left, "has", "have") + " a crop that SpeciesViewer cannot read "
                     "yet (from Canon's DPP: a picture rotated by hand, or a crop made in "
                     "the old DPP 3; from Sony's Edit: a vertical picture, or one that "
                     "was straightened).")
    if count("closed"):
        lines.append(_n(count("closed"), "has", "have") + " a crop from Sony's Edit, but "
                     "this computer cannot read that camera's RAW files. You see the "
                     "picture as Edit cropped it, and the crop stays in the RAW.")
    if count("unread"):
        lines.append(_n(count("unread"), "could not be read.", "could not be read."))
    return "\n\n".join(lines)


def _drop_cropped_previews(collection, paths):
    """Sony's Edit put the cropped picture in the ARW. A preview we took from it before
    we knew better would be cut a second time: make it again, from the RAW."""
    from pathlib import Path
    folder_of = getattr(collection, "_cache_dir_for", None)
    from utils.preview_cache import cache_dir_for, drop_for_files
    drop_for_files(paths)
    for p in map(Path, paths):
        folder = folder_of(p) if folder_of else None
        if folder and Path(folder) != cache_dir_for(p.parent):
            (Path(folder) / (p.stem + ".jpg")).unlink(missing_ok=True)


def get_crops(parent, collection, keys, on_written) -> int:
    """Look, show, and write after your yes. `on_written(key)` per changed picture."""
    from gui.wait_picture import run_waiting
    raws = {k: collection.raw_path(k) for k in keys}
    raws = {k: str(p) for k, p in raws.items() if p and raw_crop.may_hold_crop(p)}

    def look():
        rows = raw_crop.read(raws.values())
        found, same, differ = {}, 0, {}
        for k, path in raws.items():
            f = rows[path]
            try:
                own = raw_crop.own_crop(path)
            except Exception:              # an unreadable sidecar: hands off
                found[k] = raw_crop.Found("unread")
                continue
            if own is None or f.state != "crop":
                found[k] = f
            elif raw_crop.same_crop(own, f.crop):
                same += 1
            else:
                differ[k] = f.crop
        return found, same, differ

    found, same, differ = run_waiting(parent, "Looking for crops in the RAW files…", look)
    _drop_cropped_previews(collection, [
        raws[k] for k in raws if raws[k].lower().endswith(".arw")
        and (k in differ or k not in found or found[k].state == "crop")])
    crops = {k: f.crop for k, f in found.items() if f.state == "crop"}
    box = QMessageBox(parent)
    box.setWindowTitle("Crops from the RAW files")
    box.setText(summary_text(found, same, len(differ)))
    if not crops and not differ:
        box.exec()
        return 0
    box.setInformativeText("SpeciesViewer writes the crop beside the RAW, where "
                           "PhotoLab and Lightroom read it too. The RAW itself is "
                           "not changed.")
    ok = box.addButton("Take over the crops", QMessageBox.ButtonRole.AcceptRole)
    box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(ok)
    replace = None
    if differ:
        replace = QCheckBox("Also replace the crop this picture has now" if len(differ) == 1
                            else f"Also replace the {len(differ)} crops that are there now")
        box.setCheckBox(replace)
        if not crops:                      # nothing to do until the box is ticked
            ok.setEnabled(False)
            replace.toggled.connect(ok.setEnabled)
    box.exec()
    if box.clickedButton() is not ok:
        return 0
    if replace is not None and replace.isChecked():
        crops |= differ
    # On this thread: set_crop also drops the card's cached pixmaps.
    progress = QProgressDialog("Writing the crops…", "Stop", 0, len(crops), parent)
    progress.setWindowTitle("Crops from the RAW files")
    progress.setMinimumDuration(500)
    progress.setModal(True)
    done = failed = 0
    for i, (k, crop) in enumerate(crops.items()):
        progress.setValue(i)
        if progress.wasCanceled():
            break
        res = collection.set_crop(k, crop)
        if res and (res.get("xmp") or res.get("dop")):
            done += 1
            on_written(k)
        else:
            failed += 1
    progress.setValue(len(crops))
    if failed:
        QMessageBox.warning(parent, "Crops from the RAW files",
                            f"{failed} crop(s) could not be written. The log says which.")
    return done
