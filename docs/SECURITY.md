# Security and data handling

GitHub scans use HTTPS and read Git objects without checking out or executing repository contents. Local scans read regular files under the selected root. The read token is passed to the GitHub transport. Configure it for the source repositories and use a separate credential for writes to the profile repository.

Studio listens on loopback. Its API checks the request host and a session key. The public website uses public reports and unauthenticated GitHub endpoints. Keep workspace configuration and SQLite state private.

Public reports use a field allowlist. Check the publication preview before exporting. A project's alias, chart history, card title and contribution to an aggregate can disclose information. Removing a field later does not remove earlier copies from Git history or caches.

The tests cover private-field filtering in JSON, CSV and SVG, safe token errors, README preservation, SVG escaping and loopback API access.
