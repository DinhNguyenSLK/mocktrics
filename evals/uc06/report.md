# UC-06 grading council

All 14 answers received three initial votes. ICC(2,1) was 0.691. Backend API design, automated testing and programming fundamentals each had a two-point initial spread (one example each).

| Method | MAE |
|---|---:|
| Single, three trials per answer | 0.452 |
| Technical | 0.643 |
| Behavioral | 0.357 |
| Critical | 0.429 |
| Council | 0.429 |

The council matched 9/14 references and was within one point on 13/14. All 303 quotes matched the original answer turns. Behavioral alone matched the reference on GA-001 and GA-019, where the median missed by one. The council recovered one point on GA-035. All graders underscored GA-041 by two points.

Three cases entered justification. GA-003 converged on 5 against a reference of 4. GA-001 and GA-013 retained a two-point spread and both triggered human review.

| Answer | Gold | Single trials | Technical | Behavioral | Critical | Final | Review |
|---|---:|---|---:|---:|---:|---:|---|
| GA-001 | 5 | 4, 4, 4 | 3 | 5 | 4 | 4 | Yes |
| GA-003 | 4 | 5, 5, 5 | 3 | 5 | 5 | 5 | No |
| GA-008 | 4 | 4, 4, 4 | 4 | 4 | 4 | 4 | No |
| GA-011 | 4 | 4, 3, 4 | 3 | 4 | 4 | 4 | No |
| GA-013 | 4 | 3, 3, 5 | 5 | 3 | 3 | 3 | Yes |
| GA-017 | 2 | 2, 2, 2 | 2 | 2 | 2 | 2 | No |
| GA-019 | 4 | 4, 5, 4 | 5 | 4 | 5 | 5 | No |
| GA-035 | 3 | 4, 4, 3 | 3 | 4 | 3 | 3 | No |
| GA-036 | 2 | 2, 2, 2 | 2 | 2 | 2 | 2 | No |
| GA-041 | 5 | 3, 3, 3 | 3 | 3 | 3 | 3 | No |
| GA-042 | 3 | 3, 3, 3 | 3 | 3 | 3 | 3 | No |
| GA-048 | 3 | 3, 3, 3 | 3 | 3 | 3 | 3 | No |
| GA-049 | 2 | 2, 2, 2 | 1 | 2 | 2 | 2 | No |
| GA-050 | 2 | 2, 2, 2 | 2 | 2 | 2 | 2 | No |

## Run notes

The first pass produced 41/42 valid single grades and 13/14 full panels. Only the failed GA-011 single trial and incomplete GA-008 panel were rerun. The GA-008 median remained 4. Curated answers bypassed the interview keyword filter. Masking and quote checks remained active.

Retained runs averaged 2,345 tokens per single trial and 8,841 per panel. Median time from first model call to last response was 13.66 s and 15.08 s respectively. Workloads overlapped. Including replaced runs, single grading used 47 calls and 102,757 tokens. Council grading used 62 calls and 144,760 tokens. USD pricing was unavailable.
