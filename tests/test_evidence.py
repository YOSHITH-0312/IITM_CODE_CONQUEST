import json
import unittest
from pathlib import Path

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


class EvidenceTests(unittest.TestCase):
    def test_historical_matrices_are_complete_and_paired(self):
        files = sorted(EVIDENCE.glob("*.json"))
        self.assertEqual(len(files), 5)
        for path in files:
            with self.subTest(matrix=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                matches = data["matches"]
                self.assertEqual(len(matches), data["expected_matches"])
                self.assertEqual(len(matches), 24)
                pairs = {}
                for match in matches:
                    self.assertEqual(match["status"], "COMPLETED")
                    self.assertEqual(match["turns_played"], data["turn_limit"])
                    key = (match["opponent"], match["seed"], match["krypt_seat"])
                    variants = pairs.setdefault(key, set())
                    self.assertNotIn(match["variant"], variants)
                    variants.add(match["variant"])
                self.assertEqual(len(pairs), 12)
                self.assertTrue(all(v == {"baseline", "candidate"} for v in pairs.values()))

    def test_init_guard_preserved_rank_results(self):
        data = json.loads((EVIDENCE / "04_init_ready.json").read_text(encoding="utf-8"))
        pairs = {}
        for match in data["matches"]:
            key = (match["opponent"], match["seed"], match["krypt_seat"])
            pairs.setdefault(key, {})[match["variant"]] = match["result"]["rank"]
        self.assertTrue(all(p["baseline"] == p["candidate"] for p in pairs.values()))


if __name__ == "__main__":
    unittest.main()
