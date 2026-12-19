# TikTok Intelligence Bot — Mohammad Jomaa

Private, Arabic-first Telegram bot. Access is restricted to the Telegram owner ID configured in `OWNER_TELEGRAM_ID`.

## Current MVP
- Accepts TikTok profile URLs and @usernames.
- Validates profile links and records search history in SQLite.
- Explains which public/account-status information is and is not available.
- Does not guess follower counts, likes, reports, strikes, or private information.

## Important TikTok limitations
TikTok does not provide a public endpoint that reveals the true number of reports against an arbitrary account, reporter identities, or internal enforcement records. Account Status and account-specific violation notices must be checked by the account owner inside TikTok. More detailed data can only be added through an approved official API and the required permissions.

## Run locally
1. Create a Telegram bot with BotFather.
2. Copy `.env.example` values into your hosting provider's environment/secrets settings.
3. Set `TELEGRAM_BOT_TOKEN` to the token from BotFather. Never commit or send the token in chat.
4. Install dependencies: `pip install -r requirements.txt`
5. Run: `python main.py`

## Deploy on Render
Create a new Background Worker from this repository using `render.yaml`. Add `TELEGRAM_BOT_TOKEN` as a secret environment variable before starting the service. The free hosting tiers may sleep or be unavailable; use an always-on paid worker for reliable 24/7 operation. Confirm persistent-disk/database needs before relying on search history across redeploys.

## Security
- The bot only responds to the configured owner Telegram ID.
- Keep the bot token private and rotate it immediately if exposed.
- Do not use scraping, login bypasses, or unauthorized access to private account data.
