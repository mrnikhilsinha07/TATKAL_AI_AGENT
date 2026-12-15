# Security report · 1.0.0

## Data and keys

- Real passenger profiles and assignments use Web Crypto AES-GCM in the browser. A random salt and 600,000 PBKDF2-SHA256 iterations derive a non-exportable key from your passphrase. Updates use fresh IVs. New vaults require confirmation. The UI locks on page exit and checks for ten minutes of inactivity. Keep a unique, strong passphrase.
- Saved journey payloads use authenticated AES-SIV with a random 512-bit key. Deterministic encryption preserves the existing unique index and saved trip IDs. It exposes equality of identical records. Row IDs, record count and order are visible. A first planner or status request migrates prior plaintext records in a transaction. Missing or incorrect keys cause an error instead of silent replacement. The database format is not backward compatible.
- The key is a separate file beside the database, by default journey.db.key. POSIX creation uses mode 0600. Windows inherits folder permissions. This protects a copied database without its key. Anyone with both files, or access to the running local API, can read saved journeys. Use a private folder, encrypted disk and protected backups. Legacy backups may still contain plaintext.
- Simulation reports, fictional passenger aliases, screenshots, routes, test credits, local settings and reminder history are outside the encrypted journey payload. Keep test data fictional. The release contains source and documentation only. Never share runtime files.

## Access and automation

The launcher binds to 127.0.0.1:3000. The API enforces local peer, host, browser origin, content type and body size restrictions. There is no multi-user authentication. Other local software may have access. Never expose it through a public proxy. The launcher polls a per-session file for shutdown. There is no remote shutdown endpoint.

Automation runs only on the offline mock website. The agent cannot direct Playwright to a live booking site. Simulated payment needs explicit review. The real IRCTC link is manual. Do not enter secrets in chat, Ollama requests, test profiles or issue reports.

## Verification

The [release testing report](TESTING.md) covers the version tested. The [Phase 6 report](SECURITY_PERFORMANCE.md) records previous measurements and controls, before saved-journey encryption. Treat dependency findings as a snapshot. Recheck dependencies and installed browser updates regularly.
