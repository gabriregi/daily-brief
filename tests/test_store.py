import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import store  # noqa: E402


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "notes_data.json"

    def test_first_run_seeds_and_persists(self):
        data, warning = store.load(self.path)
        self.assertEqual("", warning)
        self.assertEqual(7, len(data["categories"]))
        self.assertEqual(data, store.read(self.path))

    def test_quick_add_syntax(self):
        self.assertEqual("header", store.parse_entry("# Started")["kind"])
        self.assertEqual("note", store.parse_entry("- idea")["kind"])
        self.assertEqual("task", store.parse_entry("Laundry")["kind"])

    def test_invalid_import_is_rejected(self):
        for bad in ([], {}, {"categories": [1]}, {"categories": [], "version": 99}):
            with self.assertRaises(ValueError):
                store.normalize(bad)

    def test_damaged_file_is_kept_and_backup_used(self):
        data = store.seed()
        store.save(data, self.path)
        store.save(data, self.path)  # creates .bak
        self.path.write_text("{broken", encoding="utf-8")
        loaded, warning = store.load(self.path)
        self.assertEqual(data, loaded)
        self.assertIn("damaged", warning)
        kept = list(self.path.parent.glob("*.corrupt-*.json"))
        self.assertEqual("{broken", kept[0].read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
