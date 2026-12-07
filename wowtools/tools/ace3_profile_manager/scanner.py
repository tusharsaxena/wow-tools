"""Scan a flavor's SavedVariables for AceDB databases (spec §6). UI-free.

Every account-wide and per-character SavedVariables/*.lua is read once. A file without the bytes "profileKeys" is
not parsed. Files are parsed with model.ace_descend, so only profile data is built. The files come from
core.svfiles.walk_sv_files with is_addon_sv_file: Blizzard_* files, *.lua.bak (anything not ending in exactly ".lua")
and SavedVariables folders under a symlink or junction are skipped.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from wowtools.core.events import log_event
from wowtools.core.install import Account, Character, Flavor, is_region_folder
from wowtools.core.luasv import LuaParseError, parse
from wowtools.core.svfiles import SvFile, SvScanWarning, is_addon_sv_file, sha256_of, walk_sv_files
from wowtools.tools.ace3_profile_manager.model import (AceDb, ace_descend, find_dbs, has_profile_keys,
                                                       regional_char_key)

ScanProgress = Callable[[int, int, str], None]


@dataclass
class AddonFile:
    file: SvFile
    dbs: list[AceDb]


@dataclass
class AccountScan:
    flavor: Flavor
    account: str
    characters: dict[str, str] = field(default_factory=dict)
    files: list[AddonFile] = field(default_factory=list)
    regional_names: bool = False  # characters sit under a region folder: AceDB keys them "Name Surname"

    def is_leftover(self, char_key: str) -> bool:
        return char_key.casefold() not in self.characters


@dataclass
class FlavorScan:
    flavor: Flavor
    accounts: list[AccountScan] = field(default_factory=list)
    warnings: list[SvScanWarning] = field(default_factory=list)
    error: str | None = None

    def files(self) -> list[AddonFile]:
        return [f for account in self.accounts for f in account.files]


@dataclass
class ScanResult:
    flavors: list[FlavorScan]

    @property
    def warnings(self) -> list[SvScanWarning]:
        return [w for f in self.flavors for w in f.warnings]


def scan_flavor(flavor: Flavor, *, account: str | None = None, progress: ScanProgress | None = None) -> FlavorScan:
    started = time.monotonic()
    result = FlavorScan(flavor)
    log_event("ace.scan_started", flavor=flavor.folder, account=account or "all")
    if not flavor.account_dir.is_dir():
        result.error = f"{flavor.display_name} has no WTF/Account folder"
        return result

    def on_error(path: Path, exc: OSError) -> None:
        result.warnings.append(SvScanWarning(path, f"could not read {path.name}: {exc.strerror or exc}"))
        log_event("ace.file_unreadable", path=str(path), error=str(exc))

    scans: dict[str, AccountScan] = {}

    def on_account(acct: Account, characters: list[Character]) -> None:
        scan = scans[acct.name] = AccountScan(flavor, acct.name)
        result.accounts.append(scan)
        for char in characters:
            if is_region_folder(char.realm):
                scan.regional_names = True
                key = regional_char_key(char.name)
            else:
                key = f"{char.name} - {char.realm}"
            scan.characters[key.casefold()] = key

    def on_link(sv_dir: Path) -> None:
        result.warnings.append(SvScanWarning(sv_dir, "skipped: this SavedVariables folder is under a link"))

    work = [(scans[acct.name], owner, path)
            for acct, owner, path in walk_sv_files(flavor, account=account, accept=is_addon_sv_file,
                                                   on_error=on_error, on_account=on_account, on_link=on_link)]
    for index, (scan, owner, path) in enumerate(work, 1):
        _read_one(result, scan, owner, path)
        if progress is not None:
            progress(index, len(work), path.name)
    if progress is not None and not work:
        progress(0, 0, "")
    dbs = [db for f in result.files() for db in f.dbs]
    log_event("ace.scan_completed", flavor=flavor.folder, files=len(result.files()), dbs=len(dbs),
              profiles=sum(len(db.profile_names()) for db in dbs),
              characters=sum(len(db.profile_keys) for db in dbs),
              leftovers=sum(1 for a in result.accounts for f in a.files for db in f.dbs
                            for c in db.profile_keys if a.is_leftover(c)),
              warnings=len(result.warnings), seconds=round(time.monotonic() - started, 2))
    return result


def _read_one(result: FlavorScan, scan: AccountScan, owner: Character | None, path: Path) -> None:
    try:
        data = path.read_bytes()
        info = path.stat()
    except OSError as exc:
        result.warnings.append(SvScanWarning(path, f"could not read {path.name}: {exc.strerror or exc}"))
        log_event("ace.file_unreadable", path=str(path), error=str(exc))
        return
    if not has_profile_keys(data):
        return
    try:
        chunk = parse(data, ace_descend)
    except LuaParseError as exc:
        result.warnings.append(SvScanWarning(path, f"{path.name} is not readable Lua ({exc}); it is left alone"))
        log_event("ace.parse_failed", path=str(path), offset=exc.offset, error=str(exc))
        return
    dbs, notes = find_dbs(chunk, data, regional_names=scan.regional_names)
    for note in notes:
        log_event("ace.lookalike", path=str(path), note=note)
    if dbs:
        sv = SvFile(path, scan.flavor, scan.account, owner, len(data), info.st_mtime, sha256_of(data))
        scan.files.append(AddonFile(sv, dbs))


def scan_flavors(flavors: list[Flavor], *, account: str | None = None,
                 progress: Callable[[Flavor, int, int, str], None] | None = None) -> ScanResult:
    scans = []
    for flavor in flavors:
        report = None if progress is None else (lambda i, n, label, f=flavor: progress(f, i, n, label))
        scans.append(scan_flavor(flavor, account=account, progress=report))
    return ScanResult(scans)
