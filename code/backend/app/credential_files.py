"""Private credential fallback with an explicit terminal-environment import."""
import json
import os
import stat
from pathlib import Path
from threading import RLock

from .file_store import atomic_at

ENV_KEYS = {
    "scopus": ("SCOPUS_API_KEY", "ELSEVIER_API_KEY"),
    "wos": ("WOS_API_KEY",),
    "ieee_xplore": ("IEEE_API_KEY",),
    "springer_nature": ("SPRINGER_META_API_KEY", "SPRINGER_API_KEY"),
    "springer_oa": ("SPRINGER_OA_API_KEY",),
    "nasa_ads": ("ADS_API_TOKEN",),
    "openalex": ("OPENALEX_API_KEY",),
    "semantic_scholar": ("SEMANTIC_SCHOLAR_API_KEY", "S2_API_KEY"),
    "core": ("CORE_API_KEY",),
    "pubmed": ("NCBI_API_KEY",),
    "pubmed_central": ("NCBI_API_KEY",),
    "aps_harvest": ("APS_API_KEY",),
}
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "lcr-researchhub"
FILE = "credentials.env"
lock = RLock()


def directory(create):
    if create:
        CONFIG.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(CONFIG, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    info = os.fstat(fd)
    if stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        os.close(fd)
        raise PermissionError("Diretório de credenciais deve ter modo 700.")
    return fd


def read(fd):
    try:
        source = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except FileNotFoundError:
        return {}
    with os.fdopen(source, encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600 or info.st_uid != os.getuid():
            raise PermissionError("Arquivo de credenciais deve ter modo 600.")
        return dict(line.rstrip("\n").split("=", 1) for line in stream if line.startswith("LCR_PROFILE_") and "=" in line)


def profile_name(provider):
    return "LCR_PROFILE_" + provider.upper()


def load(provider):
    with lock:
        try:
            fd = directory(False)
        except FileNotFoundError:
            return None
        try:
            return read(fd).get(profile_name(provider))
        finally:
            os.close(fd)


def change(provider, serialized):
    with lock:
        fd = directory(serialized is not None)
        try:
            existing = read(fd)
            name = profile_name(provider)
            if serialized is None:
                existing.pop(name, None)
            else:
                # The file is read as data, never sourced or interpreted by a shell.
                existing[name] = json.dumps(json.loads(serialized), ensure_ascii=True, separators=(",", ":"))
            text = "".join(f"{key}={value}\n" for key, value in sorted(existing.items()))
            atomic_at(fd, FILE, text.encode("ascii"))
        finally:
            os.close(fd)


def imported():
    for provider, variables in ENV_KEYS.items():
        value = next((os.environ[name].strip() for name in variables if os.environ.get(name, "").strip()), None)
        if value:
            yield provider, value
