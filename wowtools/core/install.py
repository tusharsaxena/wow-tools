"""Model of a World of Warcraft install: flavors, accounts, realms and characters."""
from __future__ import annotations

import os
import re
import string
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from wowtools.core.paths import is_wsl

ErrorHandler = Callable[[Path, OSError], None]
ACCOUNT_WIDE = "account-wide"

FLAVOR_NAMES = {
    "_retail_": "Retail",
    "_classic_": "Classic",
    "_classic_era_": "Classic Era",
    "_anniversary_": "Anniversary",
    "_forever_": "Forever",
    "_ptr_": "Retail PTR",
    "_xptr_": "Retail Experimental PTR",
    "_beta_": "Retail Beta",
    "_classic_ptr_": "Classic PTR",
    "_classic_beta_": "Classic Beta",
    "_classic_era_ptr_": "Classic Era PTR",
}
_FLAVOR_DIR = re.compile(r"^_[a-z0-9_]+_$")


def flavor_name(folder: str) -> str:
    """A flavor folder's display name (_retail_ -> Retail, an unknown _foo_bar_ -> Foo Bar): Flavor.display_name,
    for flavors known only by their folder (journals, markers)."""
    return FLAVOR_NAMES.get(folder) or folder.strip("_").replace("_", " ").title()


COMMON_SUBPATHS = (
    "Program Files (x86)/World of Warcraft",
    "Program Files/World of Warcraft",
    "Program Files (x86)/Blizzard/World of Warcraft",
    "World of Warcraft",
    "Games/World of Warcraft",
    "Games/Blizzard/World of Warcraft",
    "Blizzard/World of Warcraft",
)


def _subdirs(path: Path, on_error: ErrorHandler | None = None) -> list[Path]:
    if not path.is_dir():
        return []
    try:
        children = [p for p in path.iterdir() if p.is_dir()]
    except OSError as exc:
        if on_error is not None:
            on_error(path, exc)
        return []
    return sorted(children, key=lambda p: p.name.casefold())


def is_region_folder(name: str) -> bool:
    """Whether a folder under an account is a region folder rather than a realm: a flavor with regional unique names
    (WoW Forever) has no realms, and files its characters under a number (Account/<A>/91/Bursar-Dinwiddie). A realm
    name always has letters."""
    return name.isascii() and name.isdigit()


def _is_letters(name: str) -> bool:
    return bool(name) and all(ch.isalpha() for ch in name)


def is_character_name(name: str, realm: str = "") -> bool:
    """Whether a folder under `realm` can be a character: WoW names are letters only (accented ones included), so
    `Testwarrka - Copy` or `Bob2` is a copy or a backup, never a character (X3). Under a region folder
    (is_region_folder) a character may carry a surname, as Name-Surname. Only the tools that write client files use
    it; Account.characters() lists every folder."""
    if is_region_folder(realm):
        return 1 <= len(name.split("-")) <= 2 and all(_is_letters(part) for part in name.split("-"))
    return _is_letters(name)


def realm_display(realm: str) -> str:
    """A realm folder as the user reads it: a region folder (is_region_folder) is "Realm 91", a realm its name."""
    return f"Realm {realm}" if is_region_folder(realm) else realm


def character_display(realm: str, name: str) -> str:
    """A character folder as the user reads it: under a region folder Name-Surname is "Name Surname" (as the game
    shows it), otherwise the folder name."""
    return name.replace("-", " ") if is_region_folder(realm) else name


def character_label(realm: str, name: str) -> str:
    """The "Realm/Name" label of a character folder, for display: Frostmourne/Aell\u00e2, Realm 91/Bursar Dinwiddie.
    Character.label; also for tools that know a character only by its path (WTF Cleaner reports)."""
    return f"{realm_display(realm)}/{character_display(realm, name)}"


@dataclass(frozen=True)
class Character:
    account: str
    realm: str
    name: str
    path: Path

    @property
    def saved_variables_dir(self) -> Path:
        return self.path / "SavedVariables"

    @property
    def addons_txt(self) -> Path:
        return self.path / "AddOns.txt"

    @property
    def realm_display(self) -> str:
        return realm_display(self.realm)

    @property
    def display_name(self) -> str:
        """The name as shown (Bursar Dinwiddie for the folder Bursar-Dinwiddie); `name` stays the folder name."""
        return character_display(self.realm, self.name)

    @property
    def label(self) -> str:
        return character_label(self.realm, self.name)


@dataclass(frozen=True)
class Account:
    name: str
    path: Path

    @property
    def saved_variables_dir(self) -> Path:
        return self.path / "SavedVariables"

    def characters(self, on_error: ErrorHandler | None = None) -> list[Character]:
        result = []
        for realm in _subdirs(self.path, on_error):
            if realm.name == "SavedVariables":
                continue
            for char in _subdirs(realm, on_error):
                result.append(Character(self.name, realm.name, char.name, char))
        return result

    def real_characters(self, on_error: ErrorHandler | None = None) -> list[Character]:
        """characters() without the folders that can't be a character (is_character_name), in the same order."""
        return [c for c in self.characters(on_error) if is_character_name(c.name, c.realm)]


@dataclass(frozen=True)
class Flavor:
    folder: str
    path: Path

    @property
    def display_name(self) -> str:
        return flavor_name(self.folder)

    @property
    def short_name(self) -> str:
        return self.folder.strip("_")

    @property
    def addons_dir(self) -> Path:
        return self.path / "Interface" / "AddOns"

    @property
    def wtf_dir(self) -> Path:
        return self.path / "WTF"

    @property
    def account_dir(self) -> Path:
        return self.wtf_dir / "Account"

    def accounts(self, on_error: ErrorHandler | None = None) -> list[Account]:
        """The account folders under WTF/Account. The client's account-agnostic WTF/Account/SavedVariables folder
        (Blizzard_* files only) sits beside them and is not an account."""
        return [Account(p.name, p) for p in _subdirs(self.account_dir, on_error)
                if p.name.casefold() != "savedvariables"]


class WowInstall:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def flavors(self) -> list[Flavor]:
        """Every _name_ folder in the WoW folder (_retail_, _classic_beta_, ...), whatever it holds yet."""
        return [Flavor(p.name, p) for p in _subdirs(self.root) if _FLAVOR_DIR.match(p.name)]

    def is_valid(self) -> bool:
        return self.root.is_dir() and bool(self.flavors())

    @classmethod
    def at(cls, root: Path | None) -> WowInstall | None:
        """The install at `root` when it is a valid one (a folder with flavor folders), else None."""
        if root is None:
            return None
        install = cls(root)
        return install if install.is_valid() else None

    def flavor(self, name: str) -> Flavor | None:
        wanted = name.strip().strip("_").casefold()
        for flavor in self.flavors():
            if flavor.short_name.casefold() == wanted:
                return flavor
        return None


def drive_roots() -> list[Path]:
    if os.name == "nt":
        return [Path(f"{d}:/") for d in string.ascii_uppercase if Path(f"{d}:/").exists()]
    if is_wsl():
        return [Path(f"/mnt/{d}") for d in string.ascii_lowercase if Path(f"/mnt/{d}").is_dir()]
    home = Path.home()
    return [home / ".wine" / "drive_c", home / "Games", home]


def detect_installs(roots: list[Path] | None = None) -> list[Path]:
    """Look for WoW in the usual places on every drive. Returns native paths."""
    found: list[Path] = []
    for root in drive_roots() if roots is None else roots:
        for sub in COMMON_SUBPATHS:
            candidate = root / sub
            if candidate not in found and WowInstall(candidate).is_valid():
                found.append(candidate)
    return found


# Folders inside a game version folder that no tool may write its own output into: the cleaner backs up the whole
# WTF folder (backups inside it would grow every snapshot), WoW owns Interface, and Screenshots is the organizer's
# source.
PROTECTED_FLAVOR_DIRS = ("WTF", "Interface", "Screenshots")


def _key(path: Path) -> str:
    """A comparable form of a path: absolute, symlinks resolved, case folded (Windows folders ignore case)."""
    return str(path.resolve()).casefold()


def _is_within(key: str, parent: str) -> bool:
    sep = "\\" if "\\" in parent else "/"
    return key == parent or key.startswith(parent.rstrip("/\\") + sep)


def validate_output_dir(path: Path | None, install: WowInstall, *, what: str = "folder",
                        example: str = "D:\\WoW backups") -> str | None:
    """Why a folder a tool writes into (a backup folder, a screenshot archive) is not allowed, or None if it is
    fine. None itself is fine: it means the tool's default. Refused: a relative path (it would depend on the folder
    the app was started from), the WoW folder itself, and anything inside a game version's WTF, Interface or
    Screenshots folder. Checked when the setting is saved and again before the folder is used."""
    if path is None:
        return None
    if not path.is_absolute():  # e.g. "backups", "~/x", "D:x", or a UNC path under WSL
        return f"Use a full path for the {what}, e.g. {example}."
    key = _key(path)
    if key == _key(install.root):
        return f"The {what} cannot be the WoW folder itself."
    for flavor in install.flavors():
        for sub in PROTECTED_FLAVOR_DIRS:
            if _is_within(key, _key(flavor.path / sub)):
                return f"The {what} cannot be inside {flavor.folder}\\{sub}."
    return None


def validate_backup_dir(path: Path | None, install: WowInstall) -> str | None:
    """validate_output_dir for a tool's backup folder setting (None, the tool's default, is fine)."""
    return validate_output_dir(path, install, what="backup folder", example="D:\\WoW backups")
