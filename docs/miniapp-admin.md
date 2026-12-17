# Mini App admin panel

The static site must not contain real statistics, bot tokens or a list of admin IDs. The API validates signed Telegram initData, checks active database roles on every request, and only the existing main administrator can appoint another ADMIN by numeric Telegram user ID.

## Deploy
The existing main workflow starts only the Telegram polling container. Merging this branch alone does NOT expose the API. Run a separate API service from the updated image (same DATABASE_URL and BOT_TOKEN as the bot, without starting a second poller), e.g. command `uvicorn main:app --host 0.0.0.0 --port 8000` behind a trusted HTTPS reverse proxy. Keep the port private and use HTTPS. Apply existing migrations once. Check /health. Do not expose the database or put secrets in frontend files.
Set the public API origin in gh-pages/admin-api.json as {"apiBase":"https://your-trusted-api.example"} (HTTPS, no path or trailing slash). No tokens. Origin must be controlled by the project owner. The frontend calls /miniapp/admin/access, /dashboard and /add via POST. The existing allowed frontend origin is https://richik2026.github.io. Reopen Mini App after one hour (initData expires).

## Data
Counts use first-touch User.referrer_admin_id. Sales amounts come from Sale.admin_id, grouped by currency: recorded gross sales, not profit or commission. Paid customers are distinct users. Ranking is by invited count, active ADMIN/SUPER_ADMIN only, first 100, stable tie order. Existing admin IDs remain active; automatic promotion based on mutable usernames is removed. Review historical admins before deployment. Existing Tribute webhook validation must be audited (previous versions may have accepted unsigned records); dashboard does not independently reconcile payment data. Appointment creates a referral code, but does not send an unsolicited Telegram message; the new admin can open the existing referral command/menu. No schema migration required. Test owner, active admin, normal user, deactivated admin, forged and expired initData, duplicate appointment, multi-currency sales, and actual frontend integration in staging before production.

## Interim mode
If apiBase is not configured, frontend shows a clearly labeled preview, with no fake personal counts and buttons to copy existing bot commands /my_stats, /userstop, /admin USER_ID. Those commands enforce existing server privileges. No local admin elevation.
