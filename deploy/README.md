# Hosted test environment

One small Linux VM (2 GB RAM is enough with the fake model) running Docker Compose. Not for production: sign-in is the development user picker, so everything sits behind a single shared login at the web server.

## First-time setup on the VM

1. Install Docker (`curl -fsSL https://get.docker.com | sh`), open ports 80 and 443 in the VM's firewall.
2. Point a DNS name at the VM's IP (optional but recommended; without one use `SITE_ADDRESS=:80`, which sends the shared password unencrypted).
3. `git clone https://github.com/smartupapps/querywise && cd querywise/deploy`
4. `cp .env.example .env`, fill in the values (the file explains how to generate each).
5. `./deploy.sh`

Then open the site, enter the shared login, and pick a development user.

## Updating

`./deploy/deploy.sh` pulls `main` and rebuilds. Data lives in the `appdb-data` volume and survives updates.

## Reset to a clean state

`cd deploy && docker compose down -v && docker compose up -d --build`

## Using a real model

Set `LLM_PROVIDER=anthropic` and `ANTHROPIC_API_KEY` in `.env`, then rerun `./deploy.sh`. Each question is billed to that key.
