# Security tester checklist — Before the Bin

Use sample records only. Test on a local or authorized EC2 test instance. Do not probe other hosts.

| ID | Test | Expected outcome |
|---|---|---|
| S01 | Open `/` without signing in | Redirect to `/login` |
| S02 | Request `/api/items` without session | HTTP 401 |
| S03 | Sign in with incorrect credentials | Login rejected (401) |
| S04 | Sign in with correct testing credentials | Dashboard loads |
| S05 | POST `/api/items` without `X-CSRF-Token` | HTTP 403 |
| S06 | POST valid item with CSRF token | HTTP 201; item in database |
| S07 | Submit food name `<script>alert(1)</script>` | Text is escaped in list/dashboard; no script executes |
| S08 | Submit invalid category / negative qty / impossible date | HTTP 400, record not saved |
| S09 | Submit unexpected JSON fields, e.g. `status` on add | HTTP 400 |
| S10 | Try POST with SQL-style name `x' OR 1=1 --` | Treated as literal text; does not alter schema |
| S11 | Direct MySQL connection via public IP:3306 | Blocked by EC2 security group |
| S12 | Try changing an invalid or missing ID | HTTP 404 |
| S13 | Look at HTTP security headers | `nosniff`, DENY framing, no-referrer |
| S14 | Verify `.env` and SSH keys not present in public GitHub | Secrets absent |
| S15 | Verify persistence after refresh and Flask restart | Data still stored in database |
| S16 | Verify tester has no AWS root access | No AWS console keys shared |

Record test date, screenshot, actual result, pass/fail, and remediation. Stop if anything unexpected affects unrelated class databases. **Known limitations:** shared single account; no per-user separation; no login-rate-limiting; HTTP local SSH tunnel is safe for development but public deployment requires HTTPS; demo reset/clear operations are destructive; no audit log.
