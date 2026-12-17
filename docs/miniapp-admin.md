# Mini App admin panel

The static site must not contain real statistics, bot tokens or a list of admin IDs. The API validates signed Telegram initData, checks active database roles on every request, and only the existing main administrator can appoint another ADMIN by numeric Telegram user ID.

## Deploy
The updated main workflow builds the image, runs synthetic auth/permissions tests, applies existing migrations, checks DB readiness, starts the separate `sovenok-admin-api` container bound to `127.0.0.1:18080` and replaces the polling bot with rollback on startup failures. The dedicated `admin_api:app` does not expose Tribute routes. Verify the deployment logs and private `/health` endpoint. A trusted public HTTPS reverse proxy/domain is still required: route `/miniapp/admin/` to `http://127.0.0.1:18080` (preserve the path); optionally route `/health` for service checks. Configure TLS on a domain controlled by the project owner. Do not expose port 18080 publicly. For Nginx, the location can use `proxy_pass http://127.0.0.1:18080;` with no appended URI. The frontend stays in preview until the trusted origin is set. Do not expose the database or put secrets in frontend files.
Set the public API origin in gh-pages/admin-api.json as {"apiBase":"https://your-trusted-api.example"} (HTTPS, no path or trailing slash). No tokens. Origin must be controlled by the project owner. The frontend calls /miniapp/admin/access, /dashboard and /add via POST. The existing allowed frontend origin is https://richik2026.github.io. Reopen Mini App after one hour (initData expires).

## Data
Counts use first-touch User.referrer_admin_id. Sales amounts come from Sale.admin_id, grouped by currency: recorded gross sales, not profit or commission. Paid customers are distinct users. Ranking is by invited count, active ADMIN/SUPER_ADMIN only, first 100, stable tie order. Existing admin IDs remain active; automatic promotion based on mutable usernames is removed. Review historical admins before deployment. Existing Tribute webhook validation must be audited (previous versions may have accepted unsigned records); dashboard does not independently reconcile payment data. Appointment creates a referral code, but does not send an unsolicited Telegram message; the new admin can open the existing referral command/menu. No schema migration required. Test owner, active admin, normal user, deactivated admin, forged and expired initData, duplicate appointment, multi-currency sales, and actual frontend integration in staging before production.

## Interim mode
If apiBase is not configured, frontend shows a clearly labeled preview, with no fake personal counts and buttons to copy existing bot commands /my_stats, /userstop, /admin USER_ID. Those commands enforce existing server privileges. No local admin elevation.

## Telegram entry points
Send `/start` to obtain the updated welcome menu. `Открыть Совёнка` opens the Mini App. Active ADMIN/SUPER_ADMIN users also see `Админ-панель Mini App`, which deep-links to the admin screen, and `Статистика в чате`, which preserves the existing bot dashboard. The deep link is not a permission grant. The API checks every request independently.
