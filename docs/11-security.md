# Security and source access
- Bind backend to 127.0.0.1 only; choose free port safely (prefer bind port 0 then communicate actual port). Generate random per-launch bearer token in native launcher; pass through protected IPC/stdin or inherited environment, never log or persist. No token in URL. Authenticate all operational endpoints.
- Strict CORS for actual Tauri dev/production origins; verify origins per platform; never wildcard with credentials. CSP restrict network to local backend; use minimal Tauri permissions and narrow command capabilities. Disable production debug/devtools where appropriate.
- Status: exact host, HTTPS, path allowlist and per-hop redirect checks are implemented (`url_policy.py`); resolved-address checks below are not yet (security milestone).
- URL allowlist exact normalized hosts and HTTPS; reject userinfo, unexpected ports, IP literals, private/reserved/loopback resolved destinations; validate every redirect and protect DNS resolution/connect boundary against rebinding. Do not allow generic arbitrary URL fetch endpoint. Verify TLS, limit redirects, response size and timeouts.
- Respect robots.txt, site terms and server rate limits; pause on blocking or repeated 429. No bypass or bulk discovery outside registry.
- Treat HTML as untrusted data; no scripts, remote assets or active previews. Parameterized queries, validated inputs, safe relative paths, atomic writes. No shell execution of document content.
- Runtime files private to local user as OS allows. Logs redact tokens, avoid full legal content unless debugging intentionally. No telemetry by default. Secrets and data excluded from Git.
- Local token reduces accidental access by other local clients; it is not a defense against fully compromised OS or privileged processes.
- E-Library fallback (2026-12-08): the same rules apply to `elibrary.judiciary.gov.ph` through its own policy
  (`elibrary/url_policy.py`: HTTPS, exact host, no port, userinfo or query, path `/thebookshelf/showdocs/2/<id>` only),
  checked on the stored address and every redirect hop. Its own throttle (≥ 1 s, one request in flight); it is contacted
  only after Lawphil answers not found for an Act with a recorded address, never for other Lawphil errors. Cookies are
  neither stored nor sent. The Tauri `open_source` command opens only Lawphil pages and E-Library pages in that exact
  stored form; it checks the raw string as well as the parsed URL, because parsing drops a default `:443`.
