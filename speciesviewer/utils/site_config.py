"""Where this installation publishes, and who it says it is — the one place.

ONE JOB: answer "which server, which account, which folder, which web address,
which contact" for every module that uploads, links to the website or talks to
OpenStreetMap. Nothing else in the tree may spell out a host, account or
address.

Values come from the machine config, section [websettings]:

    sftp_host         SFTP server the website is uploaded to
    sftp_user         account on that server
    sftp_remote_root  the website's folder on that server
    base_url          the public web address, e.g. https://example.org
    contact_email     sent to OpenStreetMap with every map/place request,
                      as its usage policy requires

The password stays where it was ([websettings] Sftppwd, passed to the batch
steps through svconfig.ini).

Nothing personal is built in: an empty value means "not set up". Uploading
then stops with NOT_SET_UP_MSG instead of guessing a server, and the
OpenStreetMap User-Agent falls back to the project's own address.
"""

from utils.config import _config
from utils.version import __version__

_SECTION = "websettings"

# Sent to OpenStreetMap when no contact e-mail is set: identifies the project,
# never a person.
PROJECT_URL = "https://github.com/gilbert-houtekamer/SpeciesViewer"

NOT_SET_UP_MSG = (
    "Choose where SpeciesViewer publishes your website — on this computer, or "
    "on your web server: File ▸ Settings… ▸ Global (Website and "
    "publishing).")

# Where the website goes (docs/plans/website_optional_plan.md). The user must
# choose; "" = not chosen yet.
LOCAL, SERVER = "local", "server"
LOCAL_PORT_DEFAULT = 8765


def publish_target() -> str:
    """LOCAL, SERVER, or "" when not chosen. A setup from before the choice
    existed, with its server fields filled, counts as SERVER."""
    chosen = _get("publish_target").lower()
    if chosen in (LOCAL, SERVER):
        return chosen
    if sftp_host() and sftp_user() and sftp_remote_root():
        return SERVER
    return ""


def is_local() -> bool:
    return publish_target() == LOCAL


def local_root():
    """The local website: per master, in app-data (fast local disk, each
    master its own site, never in Dropbox)."""
    from utils.masters import ACTIVE_DIR
    return ACTIVE_DIR / "website"


def local_port() -> int:
    try:
        return int(_get("local_port") or LOCAL_PORT_DEFAULT)
    except ValueError:
        return LOCAL_PORT_DEFAULT


def _get(key: str) -> str:
    return _config.get(_SECTION, key, fallback="").strip()


def publishing_set_up() -> bool:
    """True when the website has a known destination: this computer, or a
    server with server, account and website folder filled in."""
    target = publish_target()
    if target == LOCAL:
        return True
    return target == SERVER and bool(sftp_host() and sftp_user() and sftp_remote_root())


def sftp_host() -> str:
    return _get("sftp_host")


def sftp_user() -> str:
    return _get("sftp_user")


def sftp_remote_root() -> str:
    return _get("sftp_remote_root").rstrip("/")


def site_base() -> str:
    """The site root, e.g. 'https://example.org' — no trailing slash. For the
    local website it is the local server's address. A bare host in the config
    still yields a real URL; "" when not set."""
    if is_local():
        # 127.0.0.1, the address the server is bound to. "localhost" read
        # better, but Safari on the Mac tried IPv6 (::1) first and showed an
        # empty grey page instead of falling back (2026-12-22).
        return f"http://127.0.0.1:{local_port()}"
    base = _get("base_url").rstrip("/")
    if base and not base.startswith("http"):
        base = "https://" + base
    return base


def front_page_url(language: str = "en") -> str:
    """The website's front door: the master's trip index (trips and albums),
    e.g. http://127.0.0.1:8765/nature/tripindex-en.html. "" when no website
    is set up. Help ▸ Open the Website and Rebuild Websites both open this."""
    base = site_base()
    if not base:
        return ""
    web = _config.get("master", "masterbiotawebroot", fallback="/nature/").strip().strip("/") or "nature"
    return f"{base}/{web}/tripindex-{language}.html"


def front_page_missing(language: str = "en") -> bool:
    """True when the website is on this computer and its trip index has not
    been made yet — opening it would only show an error page."""
    if not is_local():
        return False
    web = _config.get("master", "masterbiotawebroot", fallback="/nature/").strip().strip("/") or "nature"
    return not (local_root() / web / f"tripindex-{language}.html").is_file()


def site_host() -> str:
    """Just the host of the public site, e.g. 'example.org' — for the
    connection probe and for display."""
    host = site_base().split("://", 1)[-1]
    return host.split("/", 1)[0]


def contact_email() -> str:
    return _get("contact_email")


def user_agent() -> str:
    """The User-Agent for OpenStreetMap tiles and Nominatim. Their policy asks
    for the application plus a contact, so each installation sends its own."""
    return f"SpeciesViewer/{__version__} ({contact_email() or PROJECT_URL})"
