from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parent.parent
BASELINE = "samples/baseline.log"
LATER = "samples/late.log"


class LogReviewCLI(unittest.TestCase):
    def run_cli(self, baseline=BASELINE, later=LATER):
        return subprocess.run(
            [sys.executable, "hb_log_review.py", str(baseline), str(later)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )

    def sample_report(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_matches_expected_output(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, (ROOT / "samples/expected.json").read_text())

    def test_fail_to_pass_with_zero_distinct_from_unrecorded(self):
        report = self.sample_report()
        self.assertEqual(report["status_transition"], "FAIL -> PASS")
        self.assertEqual(report["duration_delta_ms"], -1500)
        self.assertEqual(report["baseline"]["errors"], {"value": None, "line": None})
        self.assertEqual(report["later"]["errors"], {"value": 0, "line": 4})

    def test_evidence_points_to_exact_input_bytes_and_lines(self):
        report = self.sample_report()
        for side, expected_path in (("baseline", BASELINE), ("later", LATER)):
            with self.subTest(side=side):
                entry = report[side]
                self.assertEqual(entry["file"], expected_path)
                data = (ROOT / entry["file"]).read_bytes()
                self.assertEqual(entry["sha256"], sha256(data).hexdigest())
                lines = data.decode("utf-8").splitlines()
                self.assertEqual(entry["completed_line"], len(lines))
                self.assertEqual(lines[entry["completed_line"] - 1], "completed: yes")
                for name in ("run_id", "status", "duration_ms", "errors"):
                    field = entry[name]
                    if field["line"] is None:
                        self.assertFalse(any(line.startswith(f"{name}: ") for line in lines))
                    else:
                        self.assertEqual(lines[field["line"] - 1], f"{name}: {field['value']}")

    def test_rejects_invalid_and_incomplete_later_logs_without_a_result(self):
        starting_lines = b"run_id: incomplete\nstatus: PASS\nduration_ms: 2000\n"
        done = b"completed: yes\n"
        cases = {
            "missing completion marker": starting_lines,
            "missing final newline": starting_lines + done.rstrip(b"\n"),
            "data after completion": starting_lines + done + b"errors: 0\n",
            "duplicate status": starting_lines + b"status: FAIL\n" + done,
            "unknown verdict": starting_lines.replace(b"PASS", b"MAYBE") + done,
            "missing duration": starting_lines.replace(b"duration_ms: 2000\n", b"") + done,
            "negative errors": starting_lines + b"errors: -1\n" + done,
            "invalid encoding": starting_lines + b"errors: \xff\n" + done,
        }
        with tempfile.TemporaryDirectory() as directory:
            later = Path(directory) / "invalid.log"
            for case, content in cases.items():
                with self.subTest(case=case):
                    later.write_bytes(content)
                    result = self.run_cli(later=later)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, "")
                    self.assertIn("Invalid later log", result.stderr)

    def test_rejects_unreadable_baseline_without_reporting_later_pass(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli(baseline=Path(directory) / "missing.log")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("Invalid baseline log", result.stderr)


if __name__ == "__main__":
    unittest.main()
