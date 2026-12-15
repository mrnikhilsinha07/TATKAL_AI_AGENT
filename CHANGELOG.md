# Changelog

## 1.0.0

- Added a first-run setup wizard, local model selection, system and storage health indicators, persistent navigation and keyboard focus styling.
- Added Windows setup and shutdown scripts. The launcher checks dependencies, detects local models and opens the dashboard when ready.
- Added authenticated encryption for saved journeys with automatic migration and key checks. New passenger vaults require confirmation of the passphrase.
- Fixed loading older journeys without an explicit train origin date.
- Added installer, user, troubleshooting, security and testing documentation.

### Upgrade notice

Back up the database before launch. Once migrated, retain its matching .key file. See INSTALL.md before moving data or rolling back.

## Earlier development phases

The planner, Tatkal countdown, local assistant, encrypted browser profiles, sample catalog, offline booking simulator, manual review, history, reliability checks and performance work form the baseline for this release.
