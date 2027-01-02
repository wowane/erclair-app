# Audit and privacy

What the instance records about people, and what runs in their browser.

## Audit trail

Sign-ins, security changes, account and setting changes, sharing, photo deletions and audit exports are recorded with the author, the target, the date, the IP address, the browser and the outcome. Passwords, tokens and codes never are.

- Read and export (CSV or JSON lines) in **Administration → Audit**.
- Each event is also printed on standard output as a JSON line (`"audit":true`), so a log collector keeps a copy outside the app.
- Events are deleted after `API_AUDIT_RETENTION_DAYS` (365).
- IP addresses are personal data: mention the trail in your privacy policy.

### Personal data in the logs

Application logs hold no name and no e-mail address, nor the values of a failed database statement. The audit lines on standard output are the exception by design: they carry logins, IP addresses and browsers (`API_AUDIT_STDOUT=false` turns them off). An e-mail address typed in place of a login is masked (`j***@example.com`).

## Client address

Requests travel `client → reverse proxy → web app → API`, so the API sees the web app's address. To record the client's, and to [limit sign-ups per visitor](photographers.md#open-sign-up), set `API_TRUSTED_PROXIES` to the addresses the API should believe:

- the web app as the API sees it;
- any other proxy that appears in `X-Forwarded-For`.

The header is read from the right, up to the first address not in the list. This is only reliable if a reverse proxy sets or appends to the header **and** the web app cannot be reached around it. List your proxies only, never a range your visitors connect from. Left empty, the header is ignored.

## Tracking script

The admin can add a script in **Administration → Analytics**. It runs in visitors' browsers with the same power as the application: use a service you trust. It is left out of invitation, sign-up, address confirmation and password-reset pages, whose address is a secret, and of its own settings page. erclair shows no consent banner.
