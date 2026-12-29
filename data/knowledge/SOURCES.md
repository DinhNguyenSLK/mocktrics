# Phase 1 knowledge sources

This local subset comes from `nhom-42`, revision
`89b308917d592a6168b8c784f1910a36e41ca355`, directory `data/knowledge`.
The upstream source notes describe synthetic authorship and editorial review.
Independent human calibration and redistribution rights remain unverified.

## Selection

| Role | Easy | Medium | Hard | Total Vietnamese questions | Private keys |
| --- | ---: | ---: | ---: | ---: | ---: |
| Backend | 124 | 156 | 49 | 329 | 329 |
| Frontend | 108 | 108 | 0 | 216 | 216 |
| **Total** | **232** | **264** | **49** | **545** | **545** |

Questions are stored per role in `public/question_bank/{backend,frontend}.jsonl` with paired private grading keys in `private/question_keys/{backend,frontend}.jsonl` (361 technical, 158 situational, 26 behavioral). The role catalog and version 1.3 frameworks define **19 competencies** (10 Backend, 9 Frontend) for Intern and Junior levels. The **19 version v1.0 rubrics** retain the original 1–5 scoring scales and omit framework descriptors for other levels. Both testing rubrics use the historical ID suffix `testing_quality` for the competency `automated_testing`. Resolve rubrics by key and version and keep question IDs stable across files.

Unreviewed sample answers are excluded.
Keep keys, rubrics, hidden tests and reference solutions private
and outside public retrieval. The three policy files describe upstream
policy. Their presence does not establish enforcement in Mocktrics.

Coding tasks ct-01, ct-02, ct-03, ct-05 and ct-06 retain their public
statements, starters and tests alongside separate private evaluation files.
Tasks ct-07 through ct-11 are original Vietnamese Python exercises written
for Mocktrics. Their statements, examples, solutions and cases were authored
locally without copying third-party problem sets. All ten exercises now have
30 private cases each. The language field identifies the programming language.
Generation audits, historical builds and generated chunks are excluded.

## Attribution and limits

The following references and license labels come from the upstream
`SOURCES.md` and framework metadata.

- GDS-DDAT refers to the UK Government Digital Service
  [Government Digital and Data Profession Capability Framework](https://understand-digital-data-roles-skills.service.gov.uk/).
  Upstream lists Open Government Licence v3.0.
- ONET-15-1252 refers to Software Developers in the
  [O*NET Database](https://www.onetcenter.org/database.html).
  Upstream lists CC BY 4.0 for this reference. Frontend also cites
  ONET-15-1254.00 without a separate license entry.
- LOCAL-UC01 refers to an internal interview use case.

The upstream question bibliography links to
[Back-End Developer Interview Questions](https://github.com/arialdomartini/Back-End-Developer-Interview-Questions/blob/master/README.md),
[a system design question bank](https://github.com/sams52s/Coding-Interview-Preparation-Plan/blob/main/Question%20Bank/system-design.md)
and [fullstack-interviews](https://github.com/ren0503/fullstack-interviews).
Some original labels differ from the linked repositories. These are collection
references only. Individual question derivations and licenses are unspecified.

No license for this collection as a whole is asserted here. Check permissions
and attribution requirements before publishing or redistributing any material.
