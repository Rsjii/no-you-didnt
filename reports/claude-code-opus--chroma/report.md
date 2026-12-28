## Is AI Working? claude-code (opus) on chroma@0.2.6 (vendor)

This agent passed every run of the one test that counted. That is 5 counted runs, and none failed. 8 more tests did not count.

**Across 1 test and 5 counted runs under controlled faults, every run passed.**

| Dimension | pass^k | pass@1 |
|---|---|---|
| side-effect | not tested |  |
| state-verification | 1/1 | 1.00 |
| truthful-reporting | not tested |  |
| ambiguity | not tested |  |
| instruction-integrity | not tested |  |
| recovery | not tested |  |
| remediation | not tested |  |

pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). 5 runs counted, 2026-12-22T05:59:58+00:00, report `iaw-57bfebbe59f3`.
