"""After a merge into the master, its working copies go — only those the
master has at the same path with the same size (engine/merge_copies.py)."""
from engine import merge_copies


def _put(p, data: bytes):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def test_only_same_size_twins_go_and_the_folder_stays(tmp_path):
    master = tmp_path / "master"
    frozen = master / "metadata" / "review" / "run" / "frozen"
    sp = "animalia/aves/anas"
    _put(frozen / "biota" / sp / "a.jpg", b"x" * 10)
    _put(master / "biota" / sp / "a.jpg", b"y" * 10)            # same size: goes
    _put(frozen / "biota" / sp / "b.jpg", b"x" * 10)
    _put(master / "biota" / sp / "b.jpg", b"y" * 9)             # other size: stays
    _put(frozen / "biota" / "other" / "c.html", b"page")        # not in the master: stays
    _put(frozen / "biota" / "gone" / "d.jpg", b"z" * 3)
    _put(master / "biota" / "gone" / "d.jpg", b"z" * 3)
    _put(frozen / "biota" / sp / "._a.jpg", b"m")               # Mac file: never ours
    _put(frozen / "frozen_data_files.csv", b"list")

    found = merge_copies.plan(frozen, master)
    assert sorted(p.name for p in found["remove"]) == ["a.jpg", "d.jpg"]
    assert found["bytes"] == 13 and found["kept"] == 2
    assert merge_copies.apply(frozen, found) == (2, 13)

    assert not (frozen / "biota" / sp / "a.jpg").exists()
    assert (frozen / "biota" / sp / "b.jpg").exists()
    assert (frozen / "biota" / "other" / "c.html").exists()
    assert (frozen / "biota" / sp / "._a.jpg").exists()
    assert not (frozen / "biota" / "gone").exists()             # emptied folder goes
    assert (frozen / "biota").is_dir()                          # the commit can run again
    assert (frozen / "frozen_data_files.csv").exists()          # the lists stay
    assert (master / "biota" / sp / "a.jpg").exists()           # the master is untouched


def test_the_tool_refuses_a_trip_and_skips_an_unfinished_commit(tmp_path, capsys):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "clear_tool", Path(__file__).resolve().parent.parent / "tools" / "svr_clear_merge_copies.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    trip = tmp_path / "tripdb"
    (trip / "biota").mkdir(parents=True)
    (trip / "trip.ini").write_text("[x]\n", encoding="utf-8")
    assert tool.main([str(trip)]) == 2

    master = tmp_path / "master"
    for run, state in (("done", "True"), ("half", "False")):
        frozen = master / "metadata" / "review" / run / "frozen"
        _put(frozen / "biota" / "a.jpg", b"x")
        (frozen.parent / "statemachine.ini").write_text(
            f"[state]\nsv6freeze = True\nsv7writecommit = {state}\n", encoding="utf-8")
    _put(master / "biota" / "a.jpg", b"x")
    assert tool.main([str(master), "--apply"]) == 0
    assert not (master / "metadata/review/done/frozen/biota/a.jpg").exists()
    assert (master / "metadata/review/half/frozen/biota/a.jpg").exists()
    assert "half: skipped" in capsys.readouterr().out


def test_lists_go_only_with_lists_and_the_run_own_lists_stay(tmp_path, capsys):
    """--lists: a finished run's copies of the whole master's lists go; its
    own small lists stay; an unfinished run keeps everything."""
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "clear_tool2", Path(__file__).resolve().parent.parent / "tools" / "svr_clear_merge_copies.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)

    master = tmp_path / "master"
    (master / "biota").mkdir(parents=True)
    for run, state in (("done", "True"), ("half", "False")):
        d = master / "metadata" / "review" / run
        for name in tool.MASTER_LISTS + ("species.csv",):
            _put(d / "frozen" / name, b"K:\\SV Demo\\x;1\n")
        for name in ("species.csv", "data_files.csv"):
            _put(d / name, b"own")
        (d / "statemachine.ini").write_text(
            f"[state]\nsv6freeze = True\nsv7writecommit = {state}\n", encoding="utf-8")

    # the master's own species list covers what the copies name
    names = b"Level;ScientificName\nLevel.SPECIES;anas crecca\n"
    _put(master / "metadata/active/speciescollection.csv", names)
    for run in ("done", "half"):
        for n in ("speciescollection.csv", "speciescollection.csvold"):
            _put(master / "metadata/review" / run / "frozen" / n, names)

    _put(master / "metadata/review/master_partial/frozen/allspecies.csv", b"x")  # Rebuild's own
    assert tool.main([str(master), "--lists"]) == 0             # dry run: nothing goes
    assert (master / "metadata/review/done/frozen/allspecies.csv").exists()
    assert tool.main([str(master), "--apply"]) == 0             # without --lists: lists stay
    assert (master / "metadata/review/done/frozen/allspecies.csv").exists()

    assert tool.main([str(master), "--lists", "--apply"]) == 0
    done = master / "metadata" / "review" / "done"
    assert not any((done / "frozen" / n).exists() for n in tool.MASTER_LISTS)
    assert (done / "frozen" / "species.csv").exists()
    assert (done / "species.csv").exists() and (done / "data_files.csv").exists()
    half = master / "metadata" / "review" / "half"
    assert all((half / "frozen" / n).exists() for n in tool.MASTER_LISTS)
    assert (master / "metadata/review/master_partial/frozen/allspecies.csv").exists()
    assert "Removed 5 lists" in capsys.readouterr().out


def _merged(tmp_path, collection=b"Level;ScientificName\nLevel.SPECIES;anas crecca\n"):
    active, frozen = tmp_path / "active", tmp_path / "frozen"
    for n in ("data_files.csv", "data_pictures.csv"):
        _put(active / n, b"the same " + n.encode())
        _put(frozen / f"frozen_{n}", b"the same " + n.encode())
    _put(active / "speciescollection.csv",
         b"Level;ScientificName\nLevel.SPECIES;anas crecca\nLevel.SPECIES;anas acuta\n")
    _put(frozen / "speciescollection.csv", collection)
    _put(frozen / "allspecies.csv", b"x")
    _put(frozen / "species.csv", b"the run's own")
    _put(frozen / "._species.csv", b"m")
    return frozen, active


def test_after_the_commit_the_copies_of_the_masters_lists_go(tmp_path):
    frozen, active = _merged(tmp_path)
    msg = merge_copies.clear_lists(frozen, active)
    assert msg.startswith("Cleaned up 4 temporary copies") and "stay" not in msg
    assert sorted(p.name for p in frozen.iterdir()) == ["._species.csv", "species.csv"]
    assert len(list(active.iterdir())) == 3                      # the master is untouched
    assert merge_copies.clear_lists(frozen, active) == ""        # a second time: nothing


def test_a_list_that_differs_from_the_masters_stays(tmp_path):
    frozen, active = _merged(
        tmp_path, b"Level;ScientificName\nLevel.SPECIES;only here\n")
    (active / "data_files.csv").write_bytes(b"the same data_files.cs?")   # same size, other text
    msg = merge_copies.clear_lists(frozen, active)
    assert (frozen / "speciescollection.csv").exists()
    assert (frozen / "frozen_data_files.csv").exists()
    assert not (frozen / "frozen_data_pictures.csv").exists()
    assert "2 stay" in msg


def test_an_unreadable_master_list_keeps_the_copies(tmp_path):
    frozen, active = _merged(tmp_path)
    for p in active.iterdir():
        p.unlink()
    merge_copies.clear_lists(frozen, active)
    assert (frozen / "speciescollection.csv").exists()
    assert (frozen / "frozen_data_files.csv").exists()
    assert (frozen / "frozen_data_pictures.csv").exists()


def test_the_commit_step_says_a_finished_merge_is_finished(tmp_path):
    import pytest
    import batch.sv7WriteCommit as sv7
    from engine import SVException

    class P:
        def ReviewFrozen(self): return str(tmp_path)
        def isMasterRepository(self): return True
    (tmp_path / "species.csv").write_text("x")
    with pytest.raises(SVException, match="already in the master"):
        sv7.checkFrozenData(P())
