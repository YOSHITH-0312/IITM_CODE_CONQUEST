# Security policy

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting feature if it is enabled for this repository. Otherwise, contact the repository owner through GitHub to arrange a private report. Avoid posting credentials or exploit details in public issues.

## Scope and safeguards

The bot uses Python's standard library and communicates through the game engine's standard input and output. It does not require network access or credentials. Treat input from external engines and replay files as untrusted.

CI runs with read-only repository permissions. Keep secrets, private logs, account data, and unreviewed archives out of commits. Review third-party code and competition rules before redistributing it.
