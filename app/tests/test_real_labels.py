"""The real-label test (eval/real_labels.py): scoring by source, and only person-checked answers count."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))
import real_labels  # noqa: E402
from score import score_all  # noqa: E402


def truth(label_id, source, **values):
    t = {**real_labels.EMPTY_TRUTH, "_id": label_id, "_source": source, "_pii": [], "accept": {}}
    t.update(values)
    return t


class RealLabels(unittest.TestCase):
    def test_table_per_source(self):
        truths = {
            "R001": truth("R001", "Farmasi A", drug_name="METFORMIN", dose_amount=1, times_per_day=2),
            "R002": truth("R002", "Farmasi A", drug_name="AMLODIPINE", dose_amount=1, times_per_day=1),
            "R003": truth("R003", "Klinik B", drug_name="ASPIRIN", dose_amount=None, unclear_fields=["dose_amount"]),
        }
        preds = {
            "R001": {k: v for k, v in truths["R001"].items() if not k.startswith("_")},
            "R002": {**truths["R002"], "dose_amount": 2},          # wrong dose: critical
            "R003": {**truths["R003"], "dose_amount": 1},          # invented a dose on a smudge
        }
        results = score_all(truths, preds)
        table, n_sources = real_labels.per_source(truths, results)
        self.assertEqual(n_sources, 2)
        self.assertIn("| Farmasi A | 2 |", table)
        self.assertIn("| Klinik B | 1 |", table)
        klinik = next(line for line in table.splitlines() if line.startswith("| Klinik B"))
        self.assertTrue(klinik.endswith("| 1 | 1 |"), klinik)   # 1 invented value, which is also critical

    def test_only_filled_answers_can_be_checked_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "JAM_REAL_DIR": tmp}
            (Path(tmp) / "truth").mkdir()
            for t in (truth("R001", "Farmasi A", drug_name="METFORMIN"), truth("R002", "Farmasi A")):
                (Path(tmp) / "truth" / f"{t['_id']}.json").write_text(json.dumps(t))
            script = [sys.executable, str(ROOT / "eval" / "real_labels.py")]
            out = subprocess.run(script + ["check", "R001", "R002", "--by", "Tester"], env=env,
                                 capture_output=True, text=True, check=True).stdout
            self.assertIn("R001: checked by Tester", out)
            self.assertIn("R002: the answer is still empty", out)
            status = subprocess.run(script + ["status"], env=env, capture_output=True, text=True, check=True).stdout
            self.assertRegex(status, r"Farmasi A\s+2\s+1\s+1")
            # Nothing checked and filled except R001; with no API call made, an empty folder refuses to run.
            (Path(tmp) / "truth" / "R001.json").unlink()
            run = subprocess.run(script + ["run"], env=env, capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("No labels to test", run.stderr)


if __name__ == "__main__":
    unittest.main()
