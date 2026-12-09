# HermesBridge Log Review Demo

Portfolio project by **Kohei Hayashi**.

![Synthetic build logs compared: fail to pass, with unrecorded errors distinct from zero.](docs/demo.png)

*Rendered from the offline demo output; not a screenshot of the native app.*

A local CLI that compares a fixed build log with a later arrival and shows the evidence behind the result. The included example moves from **FAIL to PASS**, finishes **1.5 seconds faster**, and goes from **no error count recorded** to **0 errors recorded**.

## Why I built it

Build logs can arrive after the first review, and a status line can appear before the file is complete. I chose an explicit completion marker, a separate value for a missing error count, and line-level evidence bound to the exact bytes by SHA-256. A reviewer can check a conclusion against either input.

## Run it

From the repository root, use Python 3.10 or newer. The demo uses the standard library and runs offline.

```sh
python3 hb_log_review.py samples/baseline.log samples/late.log
```

| Finding | Fixed log | Later log |
| --- | --- | --- |
| Verdict | `FAIL` | `PASS` |
| Duration | 3,500 ms | 2,000 ms |
| Error count | `null` (unrecorded) | `0` (recorded) |

The JSON gives each file path, its SHA-256, the line behind every recorded field, and the line marking completion. The sample's later error count comes from line 4. [Fixed log](samples/baseline.log) · [Later log](samples/late.log) · [Full expected output](samples/expected.json)

## Verify it

```sh
python3 hb_log_review.py samples/baseline.log samples/late.log | diff -u samples/expected.json -
python3 -m unittest discover -s tests -v
```

The log format uses UTF-8 and LF line endings, with `run_id`, `status` (`PASS` or `FAIL`), `duration_ms`, optional `errors`, and a final `completed: yes` line. A valid comparison exits `0` even when a run's verdict is `FAIL`. An invalid input exits `2`, writes a diagnostic to stderr, and leaves stdout empty.

The regression tests cover the comparison, the distinction between zero and unrecorded, rejection of malformed or incomplete input, and traceability to the sample bytes. Production integrations and other log formats are outside the verified scope. All examples are synthetic. [Regression tests](tests/test_log_review.py)

## Safe sharing

Use the included synthetic logs. The report is not a redaction tool: it includes input paths and run IDs, and errors can print input paths too. Prefer the example command with relative paths and review stdout and stderr before sharing. The SHA-256 binds the result to the input bytes; it does not authenticate the log producer or prove the underlying build succeeded.
