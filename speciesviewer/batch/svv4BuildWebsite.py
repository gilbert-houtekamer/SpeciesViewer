#!/usr/bin/env python3
"""
svv4BuildWebsite — Virtual Trip: build and upload species web pages.

Reads the album's pictures LIVE from the master by its date range
(batch.album_source), not from per-day review CSV snapshots, then derives species
counts, generates species HTML pages and the all-species overview into the virtual
trip's frozen + web folders, and uploads via SFTP to mirror what sv7WriteCommit does
for a regular trip.

Upload steps (same as sv7WriteCommit.putRecursiveTreeWeb):
  1. Upload biota/ tree (species HTML + full-size JPGs) from frozen/biota/
  2. Upload summaries/all biota species-{nl,en}.html from web/summaries/
  3. Resize and upload small JPGs from master originals (via allspecies.csv)
"""
import csv
import os
import shutil
import sys
import configparser
import logging
import argparse
from pathlib import Path

if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

import engine.projectlib
import engine.specieslib
import engine.speciesclassification
import engine.bloglib
import engine.statemachine
from engine import SVException
from engine.websupport import jpgResizeCopy, getSmallJPG
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path

logger = logging.getLogger("speciesviewer")


def _seed_empty_kingdom_stubs(project) -> int:
    """Create a stub node page for each top-level kingdom that is present in
    the master species collection but has no pictures in this virtual trip.

    makeWebDirectories("biota", "New") skips kingdoms with iPicturesWithJPGsThisRun==0,
    so e.g. fungi/fungi-nl.html is never written for a trip without fungi.
    The all-species summary still links to it (from the collection data),
    causing a 404.  A stub page — showing 0 species for this trip — avoids that.

    A stub is created for every direct kingdom child of "biota" with zero
    trip pictures — no collection-count check, because the all-species summary
    links to all kingdoms in the classification tree regardless of master photos.

    Must be called AFTER makeWebDirectories so AllOrNew is already "New"
    (makeWebLevel uses getBiotaAllorNewDir() which maps "New" → frozen/).
    """
    biota = project.sp.species_dict.get("biota")
    if biota is None:
        return 0
    count = 0
    for leaf in project.orderedLeaves(biota.get("Leaves", [])):
        sp = project.sp.species_dict.get(leaf)
        if sp is None:
            continue
        # Seed a stub for every top-level kingdom that has no trip pictures.
        # No collection-count check: the all-species summary links to all kingdoms
        # in the classification tree regardless of whether the master has photos,
        # so we need a page even for kingdoms with iPicturesWithJPGsCollection==0.
        if int(sp.get("iPicturesWithJPGsThisRun", 0)) == 0:
            project.makeWebLevel(sp, "New")
            count += 1
    return count


def _place_standin_pages(project) -> int:
    """The intro page's group tiles (plants, fungi, dragonflies, …) link to a
    page per group. A trip gets a "no photos of this group yet" page for each
    group from sv1MakeReposity; an album never did, so an album without plants
    linked to a missing page. Put the intro-link page where the build made no
    page for that group. A real page is never replaced. Returns the count."""
    from batch.sv5BuildWebsite import STANDIN_PAGES, STANDIN_ORDERS
    web, frozen = project.getBiotaDir(), project.ReviewFrozen()
    folders = list(STANDIN_PAGES) + [
        "biota/animalia/arthropoda/insecta/" + project.introTaxonName(b) for b in STANDIN_ORDERS]
    count = 0
    for sfx in project.site_suffixes():
        standin = os.path.join(web, f"intro-link-{sfx}.html")
        if not os.path.isfile(standin):
            continue
        for folder in folders:
            rel = os.path.join(folder, f"{os.path.basename(folder)}-{sfx}.html")
            if os.path.isfile(os.path.join(frozen, rel)) or os.path.isfile(os.path.join(web, rel)):
                continue
            os.makedirs(os.path.dirname(os.path.join(frozen, rel)), exist_ok=True)
            shutil.copy(standin, os.path.join(frozen, rel))
            count += 1
    return count


def read_virttrip_days(project, virttrip_root: str, master_root: str) -> int:
    """Load the album's pictures into project.files_dict / UniquePictureName_dict,
    LIVE from the master by the album's date range — the replacement for reading the
    per-day review CSV snapshot. Returns the number of days loaded."""
    from utils.virttrip_config import read_virttrip_ini
    import batch.album_source as src
    info = read_virttrip_ini(virttrip_root) or {}
    from_date = (info.get("fromdate") or "").strip()
    to_date   = (info.get("todate")   or "").strip()
    if not (from_date and to_date):
        logger.warning("BuildWebsite: album has no fromdate/todate — nothing to load.")
        return 0
    db = src.open_master_db(master_root)
    labels = src.day_labels_in_range(db, from_date, to_date)
    for label in labels:
        src.load_day_from_master(project, db, label)
        logger.info(f"  {label}: loaded")
    return len(labels)


def _read_species_best_picks(species_csv: str) -> dict:
    """Map ScientificName -> {BestJPG, BestUPN, BestJPGPathName, TargetPath} from a
    species.csv. Used to restore the master's per-species best-pick after the
    reset-load blanks it, so the all-biota grid can still show species whose JPG
    file is not in the virtual-trip per-day extract (the image is then referenced
    from the shared master web tree by writeOneSpecies)."""
    best = {}
    if not os.path.isfile(species_csv):
        return best
    with open(species_csv, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for r in csv.DictReader(fh, delimiter=";"):
            if r.get("Level") != "Level.SPECIES":
                continue
            name = (r.get("ScientificName") or "").strip()
            if name and (r.get("BestJPG") or "").strip():
                best[name] = {
                    "BestJPG": r["BestJPG"].strip(),
                    "BestUPN": (r.get("BestUPN") or "").strip(),
                    "BestJPGPathName": (r.get("BestJPGPathName") or "").strip(),
                    "TargetPath": (r.get("TargetPath") or "").strip(),
                }
    return best


def _restore_master_best_picks(sp, master_best: dict) -> int:
    """For species the recompute left without a best-pick (their JPG file was not
    in the virtual-trip extract) but which DO have pictures this run, restore the
    master's best-pick. Without this the all-biota grid suppresses the card
    (counter > 0 but BestJPG empty). The image then resolves against the shared
    master web tree in writeOneSpecies. Returns the number restored."""
    restored = 0
    for name, spec in sp.species_dict.items():
        if spec.get("BestJPG"):
            continue
        mb = master_best.get(name)
        if not mb:
            continue
        thisrun = int(spec.get("iPicturesWithJPGsThisRun", 0) or 0)
        coll = int(spec.get("iPicturesWithJPGsCollection", 0) or 0)
        if (thisrun + coll) <= 0:
            continue
        spec["BestJPG"] = mb["BestJPG"]
        spec["BestUPN"] = mb["BestUPN"]
        spec["BestJPGPathName"] = mb["BestJPGPathName"]
        if not spec.get("TargetPath"):
            spec["TargetPath"] = mb["TargetPath"]
        restored += 1
    return restored


def main(args, config):
    virttrip_root = config.get("repository", "BiotaDatabase")
    web_root      = config.get("repository", "BiotaWebRoot")
    master_db     = config.get("master", "MasterBiotaDatabase", fallback="")

    if not master_db or not os.path.isdir(master_db):
        raise SVException(f"Master database not found: {master_db!r}")

    logger.info(f"BuildWebsite: {virttrip_root}")

    project = engine.projectlib.Project(virttrip_root, "", web_root)
    project.initMasterAndTrip(config, inittrip=False)
    # Load the trip registry (trip_banner/trip_picture) read-only from the master
    # trip_admin.csv so the banner token resolves to the trip's own banner instead
    # of the keerkringvogel default. inittrip=True is unsafe for a virttrip: it has
    # no trip.ini, so readTrip() fabricates keerkringvogel defaults and writes them
    # back into the master trip_admin.csv (corrupting the real row).
    if project.Trip is not None:
        project.Trip.read_TripAdmin()
        # Fallback for a retroactive virttrip not yet added to master: seed its
        # own banner/picture from virttrip.ini so the banner still resolves.
        from utils.virttrip_config import read_virttrip_ini
        _own = read_virttrip_ini(virttrip_root)
        project.Trip.ensureTripRegistered(_own)
        project.Trip.useOwnImages(_own)      # a banner changed since Publish
    master_web = config.get("master", "MasterBiotaWebRoot", fallback="/nature/")
    project.master_biota_web_root = master_web
    if project.Trip is not None:
        project.Trip.master_repository_web = master_web

    sc = engine.speciesclassification.SpeciesClassification(project)
    project.registerSpeciesClassification(sc)
    sp = engine.specieslib.Species(project)
    project.registerSpecies(sp)

    master_sc_csv      = os.path.join(master_db, "metadata", "active", "speciescollection.csv")
    master_species_csv = os.path.join(master_db, "metadata", "active", "species.csv")
    sc.readSpeciesCollection(master_sc_csv, False)
    # Capture the master's per-species best-pick BEFORE the reset-load below
    # blanks BestJPG (reset_all_counters=True), so RAW-only-in-extract species
    # can be restored after the recompute (see _restore_master_best_picks).
    master_best = _read_species_best_picks(master_species_csv)
    sp.readSpeciesInfo(master_species_csv, True)

    # Load the album's pictures live from the master by its date range.
    days = read_virttrip_days(project, virttrip_root, master_db)
    if days == 0:
        raise SVException("No pictures found in the album's date range.")
    logger.info(f"Loaded {days} day(s) ({len(project.files_dict)} files, "
                f"{len(project.UniquePictureName_dict)} pictures).")

    # Derive species per picture
    project.addSpeciesInformation(sp, 0)
    project.addPicturesToSpecies(sp, 0, 0)

    # Restore master best-picks for species whose JPG file was not in the extract
    # (writeOneSpecies will reference these from the shared master web tree).
    restored = _restore_master_best_picks(sp, master_best)
    if restored:
        logger.info(f"  Restored master best-pick for {restored} species not in the local extract.")

    # No recognized species anywhere in the extract → no 'biota' root, and every
    # page builder below would raise KeyError: 'biota'. Nothing to publish.
    if "biota" not in sp.species_dict:
        logger.info("No recognized species in this virtual trip — no website pages built.")
        return engine.statemachine.nothing_to_do("no species — no website pages built.")

    # Reset the all-species file tracking before building (class-level dict)
    project.resetAllSpeciesFiles()

    # Build web pages in both languages.
    # Use "New" so species HTML lands in ReviewFrozen() alongside the JPG copies,
    # enabling a single put_r_portable upload instead of two separate trees.
    # (An album extract has iPicturesWithJPGsThisRun>0 for every species, so "New"
    # already re-renders every taxon/species page — no force-all needed here.)
    for language in project.site_languages():
        project.setLanguage(language)
        project.makeWebDirectories("biota", "New")
        seeded = _seed_empty_kingdom_stubs(project)
        if seeded:
            logger.debug(f"  Seeded {seeded} kingdom stub page(s) for kingdoms not in this trip ({language.upper()}).")
        project.makeAllSpeciesPage("biota", language)
        logger.info(f"  Built {language.upper()} pages.")

    # Intro + all-species-link pages. A regular trip gets these from
    # sv5BuildWebsite, the master from svMasterRebuildWeb, and a brand-new repo
    # from sv1MakeReposity — an ALBUM was the only site that never re-rendered
    # them, so a fix to intro-nl/en.html (or to a token they use) could never
    # reach a published album.
    from batch.sv5BuildWebsite import makeIntroPages
    makeIntroPages(project)
    logger.info("  Built intro pages (NL + EN).")
    placed = _place_standin_pages(project)
    if placed:
        logger.debug(f"  Placed {placed} 'no photos of this group yet' page(s).")

    logger.info(f"BuildWebsite: local build complete ({days} day(s)).")

    # --- SFTP upload ---
    import engine.connectivity as connectivity
    if not connectivity.publish_reachable():
        logger.warning("Publish server unreachable — local build only, nothing uploaded.")
        return

    password = config.get("websettings", "Sftppwd", fallback="").strip("'")
    blog_obj = engine.bloglib.Blog(project)
    sftp = blog_obj.openSFTP(password)
    if sftp is None:
        logger.warning("Could not open SFTP — local build only.")
        return

    prefix    = sftp.remotePrefix()
    bio_web   = project.getBiotaWebRoot()    # e.g. /trips/Tucson_2023/
    frozen    = project.ReviewFrozen()       # virttrip/metadata/review/frozen/
    biota_dir = project.getBiotaDir()        # virttrip/web/

    # Ensure remote directories (virtual trips skip sv1/sv7 which create them)
    sftp.safeMkdir(prefix + bio_web.rstrip("/"))
    sftp.safeMkdir(prefix + bio_web.rstrip("/") + "/biota")
    sftp.safeMkdir(prefix + bio_web.rstrip("/") + "/summaries")
    sftp.safeMkdir(prefix + bio_web.rstrip("/") + "/admin")
    sftp.safeMkdir(prefix + bio_web.rstrip("/") + "/includes web")

    admin_dir = os.path.join(project.getRepositoryPath(), "admin")
    os.makedirs(admin_dir, exist_ok=True)
    location_cache = os.path.join(admin_dir, "FTPcache.json")
    sftp.openFTPCache(location_cache)
    # The banner (and picture) the pages name must be on the server too.
    if project.Trip is not None:
        project.Trip.uploadOwnImages(sftp, virttrip_root, prefix + bio_web)

    # Upload 'includes web/' (CSS, banner, category images).
    # sv1MakeReposity does this for regular trips; virtual trips skip sv1 so the
    # banner is missing until this step runs.
    dist_includes = Path(__file__).parent.parent / "dist" / "includes web"
    if dist_includes.is_dir():
        sftp.put_r_portable(str(dist_includes),
                            prefix + bio_web.rstrip("/") + "/includes web",
                            preserve_mtime=True)
        logger.info("  Uploaded 'includes web/' (banner/CSS).")

    # 1. Upload species HTML pages + full-size JPGs from frozen/biota/
    frozen_biota = os.path.join(frozen, "biota")
    if os.path.isdir(frozen_biota):
        sftp.put_r_portable(frozen_biota, prefix + bio_web + "biota", preserve_mtime=True)
        logger.info("  Uploaded biota tree (species pages + JPGs).")
    else:
        logger.warning(f"  frozen/biota/ not found — species pages may not have been built: {frozen_biota}")

    # 2. Upload all-species overview pages from web/summaries/
    for lang in project.site_suffixes():
        src = os.path.join(biota_dir, "summaries", f"all biota species-{lang}.html")
        if os.path.isfile(src):
            sftp.cachedUpload(src, prefix + bio_web + f"summaries/all biota species-{lang}.html",
                              preserve_mtime=True)
    logger.info("  Uploaded all-species summary pages.")

    # 2b. Upload the intro pages built above (sv7WriteCommit does the same for a
    # regular trip). Without this the album's "Biota: wat is dat?" page keeps
    # whatever was uploaded when the repository was created.
    for lang in project.site_suffixes():
        src = os.path.join(biota_dir, f"intro-{lang}.html")
        if os.path.isfile(src):
            sftp.cachedUpload(src, prefix + bio_web + f"intro-{lang}.html",
                              preserve_mtime=True)
    logger.info("  Uploaded intro pages.")

    # 3. Resize and upload small JPGs, matching sv7WriteCommit.putRecursiveTreeWeb
    allspecies_csv = os.path.join(frozen, "allspecies.csv")
    uploaded_small = 0
    if os.path.isfile(allspecies_csv):
        with open(allspecies_csv, "r", newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) < 2:
                    continue
                source    = row[0].strip().strip('"')
                webtarget = row[1].strip().strip('"').replace("\\", "/")
                try:
                    jpgResizeCopy(source)
                    small_src = getSmallJPG(source)
                    small_web = prefix + getSmallJPG(webtarget)
                    if os.path.isfile(small_src):
                        if not sftp.cachedUpload(small_src, small_web, preserve_mtime=True):
                            logger.debug(f"  Small JPG: {os.path.basename(small_src)}")
                        uploaded_small += 1
                except Exception as e:
                    logger.warning(f"  Small JPG upload failed for {source}: {e}")
    logger.info(f"  Uploaded {uploaded_small} small JPGs.")

    sftp.closeFTPCache(location_cache)
    sftp.disconnect()

    # Write the album's species-overview URL so the GUI can open it in a browser after
    # completion, the way svv3 does for the blog index.
    summary_url = project.getBiotaWebRoot().rstrip("/") + f"/summaries/all biota species-{project.first_suffix()}.html"
    from utils.runtime_files import LAST_WEBSITE_URL, runtime_path
    with open(runtime_path(LAST_WEBSITE_URL), "w") as f:
        f.write(summary_url)

    logger.info("✅ BuildWebsite complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="BuildWebsite")
    parser.add_argument("--config", type=str,
                        default=os.environ.get("SVCONFIG") or str(svconfig_path()))
    args = parser.parse_args()
    config = configparser.ConfigParser()
    read_ini(config, args.config)
    logging.basicConfig(level=logging.INFO)
    try:
        main(args, config)
    except Exception as e:
        logger.warning(f"BuildWebsite failed: {e}")
    else:
        logger.debug("BuildWebsite succeeded.")
