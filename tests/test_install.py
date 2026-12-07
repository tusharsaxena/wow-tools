from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from tests.fixtures import build_wow_tree
from wowtools.core.install import (
    FLAVOR_NAMES,
    Account,
    Flavor,
    WowInstall,
    detect_installs,
    character_label,
    is_character_name,
    is_region_folder,
    validate_output_dir,
)


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = build_wow_tree(self.tmp / "World of Warcraft")
        self.install = WowInstall(self.root)

    def test_discovers_flavor_folders_only(self):
        self.assertEqual([f.folder for f in self.install.flavors()],
                         ["_anniversary_", "_classic_era_", "_retail_"])

    def test_any_flavor_folder_counts_even_when_empty(self):
        (self.root / "_classic_beta_").mkdir()  # installed but never launched: no WTF or Interface yet
        self.assertIn("_classic_beta_", [f.folder for f in self.install.flavors()])

    def test_display_and_short_names(self):
        self.assertEqual(Flavor("_classic_era_", self.root).display_name, "Classic Era")
        self.assertEqual(Flavor("_retail_", self.root).display_name, "Retail")
        self.assertEqual(Flavor("_weird_new_", self.root).display_name, "Weird New")
        self.assertEqual(Flavor("_classic_era_", self.root).short_name, "classic_era")

    def test_flavor_lookup_accepts_short_and_folder_names(self):
        self.assertEqual(self.install.flavor("retail").folder, "_retail_")
        self.assertEqual(self.install.flavor("_Classic_Era_").folder, "_classic_era_")
        self.assertIsNone(self.install.flavor("wotlk"))

    def test_accounts_and_characters(self):
        retail = self.install.flavor("retail")
        accounts = retail.accounts()
        self.assertEqual([a.name for a in accounts], ["ACCT1", "ACCT2"])
        characters = [c for a in accounts for c in a.characters()]
        self.assertEqual([c.label for c in characters], ["Realm1/CharA", "Realm2/Chârb"])
        self.assertTrue(characters[0].addons_txt.is_file())
        self.assertEqual(characters[0].saved_variables_dir, characters[0].path / "SavedVariables")
        self.assertEqual(accounts[0].saved_variables_dir, accounts[0].path / "SavedVariables")

    def test_is_valid(self):
        self.assertTrue(self.install.is_valid())
        self.assertFalse(WowInstall(self.root / "nope").is_valid())
        self.assertFalse(WowInstall(self.root / "_retail_").is_valid())

    def test_missing_folder_is_silent(self):
        errors = []
        self.assertEqual(Account("X", self.root / "missing").characters(on_error=lambda p, e: errors.append(p)), [])
        self.assertEqual(errors, [])

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), "needs POSIX permissions")
    def test_unreadable_folder_is_reported(self):
        locked = self.root / "_retail_" / "WTF" / "Account" / "ACCT1" / "Realm1"
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o755)
        errors = []
        account = self.install.flavor("retail").accounts()[0]
        self.assertEqual(account.characters(on_error=lambda p, e: errors.append(p)), [])
        self.assertEqual(errors, [locked])

    def test_detect_installs(self):
        self.assertEqual(detect_installs([self.tmp]), [self.root])
        self.assertEqual(detect_installs([self.tmp / "empty"]), [])


class RealCharactersTest(unittest.TestCase):
    """X3: the new tools skip folders under a realm that can't be a character (a copy, a backup); characters()
    itself, which the existing tools use, is unchanged."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.account = Account("ACCT1", Path(tmp.name) / "ACCT1")
        for realm, name in (("Realm1", "Aell\u00e2"), ("Realm1", "Testwarrka"), ("Realm1", "Testwarrka - Copy"),
                            ("Realm1", "Bob2"), ("Realm2", "Tr\u00e2xex"), ("Realm2", "old.bak")):
            (self.account.path / realm / name).mkdir(parents=True)
        (self.account.path / "SavedVariables").mkdir()

    def test_forever_display_name(self):
        self.assertEqual(FLAVOR_NAMES["_forever_"], "Forever")
        self.assertEqual(Flavor("_forever_", Path(".")).display_name, "Forever")

    def test_character_name_rules(self):
        for name in ("Aell\u00e2", "Tr\u00e2xex", "Testwarrka", "D\u00e6nerys"):
            self.assertTrue(is_character_name(name), name)
        for name in ("Testwarrka - Copy", "Bob2", "", "Old_Char", "Char.bak", " Bob"):
            self.assertFalse(is_character_name(name), name)

    def test_real_characters_skips_copies(self):
        self.assertEqual([c.label for c in self.account.real_characters()],
                         ["Realm1/Aell\u00e2", "Realm1/Testwarrka", "Realm2/Tr\u00e2xex"])

    def test_characters_unchanged_includes_copies(self):
        self.assertEqual([c.label for c in self.account.characters()],
                         ["Realm1/Aell\u00e2", "Realm1/Bob2", "Realm1/Testwarrka", "Realm1/Testwarrka - Copy",
                          "Realm2/old.bak", "Realm2/Tr\u00e2xex"])

    def test_real_characters_passes_on_error(self):
        # A realm that can't be listed reaches on_error, so real_characters must hand it on to characters().
        errors = []
        realm1 = self.account.path / "Realm1"
        real_iterdir = Path.iterdir

        def iterdir(path):
            if path == realm1:
                raise PermissionError(13, "denied", str(path))
            return real_iterdir(path)

        with mock.patch.object(Path, "iterdir", iterdir):
            chars = self.account.real_characters(on_error=lambda p, e: errors.append((p, type(e))))
        self.assertEqual([c.name for c in chars], ["Tr\u00e2xex"])
        self.assertEqual(errors, [(realm1, PermissionError)])


class ForeverLayoutTest(unittest.TestCase):
    """WoW Forever runs with regional unique names: no realms, and a character may carry a surname. Its WTF puts
    characters under a numeric region folder as Name-Surname (Account/<A>/91/Bursar-Dinwiddie), and an
    account-agnostic WTF/Account/SavedVariables folder sits beside the accounts (Retail has one too)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.flavor = Flavor("_forever_", Path(tmp.name) / "_forever_")
        acct = self.flavor.account_dir / "ACCT1"
        for name in ("Bursar-Dinwiddie", "Kilava-Stormfang", "Solo", "Bursar-Dinwiddie - Copy", "Bob-Old-2"):
            (acct / "91" / name).mkdir(parents=True)
        (acct / "SavedVariables").mkdir()
        (self.flavor.account_dir / "SavedVariables").mkdir()

    def test_region_folder(self):
        self.assertTrue(is_region_folder("91"))
        for name in ("Frostmourne", "Arugal (AU)", "", "9a", "\u00b2"):
            self.assertFalse(is_region_folder(name), name)

    def test_surname_names_only_under_a_region_folder(self):
        for name in ("Bursar-Dinwiddie", "Kilava-Stormfang", "Solo", "Tr\u00e2xex-\u00c6sir"):
            self.assertTrue(is_character_name(name, "91"), name)
        for name in ("Bursar-Dinwiddie - Copy", "Bob-Old-2", "Bob-Old-Two", "-Bob", "Bob-", "Bob--Old", "Bob 2"):
            self.assertFalse(is_character_name(name, "91"), name)
        self.assertFalse(is_character_name("Bursar-Dinwiddie", "Frostmourne"))
        self.assertFalse(is_character_name("Bursar-Dinwiddie"))

    def test_real_characters(self):
        account = self.flavor.accounts()[0]
        self.assertEqual([c.label for c in account.real_characters()],
                         ["Realm 91/Bursar Dinwiddie", "Realm 91/Kilava Stormfang", "Realm 91/Solo"])

    def test_display_names(self):
        bursar = self.flavor.accounts()[0].real_characters()[0]
        self.assertEqual((bursar.realm, bursar.name), ("91", "Bursar-Dinwiddie"))
        self.assertEqual((bursar.realm_display, bursar.display_name, bursar.label),
                         ("Realm 91", "Bursar Dinwiddie", "Realm 91/Bursar Dinwiddie"))
        self.assertEqual(character_label("Frostmourne", "Aell\u00e2"), "Frostmourne/Aell\u00e2")
        self.assertEqual(character_label("Khaz Modan", "Bob-Copy"), "Khaz Modan/Bob-Copy")

    def test_wtf_account_saved_variables_is_not_an_account(self):
        self.assertEqual([a.name for a in self.flavor.accounts()], ["ACCT1"])


class ValidateOutputDirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.root = build_wow_tree(self.tmp / "World of Warcraft")
        self.install = WowInstall(self.root)

    def test_allowed(self):
        for path in (None, self.root / "wow-tools" / "wtf-cleaner", self.tmp / "elsewhere"):
            with self.subTest(path=path):
                self.assertIsNone(validate_output_dir(path, self.install))

    def test_relative_path_needs_a_full_path(self):
        self.assertIn("full path", validate_output_dir(Path("backups"), self.install) or "")

    def test_wow_folder_and_game_folders_are_refused(self):
        retail = self.root / "_retail_"
        for path in (self.root, retail / "WTF", retail / "WTF" / "x", retail / "Interface" / "AddOns" / "x",
                     retail / "Screenshots" / "x", self.root / "_classic_era_" / "wtf" / "x"):
            with self.subTest(path=path):
                self.assertIsNotNone(validate_output_dir(path, self.install))

    def test_message_names_the_folder(self):
        problem = validate_output_dir(self.root / "_retail_" / "WTF" / "x", self.install, what="backup folder")
        self.assertIn("backup folder", problem)
        self.assertIn("_retail_\\WTF", problem)
