# ZERO DAY — final bot

## Quick start

From the repository root, with Python 3.10 or later:

```sh
python -m unittest discover -s tests -v
python verify.py
```

GitHub Actions runs both checks on Python 3.10 and 3.12. No third-party Python packages are required.

## Repository layout

- `submission/` contains the runnable bot and launcher.
- `sections/` contains the ordered source fragments.
- `tests/` contains portable unit and regression tests.
- `evidence/` contains selected historical match records and their provenance.
- `PROCESS_README.md` explains the development and release decisions.
- `ZERO_DAY_FINAL_SUBMISSION.zip` is the upload archive.

## Deliverables

The upload package is in `submission/`. It contains `bot.py` and `bot.cmd`. The bot is a Python 3 standard-library program. The launcher runs `python3 bot.py`. The separate `sections/` directory contains eleven ordered source fragments for editing and review. They are joined into the single executable source file for submission.

Run `node build.cjs` from this directory after editing a section. The command overwrites `submission/bot.py` and prints its SHA-256. Keep the section order and indentation intact. The fragments include the body of the Bot class, so they are not independently importable. The unchanged release can run without Node.js.

Run `python verify.py` to check compilation, section and ZIP parity, and the input/output protocol. After editing a section, run `node build.cjs`, then `python pack.py`, then the checks above. Node.js is only needed to rebuild the sections.

## Source sections

| Section | Responsibility |
|---|---|
| 01 runtime | Imports, constants, bounded stderr logging and data records for rovers and players. |
| 02 state and protocol input | Initialize configuration, vaults and persistent state, then parse turn blocks and current observations. |
| 03 memory and tracking | Update known safe cells, recent positions, losses, warnings and opponent observations. |
| 04 stats and geometry | Read configured class statistics, costs and upgrade levels, and provide coordinate and distance helpers. |
| 05 navigation | Estimate tile costs, home distance and turret exposure. Build route maps and A* paths, including known portals. |
| 06 resource targeting | Evaluate ore, coins and exploration targets. On large maps the sampling parity rotates over four turns. |
| 07 team economy | Choose upgrades and spawns using bank, fleet composition, reserves and predicted home occupancy. |
| 08 tactics and movement | Assign nearby combat targets and carriers, track threats and reserve movement destinations. |
| 09 scans and combat movement | Evaluate scan opportunities and maintain scan memory, then choose local Standard movement. |
| 10 rover policy | Choose each rover's action, including mining, returning cargo, transfers, movement and exploration. |
| 11 decision and I/O | Combine team and rover commands, read END-delimited input, emit READY and one turn-tagged response per turn. |

## Operation

The engine sends an INIT block and waits for READY. Each TURN block ends with END. The bot sends a single line starting with the turn number, followed by semicolon-delimited commands. Standard output is reserved for the protocol. Diagnostics go to standard error.

Banked ore determines the score and funds spending. Cargo becomes score only after depositing near the home vault. The bot uses the configuration received at initialization, remembers previously seen terrain and resources, and discounts stale observations. Each rover receives at most one action. Team commands are limited to one spawn and one upgrade per turn.

## Release choice and limits

This release uses the supplied `KRYPT_FINAL_IMPROVED_SUBMISSION` source. Its competitive behavior is Stage 2, with an INIT exception guard added by the four-targeted program. The guard logs a failed initialization and exits before emitting READY. The tested strategy variants and their outcomes are documented in `PROCESS_README.md`.

The supplied validation report records 17 unit tests, focused parity and INIT tests, paired engine tests, and an extracted-package smoke match. Those are historical results for the supplied source. No leaderboard position is guaranteed.

## Submission

Use `ZERO_DAY_FINAL_SUBMISSION.zip`, whose root contains `bot.py` and `bot.cmd`. Keep the READMEs, sections and inventory outside the upload archive. Verify the current organizer requirements before uploading. No upload was performed.

## Security and license

See [SECURITY.md](SECURITY.md) for reporting guidance. The repository includes read-only CI checks, CodeQL analysis and Dependabot updates for GitHub Actions. The project is distributed under the [MIT License](LICENSE). Third-party game assets and opponent code are excluded.
