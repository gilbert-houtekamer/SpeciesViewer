import argparse
import configparser
import os
from pathlib import Path
import sys
import time
from datetime import datetime, date
from collections import OrderedDict
import csv
import engine.projectlib
import logging

if __name__ == "__main__":
    scriptpath = os.path.dirname(__file__)
    modpath = os.path.abspath(os.path.join(scriptpath, os.pardir))
    os.chdir(modpath)
    sys.path.append(modpath)

import engine
import engine.projectlib
import engine.websupport
import engine.specieslib
import engine.speciesclassification
from engine import COLUMN_NAMES, SELECTED_FIELDS
from engine.csv_columns import PICTURE_FIELDS
from engine.handling import read_file, read_pictures
from engine.specieslib import Level
from engine.websupport import getTemplateOutputString
import engine.exceptions
import engine.statemachine
import engine.triplib
from utils.ini_io import read_ini
from utils.runtime_files import svconfig_path

logger = logging.getLogger("speciesviewer")
global starttime  # global

# For both languages
# The group pages a new repository gets as stand-ins ("No photos of this group
# yet", a copy of intro-link) until it has pictures of that group: sv1MakeReposity.
STANDIN_PAGES = ("biota", "biota/animalia", "biota/animalia/chordata/mammalia",
                 "biota/animalia/chordata/aves", "biota/animalia/arthropoda/insecta",
                 "biota/plantae", "biota/fungi", "summaries/all biota species")
STANDIN_ORDERS = ("odonata", "lepidoptera")


def standinTitles():
    """The <title> of a stand-in page in every website language (words/<code>.ini
    'unknown_group'): a page made in Dutch is still recognised on a German site."""
    from engine.webtemplates import TEMPLATES, words
    names = {words(p.stem).get("unknown_group") for p in (TEMPLATES / "words").glob("*.ini")}
    return {f"<title>{n}</title>" for n in names if n}


def refreshStandinPages(MyProject, language):
    """Give every stand-in page still in place the fresh intro-link page. A
    stand-in is never rewritten otherwise: the demo master kept its fungi,
    plants and dragonflies pages linking to /nature/ after its web folder had
    become /demo-nature/. A page that is no longer a stand-in (the group has
    pictures now) is left alone. Returns the number refreshed."""
    web = MyProject.getBiotaDir()
    fresh = os.path.join(web, f"intro-link-{MyProject.sfx(language)}.html")
    try:
        with open(fresh, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return 0
    n = 0
    for rel in standinPages(MyProject, language):
        page = os.path.join(web, rel)
        with open(page, encoding="utf-8") as fh:
            old = fh.read()
        if old != text:
            with open(page, "w", encoding="utf-8") as fh:
                fh.write(text)
            n += 1
    return n


def standinPages(MyProject, language):
    """Site-relative paths ('biota/fungi/fungi-en.html') of the stand-in pages
    in this repository's web/ folder that are still stand-ins."""
    web = MyProject.getBiotaDir()
    folders = list(STANDIN_PAGES) + [
        "biota/animalia/arthropoda/insecta/" + MyProject.introTaxonName(b) for b in STANDIN_ORDERS]
    out = []
    titles = standinTitles()
    for folder in folders:
        rel = f"{folder}/{os.path.basename(folder)}-{MyProject.sfx(language)}.html"
        try:
            with open(os.path.join(web, rel), encoding="utf-8") as fh:
                text = fh.read()
            if any(t in text for t in titles):
                out.append(rel)
        except OSError:
            continue
    return out


def makeIntroPages(MyProject):
    for language in MyProject.site_languages():
        MyProject.setLanguage(language)
        MyProject.makeIntro('intro', language)
        MyProject.makeIntro('intro-link', language)
        try:
            refreshStandinPages(MyProject, language)
        except Exception as e:                  # a stand-in is cosmetic: never stop a build
            logger.warning(f"Could not refresh the 'no photos yet' pages: {e}")
    return

def main(args, config):
    global starttime
    starttime = time.time()

    MyProject = engine.projectlib.Project(config.get("repository","BiotaDatabase"), 
                                          config.get("project","PictureDirectory"),
                                          config.get("repository","BiotaWebRoot"))
    # if trip, initialze master
    MyProject.initMasterAndTrip(config, inittrip=True)

    # get repository-wide sc and per project sp.
    sc = engine.speciesclassification.SpeciesClassification(MyProject)
    MyProject.registerSpeciesClassification(sc)
    sp = engine.specieslib.Species(MyProject)
    MyProject.registerSpecies(sp)

    logger.debug(f"BuildWebsite: Add new species for project {MyProject.ProjectName()} on local copy on Windows")

    MyProject.readProject(getEarlierDays = True)
    thissteptime = time.time()     

    totaltime = time.time() - starttime
    logger.info(f'Species pages updated in {totaltime:.1f} seconds.')

    # A day can hold JPGs but no recognized species at all — then the species tree
    # has no 'biota' root and every page builder below would raise KeyError: 'biota'.
    # There is simply nothing to publish for such a day; say so and stop cleanly.
    if 'biota' not in MyProject.sp.species_dict:
        logger.info(f"{MyProject.ProjectName()}: no recognized species — no website pages built.")
        return engine.statemachine.nothing_to_do("no species this day — no website pages built.")

    MyProject.setLanguage('nl')
    MyProject.makeWebDirectories('biota', 'New')
    # same code, but no JPG files needed
    MyProject.setLanguage('en')
    MyProject.makeWebDirectories('biota', 'New') 
    # make all species page, sorted by order, no pictures 
    saveSkipJPGsave = MyProject.getSkipJPGs()
    MyProject.setSkipJPGs(False)
    MyProject.makeAllSpeciesPage('biota','nl')
    MyProject.setSkipJPGs(saveSkipJPGsave)    
    MyProject.makeAllSpeciesPage('biota','en')
    makeIntroPages(MyProject)

    totaltime = time.time() - thissteptime      
    logger.debug(f'Total time for all other work {totaltime:.1f} seconds.')


if __name__ == "__main__":
    # get commandline parameters
    parser = argparse.ArgumentParser(description="BuildWebsite")
    parser.add_argument(
        "--config",
        type=str,
        default=os.environ.get("SVCONFIG") or str(svconfig_path()),
        help="Module Configuration File",
    )
    args = parser.parse_args()
    # get configuration
    INI_LOCATION = args.config
    config = configparser.ConfigParser()
    read_ini(config, INI_LOCATION)
    # define state machine and see if we can run this step
    statemachine = engine.statemachine.StateMachine(config.get("repository","BiotaDatabase"), config.get("project","PictureDirectory"))
    # call the actual code
    try:
        if not statemachine.stateOKtorun(parser.description):
            statemachine.explainAbort(parser.description)        
        main(args, config)
    except Exception as e:
        logger.warning(f"{parser.description} failed: {e}")
        statemachine.updateState(parser.description, False, e.args[0])
    else:
        logger.info(f"{parser.description} succeeded")
        statemachine.updateState(parser.description, True, "Succesfully run.")
    # Store state in statemachine file for this project
    statemachine.writeState()
