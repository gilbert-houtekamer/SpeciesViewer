#!/usr/bin/env python3
"""svrRepublishTripList — put the site's trip list on the website again, unchanged.

ONE JOB: regenerate the master's trip index pages (tripindex-nl/en.html) from
the current trip list and upload them, with the list itself
(includes web/trip_admin.csv) and the master part's skeleton. No trip is added
or removed: the list is loaded exactly as a publish loads it
(engine.publish_index.load_admin_base — the live site, or for a website on this
computer the master's own admin/trip_admin.csv) and written back as it is.

Why: the local website lives in this computer's app-data, so a master opened
on another computer starts with an empty site. Nothing else ever re-sends the
trip list; without it the site showed no trip list, and every album counted as
"not on the website" (Mac move test, 20 Dec). Rebuild Websites runs this first.

Takes an album-shaped config (repository = an album), like svv5AddToMaster:
that is what gives the project its trip list object.
"""
import logging
import os
import time

import engine.projectlib
import engine.publish_index

logger = logging.getLogger("speciesviewer")


def main(args, config):
    started = time.time()
    album_root = config.get("repository", "BiotaDatabase")
    web_root = config.get("repository", "BiotaWebRoot")
    master_web = config.get("master", "MasterBiotaWebRoot", fallback="/nature/")

    project = engine.projectlib.Project(album_root, "", web_root)
    project.initMasterAndTrip(config, inittrip=False)
    project.master_biota_web_root = master_web
    trip = project.Trip
    if trip is None:
        logger.info("Trip list: no master trip list to send.")
        return "nothing to send"
    trip.master_repository_web = master_web

    source = engine.publish_index.load_admin_base(trip, config)
    names = [k for k in trip.trip_dict if k]
    if not names:
        logger.info(f"Trip list: empty ({source}) — nothing to send.")
        return "nothing to send"

    trip.updateTripIndexPage('nl')
    trip.updateTripIndexPage('en')

    pwd = config.get("websettings", "Sftppwd", fallback="").strip("'")
    sftp = trip.openSFTP(pwd)
    if sftp is None:
        raise engine.SVException("Could not open the website — trip list not sent.")
    try:
        from batch.sv7WriteCommit import ensureSiteSkeletons
        ensureSiteSkeletons(trip.mp, sftp)
        trip.uploadTrip(sftp)
        trip.uploadTripAdmin(sftp, trip.getTripAdminWeb())
    finally:
        sftp.disconnect()
    logger.info(f"Trip list sent to the website: {len(names)} trip(s) and album(s) "
                f"({source}, {time.time() - started:.1f}s).")
    return "Successfully run."
