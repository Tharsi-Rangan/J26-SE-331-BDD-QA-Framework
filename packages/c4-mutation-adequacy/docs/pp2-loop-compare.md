# PP2: loop comparison for REC-001 on Express-5

The before run uses the PP2 gap rules (`docs/pp2-gap-rules.md`). The after run uses `fixtures/pilot-express-5-rec-001`.
That fixture adds 1 scenario and 1 test for the parameter loop, as C2 and C3 would add them (C4-12).

```sh
pnpm c4 run --in packages/c4-mutation-adequacy/fixtures/pilot-express-5 --subject-root /tmp/c4-subjects/express --out /tmp/c4-before
pnpm c4 run --in packages/c4-mutation-adequacy/fixtures/pilot-express-5-rec-001 --subject-root /tmp/c4-subjects/express --out /tmp/c4-after
pnpm c4 compare --before /tmp/c4-before --after /tmp/c4-after --out /tmp/c4-after
```

Output (`c4/loop_comparison.md`):

### C4 loop comparison (SUB-EXPRESS-5)

Before: RUN-FIXTURE-EXPRESS-5. After: RUN-FIXTURE-EXPRESS-5.

| | Before | After | Change |
|---|---|---|---|
| Mutation score | 0.5766 | 0.6569 | **+0.0803** |
| Survived | 29 | 19 | -10 |
| No coverage | 29 | 28 | -1 |
| REQ-EXPRESS-001 | 0.7143 | 0.7143 | 0 |
| REQ-EXPRESS-002 | 0.6071 | 0.9655 | +0.3584 |
| REQ-EXPRESS-003 | 0.7222 | 0.7222 | 0 |
| REQ-EXPRESS-004 | 0.8438 | 0.8438 | 0 |
| REQ-EXPRESS-005 | 1 | 1 | 0 |

#### Recommendations of the before run

| Rec | Route | Gap | Predicted | Mutants fixed | Outcome |
|---|---|---|---|---|---|
| REC-001 | C3 | weak_assertion | +0.0803 | 10 / 11 | partial |
| REC-002 | C2 | untested_branch | +0.0219 | 0 / 3 | open |
| REC-003 | C2 | untested_branch | +0.0219 | 0 / 3 | open |
| REC-004 | C2 | untested_branch | +0.0219 | 0 / 3 | open |
| REC-005 | C2 | untested_branch | +0.0146 | 0 / 2 | open |
| REC-006 | C2 | untested_branch | +0.0073 | 0 / 1 | open |
| REC-007 | C2 | missing_boundary | +0.0073 | 0 / 1 | open |
| REC-008 | C3 | weak_assertion | +0.0073 | 0 / 1 | open |
| REC-009 | C3 | weak_assertion | +0.0073 | 0 / 1 | open |
| REC-010 | C3 | weak_assertion | +0.0073 | 0 / 1 | open |

New survivors: none.
REC-001 fixed 10 of its 11 mutants. Mutant 47 stays open, because the new test input also has a space after `;`.
No other recommendation changed, and the re-run has no new survivors.

Since C4-15, C1 recommendations rank first. The parameter-loop recommendation is now REC-002 (`docs/c4-15-routes.md`).
