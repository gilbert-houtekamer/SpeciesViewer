"""
svMasterRebuildWeb — force a FULL re-render of every master website page, then upload.

Why this exists
---------------
Normal master builds (sv5BuildWebsite) render in "New" mode: only taxa/species
that gained pictures this run are re-rendered. That is right for incremental
publishing, but it means a change to a SHARED TEMPLATE (e.g. the species search
box added to allspecies-*/vogelordepage-*) reaches the master only piecemeal —
a family page updates only the next time that family happens to gain a photo.

This batch re-renders EVERY published taxon/species page (force_all) and uploads
the biota tree, so a template change lands everywhere at once.

What it deliberately does NOT do
--------------------------------
It is HTML-only and publish-only:
  * getSkipJPGs()=True during render — no full-size JPGs are copied into frozen;
    the master's biota JPGs already exist on the server, and cachedUpload skips
    unchanged files. We are refreshing HTML, not re-shipping images.
  * It NEVER freezes or commits data (no sv6Freeze / sv7 commitProjectFiles).
    The master's active CSVs are untouched — this only re-renders and uploads
    web pages. See project_species_csv_incident / project_ghost_row_incident for
    why we keep website re-render strictly separate from data commit.

Output routing is the standard "New" → ReviewFrozen()/biota; force_all only
changes SELECTION, not where pages land, so the existing upload path
(sv7WriteCommit.putRecursiveTreeWeb, which ships frozen/biota) is used unchanged.

That upload path also refreshes 'includes web/animals.css' + the map library
(sv7WriteCommit.putSharedWebAssets). It has to: the master's stylesheet was
written once when the master repository was created and no rebuild ever replaced
it, so a CSS fix reached every album (svv4BuildWebsite uploads it) but never the
master site itself.
"""

import argparse
import configparser
import os
import sys
import time
import logging

if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

import engine
import engine.projectlib
import engine.speciesclassification
import engine.specieslib
from engine.specieslib import Level
import engine.statemachine
import batch.sv7WriteCommit as sv7WriteCommit
from batch.sv5BuildWebsite import makeIntroPages
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path
from utils.mac_files import rmtree as mac_rmtree  # tolerates the Mac's ._ files

logger = logging.getLogger("speciesviewer")


PARTIAL = "master_partial"      # the staging tree of a rebuild of a few species


def _has_pictures(s) -> bool:
    return (int(s.get('iPicturesWithJPGsThisRun', 0) or 0)
            + int(s.get('iPicturesWithJPGsCollection', 0) or 0)) > 0


def touched_pages(species_dict, files_dict, scis):
    """The pages a change to `scis` touches: (taxa, species).

    species = those of `scis` that a full rebuild would give a page (pictures,
    and a JPG of its list really in the files — makeWebDirectories' own test).
    taxa = every ancestor of ANY of `scis` up to 'biota', each once, that a full
    rebuild renders (it has pictures) — the old species' family too, even when
    the old species itself has no page any more: its list lost a member."""
    species, taxa, seen = [], [], set()
    for sci in scis:
        s = species_dict.get(sci)
        if s is None:
            continue
        if (s.get('Level') == Level.SPECIES and _has_pictures(s)
                and any(os.path.basename(j) in files_dict for j in s.get('JPGmap') or [])):
            species.append(sci)
        up = s.get('Up') or ""
        while up and up in species_dict and up not in seen:
            seen.add(up)
            if _has_pictures(species_dict[up]):
                taxa.append(up)
            nxt = species_dict[up].get('Up') or ""
            up = "" if nxt == up else nxt
    return taxa, species


def _clear_partial_stage(MyProject):
    """Empty this build's OWN staging tree (metadata/review/master_partial/frozen:
    HTML rendered by the previous partial build, nothing else), so the upload,
    which ships the whole tree, ships only the pages of this build."""
    import shutil
    frozen = MyProject.ReviewFrozen()
    if os.path.basename(os.path.dirname(frozen)) == PARTIAL and os.path.isdir(frozen):
        mac_rmtree(frozen)


def _render_partial(MyProject, only):
    """Render the pages `only` touches, with the full rebuild's own functions,
    into the staging tree; then the all-species pages and the intro."""
    sd = MyProject.sp.species_dict
    taxa, species = touched_pages(sd, MyProject.files_dict, only)
    logger.info(f"MasterRebuildWeb: {len(species)} species page(s) and {len(taxa)} "
                f"parent page(s) for {', '.join(only)}.")
    MyProject.setAllOrNew('New')
    MyProject.force_all = True          # as a full rebuild: hasWebPage() reads it
    from utils.languages import site_languages
    for language in site_languages():
        MyProject.setLanguage(language)
        for t in taxa:
            MyProject.makeWebLevel(sd[t], 'New')
        for s in species:
            MyProject.makeSpeciesWebDirectory(s, 'New')
        MyProject.makeAllSpeciesPage('biota', language)
    makeIntroPages(MyProject)
    return [sd[s].get('TargetPath', '') for s in species if sd[s].get('TargetPath')]


def main(args, config):
    starttime = time.time()
    # A rebuild of a few species (after Split a Species): their pages, their
    # parents' pages, the all-species pages. Same render and upload code as
    # the full rebuild, so the pages are the same.
    only = [s.strip().lower() for s in (getattr(args, "only_species", None) or [])
            if s and s.strip()]

    MyProject = engine.projectlib.Project(config.get("repository", "BiotaDatabase"),
                                          config.get("project", "PictureDirectory"),
                                          config.get("repository", "BiotaWebRoot"))
    MyProject.initMasterAndTrip(config, inittrip=True)

    # In master_mode there is no [trip] section, so MyProject.Trip is None (→ correct
    # "Alle soorten" master breadcrumbs). But projectName still defaults to the active
    # trip's name (PictureDirectory stem), which would land the rebuilt pages under
    # review/<trip>/. Pin a dedicated name so the local frozen tree is isolated at
    # <master>/metadata/review/master_rebuild/frozen.
    MyProject.projectName = PARTIAL if only else "master_rebuild"

    sc = engine.speciesclassification.SpeciesClassification(MyProject)
    MyProject.registerSpeciesClassification(sc)
    sp = engine.specieslib.Species(MyProject)
    MyProject.registerSpecies(sp)

    # Read the FULL committed master collection from active/ — NOT readProject(),
    # which reads the species list from review/<projectName>/species.csv (the subset
    # for a trip being ingested, which does not exist for a standalone rebuild).
    MyProject.readMasterCommitted()

    # No recognized species → no 'biota' root; nothing to rebuild.
    if 'biota' not in MyProject.sp.species_dict:
        logger.info("MasterRebuildWeb: no recognized species — nothing to rebuild.")
        return engine.statemachine.nothing_to_do("no species — nothing to rebuild.")

    if only:
        _clear_partial_stage(MyProject)
        saveSkipJPGs = MyProject.getSkipJPGs()
        MyProject.setSkipJPGs(True)
        try:
            folders = _render_partial(MyProject, only)
        finally:
            MyProject.setSkipJPGs(saveSkipJPGs)
        logger.info(f"MasterRebuildWeb: rendered in {time.time() - starttime:.1f}s.")
        if getattr(args, "upload", True):
            sv7WriteCommit.putRecursiveTreeWeb(MyProject, config)
            # the full-size pictures of these species only, at their place now
            sv7WriteCommit.putAllPictures(MyProject, config, folders=folders)
        logger.info(f"✅ MasterRebuildWeb ({len(only)} species) complete in "
                    f"{time.time() - starttime:.1f}s.")
        return "Successfully run."

    # HTML-only: do not copy full-size JPGs into frozen (they already exist on
    # the server; the small-JPG resize/upload in putRecursiveTreeWeb still runs
    # and is cache-skipped for unchanged files).
    # Rough species-page total for the progress heartbeat (an upper bound: not
    # every species with pictures ends up with a renderable page, but close enough
    # to give the multi-minute render a sense of scale).
    species_total = sum(
        1 for s in MyProject.sp.species_dict.values()
        if s.get('Level') == Level.SPECIES
        and (int(s['iPicturesWithJPGsThisRun']) + int(s['iPicturesWithJPGsCollection'])) > 0
    )

    saveSkipJPGs = MyProject.getSkipJPGs()
    MyProject.setSkipJPGs(True)
    try:
        from utils.languages import site_languages
        for language in site_languages():
            MyProject.setLanguage(language)
            counter = {'n': 0}

            def _tick(lang=language, c=counter):
                c['n'] += 1
                if c['n'] % 250 == 0:
                    logger.info(f"  {lang.upper()}: rendered {c['n']} / ~{species_total} species pages…")

            # force_all=True: re-render every published taxon/species, not just
            # those with new pictures this run. Output stays in frozen/ ("New").
            MyProject.makeWebDirectories('biota', 'New', force_all=True, progress_cb=_tick)
            MyProject.makeAllSpeciesPage('biota', language)
            logger.info(f"  Re-rendered all {language.upper()} pages ({counter['n']} species + taxa).")
        makeIntroPages(MyProject)
    finally:
        MyProject.setSkipJPGs(saveSkipJPGs)

    logger.info(f"MasterRebuildWeb: local re-render complete in {time.time() - starttime:.1f}s. Uploading…")

    # Upload only — the same publish path sv7 uses (frozen/biota + summary +
    # intro + small JPGs). Does NOT commit any data CSVs.
    sv7WriteCommit.putRecursiveTreeWeb(MyProject, config)
    # Every full-size picture to its CURRENT place, every rebuild. It used to
    # be on request only (after a species-list conversion, ch.6); but pictures
    # re-filed by hand into another species (Refresh + Recount) had pages that
    # pointed at their new folder while the JPGs were only at the old one —
    # every picture on those pages broken (2026-10-21). The upload cache skips
    # what is already there, so this costs seconds once the site is current.
    sv7WriteCommit.putAllPictures(MyProject, config)

    logger.info(f"✅ MasterRebuildWeb complete in {time.time() - starttime:.1f}s.")
    return "Successfully run."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="svMasterRebuildWeb")
    parser.add_argument("--config", type=str, default=str(svconfig_path()))
    parser.add_argument("--pictures", action="store_true",
                        help="(no longer needed: every rebuild now sends each full-size "
                             "picture to its current place)")
    cli_args = parser.parse_args()
    cfg = configparser.ConfigParser()
    read_ini(cfg, cli_args.config)
    main(cli_args, cfg)
