# ADR-0006: InvenTree API usage and compatibility

- Status: Accepted
- Date: 2026-12-03

## Decision
- Use only the documented REST API with token authentication (`Authorization: Token <token>`).
  No Django models, views, plugins or frontend modules are imported.
- Compatibility is keyed on the server-reported `apiVersion` from `GET /api/`, not the release
  string. Verified set: `{570}` (InvenTree 1.7.4). Minimum: 570.
  - verified -> OK; newer and unverified -> warning (reads continue; writes, once they exist,
    must not be enabled for unverified versions); older -> failure.
- Each newly supported version is added to `VERIFIED_INVENTREE_API_VERSIONS` only after its
  schema snapshot (`inventree/schema`, `export/<version>/api.yaml`) has been reviewed for the
  endpoints we use and contract tests pass.
- Use a dedicated least-privilege service account; `doctor` warns for staff/superuser tokens.

## Consequences
1.7.5 (latest stable on 2026-12-03) and master (API 590) are reported as unverified until
checked. See `docs/api/inventree.md` for evidence.
