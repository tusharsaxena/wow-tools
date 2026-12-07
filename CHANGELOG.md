# Changelog

Every change to Ka0s WoW Tools that you'd notice, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and version numbers follow
[Semantic Versioning](https://semver.org/).

## [1.1.1] - 2026-12-08

### Fixed

- **WoW Forever** characters now show up in every tool. Forever has no realms and files each character as
  `Name-Surname` under a numbered folder, so the Config Copier, Macro Editor and Config Editor missed them, and the
  Ace3 Profile Manager missed most addons, whose profiles Forever keys by `Name Surname`. They show as
  `Realm 91` › `Bursar Dinwiddie`.
- The `WTF/Account/SavedVariables` folder the game keeps beside your accounts no longer shows up as an account.

## [1.1.0] - 2026-11-07

### Added

- **Config Copier**: copy one character's macros, enabled addons, chat windows, CVars and layout to other
  characters, with a side-by-side diff of every file it replaces, a dry run and Undo.
- **Macro Editor**: browse every account's and character's macros in every game version, edit, create and delete
  them, copy and paste them between characters, accounts and game versions, and change text in many at once, with
  a dry run and Undo. Its editor suggests and explains commands and conditionals as you type, and has a
  conditional builder, an optimizer that shortens macros and templates for common macros.
- **Config Editor**: see and change the CVars in `Config.wtf` and every account's and character's config, with help
  for each CVar and sourced recommendations, set across many characters at once, with a dry run and Undo.

### Changed

- Every tool's trees now show how many items each group holds, counting only what the search or filter shows,
  and their rows line up in columns.

### Fixed

- The launcher no longer closes its window before you can read an error: a double-clicked `wow-tools.cmd` waits
  for a key when something went wrong, both launchers say so when Python is missing or too old, and every launch
  is logged to `logs/suite/launcher.log`.

## [1.0.0] - 2026-10-09

The first release: five tools for the files World of Warcraft keeps on your disk, in one app.

### Added

- **WTF Cleaner** finds the settings that addons you no longer use left behind in your WTF folder. You review
  them, it zips them up, then deletes them. A blacklist keeps the addons you care about out of it.
- **Screenshot Organizer** files your screenshots into year, month and day folders, in place or into an archive
  folder, and checks for duplicates on the way.
- **Interface Backup** zips a game version's `Interface` and `WTF` folders and restores either one exactly as it
  was.
- **Ace3 Profile Manager** shows which characters use which Ace3 profile. You can delete, rename, copy and
  reassign profiles, and clear out characters that no longer exist.
- **Saved Variables Browser** opens any SavedVariables file as a tree you can edit. Search finds a key or a value
  across every file, and you can change all the hits in one go.
- All five run from one tool menu and work with every installed game version (Retail, Classic, Classic Era,
  Anniversary, PTR and Beta) on Windows, macOS, Linux and WSL. The app checks for updates and can install them.
- Every tool backs up the files it changes before it changes them. You can see what a run will do before you
  start it, and undo the last one afterwards. If WoW is running, the app tells you. The three tools that delete
  or rewrite addon settings make you accept the risk first.
