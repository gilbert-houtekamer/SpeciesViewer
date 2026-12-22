#!/usr/bin/env python3
"""
svrRebuildAllWebsites — re-render EVERY album's website (and optionally the
master's) with the current templates and code.

WHY
The site is generated. When a template, a token or a bit of render code is
fixed, nothing on the server changes until each site is rebuilt — and the
existing tools rebuild exactly one thing: the ACTIVE album, or the master. After
a fix like "%%90%% resolved to the wrong web root" or "the English blog index
said Titel", there was no way to sweep the fix across all the albums short of
selecting each one by hand and clicking through the dialogs.

WHAT IT DOES NOT DO
It never changes which album is active. The GUI's config is read for the master
paths and the SFTP password only; each album is rebuilt through a config built
in memory for that album alone. Nothing is persisted, so a sweep cannot leave
the app pointing somewhere the user did not put it.

SAFETY
  * Dry run is the DEFAULT: it lists what it would rebuild and stops.
  * One album failing does not stop the sweep — it is reported and the run
    continues, with a non-zero exit if anything failed.

USAGE  (from the speciesviewer/ directory, with it on the import path)
  set PYTHONPATH=.        (PowerShell: $env:PYTHONPATH = ".")
  python batch/svrRebuildAllWebsites.py                  # dry run
  python batch/svrRebuildAllWebsites.py --apply
  python batch/svrRebuildAllWebsites.py --apply --only costa
  python batch/svrRebuildAllWebsites.py --apply --blogs  # blogs too, not just species pages
  python batch/svrRebuildAllWebsites.py --apply --master # albums AND the master
  python batch/svrRebuildAllWebsites.py --apply --master --no-albums   # master only
  python batch/svrRebuildAllWebsites.py --apply --no-trips   # leave the trips alone

TRIPS
A trip's pages are not re-rendered here (that is publishing the trip). They are
SENT as they are in the trip folder (engine.trip_site_send): every computer
has its own local website, so a trip published on the other one shows broken
pictures until its files are sent. Only trips on the site's trip list.
"""
import argparse
import configparser
import logging
import os
import posixpath
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

logger = logging.getLogger("speciesviewer")

# What a full album rebuild consists of, in order. Species pages are the point;
# the blogs are opt-in because they are slower and re-upload every blog picture.
STEP_WEBSITE = "website"
STEP_BLOGS = "blogs"


def _album_dirs(virttrips_root):
    """Every album under the albums root — a directory holding a virttrip.ini."""
    if not virttrips_root or not os.path.isdir(virttrips_root):
        return []
    out = []
    for name in sorted(os.listdir(virttrips_root)):
        path = os.path.join(virttrips_root, name)
        if os.path.isdir(path) and os.path.isfile(os.path.join(path, "virttrip.ini")):
            out.append(path)
    return out


def _album_web_root(album_dir, trips_folder):
    """The album's web root: <trips folder>/<web identity>/.

    The web identity is the album's own `web_slug` when it has one (WP4's
    explicit identity), else `trip_name`, else the folder name — the same
    precedence the rest of the app uses, so an album whose folder name differs
    from its published slug ('costa-ricadb' -> /trips/costa-rica/) still lands
    on its real site. The folder name alone would publish to the wrong place."""
    from utils.virttrip_config import read_virttrip_ini
    try:
        ini = read_virttrip_ini(album_dir) or {}
    except Exception:
        ini = {}
    slug = ((ini.get("web_slug") or "").strip()
            or (ini.get("trip_name") or "").strip()
            or Path(album_dir).name)
    return f"{trips_folder.rstrip('/')}/{slug}/"


def _trip_dirs(trips_root):
    """Every trip under the trips root that has pages to send — a directory
    holding a trip.ini and a web/ folder (a trip never frozen has none)."""
    from engine.trip_site_send import is_built
    if not trips_root or not os.path.isdir(trips_root):
        return []
    out = []
    for name in sorted(os.listdir(trips_root)):
        path = os.path.join(trips_root, name)
        if (not name.startswith(".") and not name.startswith("._")
                and os.path.isfile(os.path.join(path, "trip.ini")) and is_built(path)):
            out.append(path)
    return out


def _trip_identity(trip_dir):
    """(trip_name as the trip list knows it, web slug) of a trip folder."""
    from engine.cover_publish import read_collection, _clean
    ini = read_collection(trip_dir, "trip")
    name = _clean(ini.get("trip_name")) or Path(trip_dir).name
    return name, (_clean(ini.get("web_slug")) or name)


def _send_trips(trips, trips_folder, config, ok, failed):
    """Send each listed trip's built pages, and its picture and banner."""
    from engine.cover_publish import publish_cover, _clean
    from engine.publish_index import advertised_rows
    from engine.sftplib import open_site
    from engine.trip_site_send import send_trip
    listed = advertised_rows(config.get("websettings", "base_url", fallback=""),
                             config.get("master", "masterbiotawebroot",
                                        fallback="/nature/"))
    if listed is None:
        print("\n=== trips ===\n  FAILED: could not read the site's trip list, "
              "so no trip was sent.")
        failed.append("(trips)")
        return
    for trip_dir in trips:
        name, slug = _trip_identity(trip_dir)
        web_root = f"{trips_folder.rstrip('/')}/{slug}/"
        print(f"\n=== trip {name} ({web_root}) ===")
        if name not in listed:
            print("  not on the trip list — left alone")
            continue
        try:
            # A fresh site per trip: an SFTP site keeps one upload cache open.
            site = open_site(password=_clean(config.get("websettings", "Sftppwd",
                                                        fallback="")))
            site.connect()
            try:
                sent, same, bad = send_trip(site, trip_dir, web_root)
            finally:
                site.disconnect()
            print(f"  pages and pictures: {sent} sent, {same} already there"
                  + (f", {bad} FAILED (see the log)" if bad else ""))
            said, _stale = publish_cover(trip_dir, "trip", web_root=web_root)
            print(f"  cover: {said}")
            (failed.append(f"trip {name}") if bad else ok.append(f"trip {name}"))
        except Exception as e:
            logger.warning(f"trip {name}: sending failed: {e}", exc_info=True)
            print(f"  FAILED: {e}")
            failed.append(f"trip {name}")


def _trips_folder(gui_cfg):
    """The web folder every trip/album site sits in ('/trips'). Taken from the
    active album's (or trip's) configured web root rather than hard-coded, so a
    site laid out differently still works."""
    # posixpath directly, not engine.websupport.webParent: importing websupport
    # here would drag in engine.projectlib, which imports websupport back.
    for section, key in (("virttrip", "virttripbiotawebroot"),
                         ("trip", "tripbiotawebroot"),
                         ("repository", "biotawebroot")):
        root = (gui_cfg.get(section, key, fallback="") or "").strip()
        parent = posixpath.dirname(root.replace("\\", "/").rstrip("/")) if root else ""
        if parent and parent != "/":
            return parent
    return "/trips"


def _config_for(album_dir, web_root, gui_cfg):
    """A standalone config for rebuilding THIS album. Mirrors what
    utils.batch_config.generate_svconfig_ini writes for virttrip_mode, but in
    memory and for an album that is not the active one."""
    master_db = gui_cfg.get("master", "masterbiotadatabase", fallback="")
    master_web = gui_cfg.get("master", "masterbiotawebroot", fallback="/nature/")
    cfg = configparser.ConfigParser()
    cfg["repository"] = {
        "BiotaDatabase": album_dir,
        "BiotaWebRoot": web_root,
        "ReferenceSpecies": os.path.join(master_db, "metadata", "active", "species.csv"),
    }
    cfg["master"] = {"MasterBiotaDatabase": master_db, "MasterBiotaWebRoot": master_web}
    cfg["project"] = {"PictureDirectory": ""}
    cfg["debug"] = {"Classification": "0", "SpeciesFound": "0"}
    cfg["websettings"] = {
        "Sftppwd": gui_cfg.get("websettings", "Sftppwd", fallback=""),
        "base_url": gui_cfg.get("websettings", "base_url", fallback=""),
    }
    cfg["blogconfig"] = {
        "minimum_score": gui_cfg.get("blogconfig", "minimum_score", fallback="0"),
        "auto_create_blogs": "False",     # a sweep never invents new blog drafts
    }
    return cfg


def _hms(seconds):
    """'42s' / '3m12s' — a sweep of 17 albums runs into the minutes, and a bare
    second count stops being readable there."""
    seconds = int(round(seconds))
    return f"{seconds}s" if seconds < 60 else f"{seconds // 60}m{seconds % 60:02d}s"


class _Args:
    """The batch modules take (args, config); only `config` is read inside
    main(). This stands in for the argparse namespace their CLI builds."""
    config = ""


def _run_step(step, cfg):
    if step == STEP_WEBSITE:
        import batch.svv4BuildWebsite as mod
    else:
        import batch.svv6RedoBlog as mod
    mod.main(_Args(), cfg)


def _master_species_count(config):
    """How many master species have a picture - the size of a master rebuild.

    Read straight from the master's committed species.csv rather than by loading
    the whole project: the listing has to stay instant, and the count from the
    very file the rebuild renders from is honest enough for a preview. Returns
    None when it cannot be read, and the caller then says "every species page"
    rather than inventing a number."""
    master_db = config.get("master", "masterbiotadatabase", fallback="")
    path = os.path.join(master_db, "metadata", "active", "species.csv")
    if not os.path.isfile(path):
        return None
    try:
        import csv
        with open(path, newline="", encoding="utf-8") as f:
            return sum(1 for row in csv.DictReader(f, delimiter=";")
                       if (row.get("Level") or "").strip().upper().endswith("SPECIES")
                       and (int(row.get("iPicturesWithJPGsThisRun") or 0)
                            + int(row.get("iPicturesWithJPGsCollection") or 0)) > 0)
    except Exception as e:
        logger.warning(f"could not count the master species in {path}: {e}")
        return None


def main(args, config):
    from utils.config import get_virttrips_root

    # The two halves of an album refresh are independent. The species pages
    # move JPGs (cached, but it walks the whole tree); the blogs are HTML only.
    # After an HTML-only fix, re-running the pages costs a lot for no change.
    steps = []
    if getattr(args, "blogs", False):
        steps.append(STEP_BLOGS)        # blogs first, then the species pages
    if getattr(args, "website", True):
        steps.append(STEP_WEBSITE)

    virttrips_root = get_virttrips_root()
    trips_folder = _trips_folder(config)
    # Albums and the master are independent scopes: rebuilding only the master
    # is a normal thing to want, since it owns tripindex-nl/en.html.
    albums = (_album_dirs(virttrips_root)
              if getattr(args, "albums", True) and steps else [])
    only = (getattr(args, "only", "") or "").lower()
    if only:
        albums = [a for a in albums if only in Path(a).name.lower()]
    # An exact list (Split a Species: the albums that name the old species).
    # Not --only: that matches part of a name, so "costa" took "costarica2" too.
    names = getattr(args, "album_names", None)
    if names is not None:
        want = {n.lower() for n in names}
        albums = [a for a in albums if Path(a).name.lower() in want]
    # A master rebuild of these species only (their pages, parents, all-species).
    only_species = list(getattr(args, "only_species", None) or [])

    apply_it = getattr(args, "apply", False)
    do_master = getattr(args, "master", False)
    from utils.config import get_trips_root
    # Opt-in for a caller that does not say (Split a Species rebuilds a few
    # albums and must not send every trip); the window and the script do say.
    trips = _trip_dirs(get_trips_root()) if getattr(args, "trips", False) else []

    # Describe only the scopes actually in play. A master-only run used to print
    # the albums root, the web folder and "Albums: 0" above one bare path - three
    # lines about the half that was switched off, and none of them a sentence.
    album_scope = bool(albums or (getattr(args, "albums", True) and steps))
    if not album_scope and not do_master and not trips:
        print("Nothing to rebuild.")
        return 0

    if album_scope:
        what = " and ".join("species pages" if st == STEP_WEBSITE else "blog HTML"
                            for st in steps) or "nothing"
        print(f"Rebuilding {what} for {len(albums)} album(s) under {trips_folder}, "
              f"read from {virttrips_root or '(albums root not configured)'}:")
        for a in albums:
            print(f"  {Path(a).name:28} -> {_album_web_root(a, trips_folder)}")
    if trips:
        print(f"{chr(10) if album_scope else ''}Sending the pages already made for "
              f"{len(trips)} trip(s) - nothing is re-rendered; trips not on the "
              f"trip list are left alone:")
        for t in trips:
            name, slug = _trip_identity(t)
            print(f"  {name:28} -> {trips_folder.rstrip('/')}/{slug}/")
    if do_master:
        master_web = config.get('master', 'masterbiotawebroot', fallback='/nature/')
        n = _master_species_count(config)
        how_many = f"all {n} species pages" if n else "every species page"
        if only_species:
            how_many = ("the pages of " + ", ".join(only_species)
                        + ", their family pages")
        print(f"{chr(10) if album_scope else ''}Re-rendering {how_many} of the master "
              f"and copying them to {master_web}, together with the all-species "
              f"overviews and the stylesheet.")

    if not apply_it:
        # The window says it in its own words; the script names its flag.
        print("\nNothing was rebuilt yet: press Rebuild… to do it."
              if getattr(args, "from_window", False)
              else "\nDRY RUN — nothing was rebuilt. Re-run with --apply.")
        return 0

    started = time.time()
    ok, failed = [], []
    # The trip list first: a website that started empty (a master opened on
    # another computer) had none, and the album covers below are only sent for
    # albums the site lists. Re-sends the list as it is — adds or drops nothing.
    if albums or trips:
        print("\n=== trip list ===")
        try:
            import batch.svrRepublishTripList as tl
            first = (albums or trips)[0]
            tl.main(_Args(), _config_for(first, _album_web_root(first, trips_folder), config))
            print("  sent")
        except Exception as e:
            logger.warning(f"trip list: {e}", exc_info=True)
            print(f"  FAILED: {e}")
            failed.append("(trip list)")
    for album_dir in albums:
        name = Path(album_dir).name
        web_root = _album_web_root(album_dir, trips_folder)
        print(f"\n=== {name} ({web_root}) ===")
        cfg = _config_for(album_dir, web_root, config)
        try:
            for step in steps:
                print(f"  {step} …")
                _run_step(step, cfg)
            # The trip list's picture and banner: sent once when the album was
            # listed, and in no step above — a website that started empty (a
            # master opened on another computer) had none. Two small files;
            # an album not on the trip list is left alone. Never raises.
            from engine.cover_publish import publish_cover
            said, _stale = publish_cover(album_dir, "album", web_root=web_root)
            print(f"  cover: {said}")
            ok.append(name)
        except Exception as e:
            # One bad album must not end the sweep — the whole point is to get
            # the fix onto every site that CAN take it.
            logger.warning(f"{name}: {step} failed: {e}", exc_info=True)
            print(f"  FAILED ({step}): {e}")
            failed.append(f"{name} [{step}]")

    if trips:
        _send_trips(trips, trips_folder, config, ok, failed)

    if do_master:
        print("\n=== master site ===")
        try:
            import batch.svMasterRebuildWeb as mod
            mcfg = configparser.ConfigParser()
            master_db = config.get("master", "masterbiotadatabase", fallback="")
            master_web = config.get("master", "masterbiotawebroot", fallback="/nature/")
            mcfg["repository"] = {
                "BiotaDatabase": master_db,
                "BiotaWebRoot": master_web,
                "ReferenceSpecies": os.path.join(master_db, "metadata", "active", "species.csv"),
            }
            mcfg["master"] = {"MasterBiotaDatabase": "", "MasterBiotaWebRoot": master_web}
            mcfg["project"] = {"PictureDirectory": ""}
            mcfg["debug"] = {"Classification": "0", "SpeciesFound": "0"}
            mcfg["websettings"] = {
                "Sftppwd": config.get("websettings", "Sftppwd", fallback=""),
                "base_url": config.get("websettings", "base_url", fallback=""),
            }
            m0 = time.time()
            margs = _Args()
            margs.only_species = only_species
            mod.main(margs, mcfg)
            print(f"  master finished in {_hms(time.time() - m0)}")
            ok.append("(master)")
        except Exception as e:
            logger.warning(f"master rebuild failed: {e}", exc_info=True)
            print(f"  FAILED: {e}")
            failed.append("(master)")

    print(f"\nRebuilt {len(ok)} of {len(ok) + len(failed)} in {time.time() - started:.0f}s.")
    if failed:
        print("Failed: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    from utils.runtime_files import svconfig_path
    parser = argparse.ArgumentParser(description="Rebuild every album website")
    parser.add_argument("--config", type=str,
                        default=os.environ.get("SVCONFIG") or str(svconfig_path()))
    parser.add_argument("--apply", action="store_true",
                        help="actually rebuild (default is a dry run)")
    parser.add_argument("--only", default="",
                        help="only albums whose folder name contains this text")
    parser.add_argument("--blogs", action="store_true",
                        help="re-link the album blogs (HTML only, no pictures moved)")
    parser.add_argument("--no-website", dest="website", action="store_false",
                        help="skip the species pages (with --blogs: blogs only, "
                             "the cheap path after an HTML-only fix)")
    parser.add_argument("--master", action="store_true",
                        help="rebuild the master site as well")
    parser.add_argument("--no-trips", dest="trips", action="store_false",
                        help="do not send the trips' pages")
    parser.add_argument("--no-albums", dest="albums", action="store_false",
                        help="skip the albums (with --master: rebuild ONLY the master)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(levelname)s %(message)s")
    # The GUI's own config supplies the master paths + SFTP password; the album
    # paths are derived per album, never read from (or written to) the active one.
    from utils.config import _config
    sys.exit(main(args, _config))
