# Security and privacy

Nexus Community is a local single-operator ledger. No authentication, remote execution, provider API access or server is implemented. Do not expose SQLite files, use them as an authorization system, or treat labels and hashes as proof of identity. Trust only the actual reviewed artifacts and authorized operating environment. A malicious local writer can alter the ledger. Review JSON handoffs for private information before sharing; the tool cannot determine whether text is confidential.

For a suspected vulnerability, contact the repository maintainer privately via the public repository's security-reporting channel once established. Avoid posting secrets or private reproduction data. This is a release candidate, not a production security certification.
