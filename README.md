# Before the Bin — Database + Backend Test Build

This version uses the existing **light-blue Before the Bin interface**, with Flask API calls replacing browser `localStorage` for inventory records. It uses MySQL on EC2, or optional SQLite **only for isolated local testing**. One shared tester login protects the application. **It is not a production-ready multi-user system.**

## Included
- `templates/index.html` — updated dashboard with API integration
- `templates/login.html` — tester login screen
- `app.py` — Flask API, validation, session login, CSRF check, database model
- `schema_setup.sql` — database creation and app-user grants (administrator runs it)
- `.env.example` — configuration template (never commit real `.env`)
- `requirements.txt`, `tests/test_api.py`, `SECURITY_TEST_PLAN.md`

## Windows or Ubuntu quick start

1. Create a Python virtual environment, activate it, and install dependencies:

   **Ubuntu**
   ```bash
   sudo apt update
   sudo apt install -y python3-venv python3-pip
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

   **Windows PowerShell**
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Copy `.env.example` to `.env`. Set unique `SECRET_KEY` and `TEST_PASSWORD`.
   Generate a secret: `python -c "import secrets; print(secrets.token_hex(32))"`.
3. **MySQL option:** On the EC2 host, run the SQL statements in `schema_setup.sql` while logged into MySQL as an administrator. Change the `REPLACE_WITH_A_STRONG_PASSWORD` placeholder to a random password. The MySQL app user's host is `localhost`; if connecting by TCP at `127.0.0.1`, some MySQL installations also require a matching `beforebin_app`@`127.0.0.1` account. Keep port **3306 closed publicly**. Set `DATABASE_URL` to `mysql+pymysql://beforebin_app:URL_ENCODED_PASSWORD@127.0.0.1:3306/before_the_bin?charset=utf8mb4`. URL-encode special password characters.
4. **Quick isolated demo option:** For local functional testing only, set `DATABASE_URL=sqlite:///before_bin_local.db` instead. This is not MySQL and shouldn't be represented as the final cloud database.
5. Run:
   ```bash
   flask --app app init-db
   flask --app app seed-demo
   python app.py
   ```
6. Open **http://127.0.0.1:5000** in the same computer's browser and sign in with credentials from `.env`.
7. Run automated smoke tests: `pip install pytest` then `pytest -q`.

## Share with your tester
Give them this ZIP, not your `.env`. Let the tester create a separate `.env` with a test password. For testing your EC2-hosted MySQL installation remotely, use **SSH port forwarding** instead of opening port 5000 directly:

```bash
ssh -i PATH_TO_KEY.pem -L 5000:127.0.0.1:5000 ubuntu@YOUR_EC2_PUBLIC_IP
```

Then open `http://127.0.0.1:5000` on the tester's machine, with Flask running on EC2's `127.0.0.1:5000`. This assumes the tester has been given an individual SSH account/key (preferred); do not share your personal private key.

**Do not expose Flask's development server directly to the public internet.** A later deployment should use Gunicorn and HTTPS behind a reverse proxy, with server-side login rate limiting, appropriate firewall/security groups, backups and logging. The single test account does not isolate each user’s records. `HTTPS_ENABLED=true` requires HTTPS or the login cookie will not be sent over HTTP.

## API summary (must be signed in)
- `GET /api/session` → obtains CSRF token
- `GET /api/items` → list records
- `POST /api/items` → create record
- `PUT /api/items/<id>` → edit record
- `PATCH /api/items/<id>/status` → consumed/wasted/active
- `DELETE /api/items/<id>` → remove record
- `DELETE /api/items` → clear all (testing only)
- `POST /api/reset-demo` → reset all and load sample records (testing only)

For state-changing API calls, include `X-CSRF-Token` returned by `/api/session`. The frontend does this automatically. `GET /health` only returns a simple status without checking the database.

## GitHub workflow
Commit `app.py`, `templates/`, `schema_setup.sql`, `.env.example`, tests, documentation and `.gitignore`. **Never commit `.env`, credentials, SSH keys, production database files, or real food records.** The previous single-file `index.html` can remain as a historical frontend prototype, but the live Flask app serves `templates/index.html`.

## Scope
This demo keeps one food inventory shared by anyone with the tester login. Authentication uses a single environment-configured account. Not implemented: personal accounts, granular roles, account lockout, login rate limiting, HTTPS termination, audit log, backups, CI/CD. The test team should document these limitations rather than claim they are solved.
