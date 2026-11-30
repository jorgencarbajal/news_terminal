# Deploy markets.jorgecarbajal.dev on Kepler

Kepler: Ubuntu 26.04, MySQL 8.4 on 127.0.0.1:3306 (database `news_terminal`, user `news`), uv at `~/.local/bin/uv`, Node 22. The site runs as one systemd service on port 8010; the Cloudflare tunnel routes the hostname to it.

**Before you start:** Kepler said "System restart required". Reboot it first (`sudo reboot`) so it doesn't happen mid-setup.

## First deploy

1. **Clone the repo**
   ```bash
   mkdir -p ~/apps && cd ~/apps
   git clone <your repo URL> news_terminal
   cd news_terminal/web
   ```

2. **Python environment** (uv downloads Python 3.12 if needed; `--frozen` = use `uv.lock` exactly)
   ```bash
   ~/.local/bin/uv sync --frozen
   ```

3. **Database settings.** On Kepler MySQL is local, so the port is **3306** (not the laptop's 3307):
   ```bash
   cp .env.example .env
   nano .env            # MYSQL_PORT=3306, fill in MYSQL_PASSWORD
   chmod 600 .env
   ```

4. **Load the data.** Already loaded from the laptop through the tunnel, but rerunning is safe:
   ```bash
   ~/.local/bin/uv run python -m markets_api.load_seed
   ```

5. **Build the frontend**
   ```bash
   cd frontend
   npm ci
   npm run build        # writes web/frontend/dist, which FastAPI serves
   cd ..
   ```

6. **Start the service**
   ```bash
   sudo cp deploy/markets-api.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now markets-api
   curl -s localhost:8010/api/health      # {"ok":true}
   ```

7. **Route the hostname through the tunnel**
   - Check which config file cloudflared actually reads: `systemctl cat cloudflared` (look at `ExecStart`).
   - Edit it (`sudo nano /etc/cloudflared/config.yml`) and add the rule from `deploy/cloudflared-ingress.yml` **above** the `http_status:404` catch-all.
   - Create the DNS record (run as yourself, not sudo: it uses `~/.cloudflared/cert.pem`):
     ```bash
     cloudflared tunnel route dns 43003aba-b205-4385-b27c-087186f03a38 markets.jorgecarbajal.dev
     sudo systemctl restart cloudflared
     ```

8. Open https://markets.jorgecarbajal.dev

## Updating

```bash
cd ~/apps/news_terminal && git pull
cd web
~/.local/bin/uv sync --frozen                          # if web/pyproject.toml or uv.lock changed
~/.local/bin/uv run python -m markets_api.load_seed    # if web/seed/ changed
(cd frontend && npm ci && npm run build)               # if web/frontend/ changed
sudo systemctl restart markets-api
```

After a schema change (`schema.sql`), use `load_seed --reset` to drop and recreate the tables.

## Logs and status

```bash
systemctl status markets-api
journalctl -u markets-api -f          # API logs (follow)
journalctl -u cloudflared -f          # tunnel logs
```

## If something's wrong

| Symptom | Check |
|---|---|
| `/api/health` fails locally | `journalctl -u markets-api -n 50`; is `.env` right (port 3306)? `mysql -u news -p news_terminal -e "SELECT 1"` |
| Site loads, says "frontend not built yet" | run step 5 |
| Hostname gives a Cloudflare error | `systemctl status cloudflared`; the ingress rule is above the catch-all; the DNS route exists |
| Port 8010 already in use | `ss -ltnp \| grep 8010` |
