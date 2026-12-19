# Development history and evidence

## Starting point

The workspace contains the IITM Code Conquest starter kit, earlier submitted bots, replay archives, screenshots, source references, experimental variants and reports from ZERO DAY NEXT ANTI GRAVITY. The supplied engine is the authority for implemented mechanics. The rule summaries and historical reports provide context. Organizer-side settings can differ.

The early ZERO DAY versions v1.1 and v1.3 established resource collection and return logic. Submitted alternatives include FLORON, FORGE, SULPHURIC and ZERO DAY variants. KRYPT expanded the design with persistent fog memory, weighted routing, economy planning, coordinated local decisions and carrier transfers. Earlier versions remain in their original directories.

## Evidence reviewed

The three screenshots show historical standings. One shows ZERO DAY at rank 23, Elo 1203, 65 wins and 141 losses. Another shows rank 19, Elo 1265, 90 wins and 86 losses. The leaderboard screenshot also lists rank 23. These snapshots cannot identify which source revision produced the results.

The original workspace inventory lists files, sizes, hashes for source and document types, and members of archives through three nested levels. Logs and replay files are indexed individually. The inventory is an index, not proof that every replay frame or archive member was manually inspected. Existing forensic reports supply the detailed replay analyses. The supplied PDF and slide rule summaries are secondary references. The separate Gmail error PDF is retained in the source workspace. The full inventory is excluded from this repository.

The `evidence/` directory contains sanitized per-match records extracted from five historical manifests, with original manifest hashes and source paths. See its README for the experiment design and limitations. Raw replays, logs and opponent sources are excluded.

## Rules and statistics

The engine accepts 1, 2 or 4 players. Default matches last 300 turns. The default map is 32 by 32 and the configuration permits dimensions from 16 to 96. Tournament starter documentation lists 20 symmetric maps. The local engine defaults to a 250 ms turn budget, 3,000 ms initialization and 512 MB memory. Runtime CONFIG values take precedence.

| Class | Default cost | HP | Cargo | Mining | Attack | Vision |
|---|---:|---:|---:|---:|---:|---:|
| Standard | 100 | 100 | 60 | 10 | 20 | 4 |
| Miner | 115 | 80 | 84 | 20 | 10 | 4 |
| Carrier | 75 | 120 | 180 | 0 | 10 | 4 |
| Scout | 70 | 60 | 30 | 5 | 10 | 7 |

These are default derived values. Configured class multipliers and upgrades change them. DRILL increases mining, CARGO increases capacity, ARMOR increases HP, WEAPON increases attack, and SENSOR increases vision and sensing. Default upgrade costs are 150, 300 and 600. Integer arithmetic applies. Deposits occur after turret damage. Transfers resolve after movement and mining. Portals activate on entry when their exit is free. Oil locks movement on the next turn; hidden mines detonate on entry.

Ranking considers elimination, bank, lifetime deposits and surviving rovers. Cargo remains provisional until deposited. We track rank, score, deposits, transfers, spawns, deaths, survivors, eliminations, timeouts and turn latency. A higher average score alone does not establish better ranking.

## Historical replay findings

The Scrim 9 analysis covers 31 version-2 replays, with 11 wins, 20 losses and 6 eliminations. Seat 0 won 3 of 14, while seat 1 won 8 of 17. The six eliminations showed sustained fleet deficits by turns 41–68 and deposit deficits by turn 80. The archive lacks issued commands and source revision identifiers, so it cannot establish the precise decisions responsible. Other scrim sets must be analyzed separately.

## Controlled changes

The Phase 4 homeward change prevented direct non-progress steps. Six matches improved early deposits, but total score fell from 22,555 to 20,873, deaths rose from 122 to 145, and survivors fell from 130 to 110. The change was not promoted.

Three later matrices each used seeds 1, 42 and 129, both seats, and v1.3 and SULPHURIC opponents. Each comparison contains 12 pairs and 24 games.

| Candidate | Map | Candidate wins | Baseline wins | Mean score change | Mean deposit change |
|---|---|---:|---:|---:|---:|
| Homeward only | 32×32 | 6/12 | 6/12 | −334 | −421 |
| Homeward plus exploration | 40×36 | 9/12 | 7/12 | +453 | +460 |
| Stage 2 exploration only | 40×36 | 10/12 | 7/12 | +296 | +522 |

Stage 2 had three better ranks, nine equal and zero worse in that focused sample. It rotates the stride-two exploration grid through all four coordinate parities on maps of at least 1,400 cells. The sample is small and covers a limited map set.

Subsequent experiments examined affordable Standard fallback, carrier retention, remote-return pricing, fleet reserve, opening bias, corridor occupancy and scan centering. The reports rejected these changes after mixed or adverse paired results. The four-targeted program retained only the INIT reliability guard. Its valid-game results matched Stage 2. The correction program separately retained the unchanged Stage 2 source. The release here uses the guarded version.

## Validation and limitations

The supplied four-targeted report records 96 completed games across four 12-pair experiments, zero timeouts, and no detected protocol flags. The INIT guard passed the existing 17 tests, parity test and a focused INIT test. The extracted package completed a 300-turn engine smoke match. These are historical measurements from the supplied reports.

The separate unchanged Stage 2 validation records four 300-turn smoke matches and one extracted-package match. All completed with zero timeouts. The four smoke runs peaked at 25 ms. The extracted-package run peaked at 43 ms. These timings depend on the host and do not guarantee future runtime.

For this release, the source was rebuilt from the eleven sections and its SHA-256 matched the supplied guarded source, `a496e2ac5bb1cf0134a2eafa50b45f340ce3ee4b78b4902bced3a11ecef5ccdd`. The new ZIP was checked against the release files. Local Python 3.14.6 compilation, synthetic protocol and invalid-INIT checks passed. All 17 existing bot unit tests passed against this release. The official engine was not rerun during this packaging pass because WSL returned access denied.

## Resources and traceability

- `IITM CODE CONQUEST/STARTER KIT/Engine/` contains the engine, map catalogue and starter bots.
- `IITM CODE CONQUEST/SUBMITTED BOTS/` contains earlier submission archives.
- `ZERO_DAY_NEXT_ANTI_GRAVITY/REFERENCES TAKEN/` contains historical source references.
- `ZERO_DAY_NEXT_ANTI_GRAVITY/REPORTS/` contains rule checks, replay analyses, comparison manifests and experiment results.
- `ZERO_DAY_NEXT_ANTI_GRAVITY/KRYPT_FOUR_TARGETED_PROGRAM/` documents the four targeted experiments.
- `ZERO_DAY_NEXT_ANTI_GRAVITY/KRYPT_FINAL_CORRECTION_PROGRAM/` contains the fault register and correction decisions.
- `ZERO_DAY_NEXT_ANTI_GRAVITY/KRYPT_FINAL_IMPROVED_SUBMISSION/` is the direct release source.

The source workspace is preserved. The section builder reproduces the chosen source byte for byte before any edits. No external submission or leaderboard test was performed as part of this packaging work.
