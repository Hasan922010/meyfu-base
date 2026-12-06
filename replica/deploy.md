# MeyFu Production Deploy Checklist & Status (`51.161.176.221`)

## 1. Live Deployment Summary
- **Server:** `ubuntu@51.161.176.221` (Ubuntu 26.04 LTS `Resolute Raccoon`, x86_64, 7.6 GiB RAM)
- **Deploy Path:** `/opt/meyfu` (`.env` permissions `600`, server SSH password lines stripped)
- **Runtime:** Docker `29.1.3` + Docker Compose `v2.40.3`, UFW enabled (`OpenSSH`, `80/tcp`, `443/tcp`)
- **Live URL (HTTP):** `http://51.161.176.221` (Caddy `:80/:443` -> Docker Nginx `127.0.0.1:8080`, domen `meyfubase.uz` / `www.meyfubase.uz` DNS ulangach avtomatik HTTPS)
- **Django Admin URL:** `http://51.161.176.221/api/django-admin/` (`ADMIN_URL=api/django-admin/`)

## 2. Changes Applied for Production Docker Deploy
1. **Frontend SPA + Nginx Reverse Proxy ([docker/nginx/Dockerfile](file:///home/asus/Desktop/MY_Projects/meyfu-base/docker/nginx/Dockerfile), [docker/nginx/nginx.conf](file:///home/asus/Desktop/MY_Projects/meyfu-base/docker/nginx/nginx.conf), [.dockerignore](file:///home/asus/Desktop/MY_Projects/meyfu-base/.dockerignore)):**
   - Multi-stage Nginx build compiles `frontend/` (`npm ci && npm run build`) and serves React SPA on `/` with `try_files $uri $uri/ /index.html`, `/api/` + `/ws/` proxied to `web:8000`, `/static/` and `/media/` served from Docker volumes.
2. **HTTP -> HTTPS Safe Rollout ([backend/config/settings/prod.py](file:///home/asus/Desktop/MY_Projects/meyfu-base/backend/config/settings/prod.py)):**
   - Added `USE_HTTPS = env.bool("USE_HTTPS", default=True)` controlling `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SECURE_HSTS_*`. Set `USE_HTTPS=False` initially because `meyfu-base.uz` DNS does not yet resolve to `51.161.176.221`.
3. **MinIO Container Registry Fix ([docker-compose.yml](file:///home/asus/Desktop/MY_Projects/meyfu-base/docker-compose.yml)):**
   - Docker Hub `minio/minio` and `minio/mc` return `pull access denied`; switched `minio` to `cgr.dev/chainguard/minio:latest` and `minio-init` to `pgsty/mc:latest`. Bucket `meyfu-media` initialized (`private` root, `download` for `products/` and `company/`).

## 3. Preflight & Verification Results
- **Parity (`python3 .agents/skills/replica-diff/parity.py replica/features.csv`):** `100.0 / 100` (`16 of 16` must-haves done).
- **UI Brand Sweep (`sweep.py`):** Skipped (`replica/brand.json` not present in workspace).
- **Backend Tests (`.venv/bin/pytest`):** `701 passed in 45.39s` (0 skipped/failed).
- **Backend Lint (`.venv/bin/ruff check --select F,B,DJ,I backend/`):** `All checks passed!`.
- **Frontend Tests (`cd frontend && npm run test -- --run`):** `Test Files 68 passed (68)`, `Tests 283 passed (283)`.
- **Frontend Lint & Build (`npm run lint && npm run build`):** Exited 0; `bash scripts/sync-frontend.sh --check` OK.
- **Deploy Check (`docker compose exec -T web python manage.py check --deploy`):** 0 errors; 7 warnings (4 expected SSL/HSTS warnings while `USE_HTTPS=False`, plus 3 `drf_spectacular.W001` enum naming notices).
- **Database & Seed:** Migrations applied (`run_migrations=1`), `seed_base` executed (`6 birlik, 5 kategoriya, 1 ombor, 1 yetkazib beruvchi, 6 xarajat kategoriyasi`).
- **Running Containers:** `db` (healthy), `redis` (healthy), `minio` (healthy), `minio-init` (Exited 0), `web` (Up, Daphne `:8000`), `worker` (Up, Celery ready), `beat` (Up, scheduling `dashboard-tick`), `backup` (Up), `nginx` (Up `:80`).
- **Verified HTTP Endpoints:**
  - `GET http://51.161.176.221/api/v1/health/` -> `{"success":true}` (`200 OK`)
  - `HEAD http://51.161.176.221/` -> `200 OK`
  - `HEAD http://51.161.176.221/login` -> `200 OK`
  - `HEAD http://51.161.176.221/api/django-admin/login/` -> `200 OK`
  - `HEAD http://51.161.176.221/static/admin/css/base.css` -> `200 OK`

## 4. Required Post-Deploy Operator Steps
1. **Create First Superuser (Interactively):**
   ```bash
   ssh ubuntu@51.161.176.221 "cd /opt/meyfu && docker compose exec web python manage.py createsuperuser"
   ```
2. **Point Domain DNS to VPS:**
   - `A` record: `meyfubase.uz` -> `51.161.176.221`
   - `A` (yoki `CNAME`) record: `www.meyfubase.uz` -> `51.161.176.221` (yoki `meyfubase.uz`)
3. **Reload Caddy & Enable Strict `USE_HTTPS=True` Once DNS Propagates:**
   - Caddy `/etc/caddy/Caddyfile` allaqachon `meyfubase.uz, www.meyfubase.uz` uchun avtomatik Let's Encrypt HTTPS ga sozlangan. DNS tarqalgach:
     ```bash
     ssh ubuntu@51.161.176.221 "sudo systemctl reload caddy"
     ```
     So‘ng `https://meyfubase.uz` ochilganini tekshirib `/opt/meyfu/.env` da `USE_HTTPS=True` qo‘ying va backendni qayta ishga tushiring:
     ```bash
     cd /opt/meyfu && docker compose up -d --force-recreate web worker beat
     ```
4. **Secret Hygiene:** Local `.env` still contains the SSH reference block (`IP_address_server`, `login`, `password`) provided by the user; remove or vault those lines locally once no longer needed.
