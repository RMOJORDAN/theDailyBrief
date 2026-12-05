# Morning Brief

Private two-host morning show. Sources from `feeds.yaml`, dialogue in `script.json`,
audio under `out/`, public feed through Cloudflare.

## Commands

```bash
.venv\Scripts\python brief.py fetch
.venv\Scripts\python brief.py speak --date YYYY-MM-DD
.venv\Scripts\python brief.py publish --date YYYY-MM-DD
docker compose up -d --build
```

## Public fixed name

1. Buy or point a domain at Cloudflare (free plan is enough).
2. `cloudflared tunnel login`
3. `cloudflared tunnel create morning-brief`
4. Copy the credentials JSON into `cloudflare/`
5. Fill `cloudflare/config.yml` from the example
6. `cloudflared tunnel route dns morning-brief brief.yourdomain.com`
7. `docker compose up -d --build`

Friends subscribe to `https://brief.yourdomain.com/<token>/feed.xml`.
The token is in `local.yaml`. Keep it private.

## Voices

Kokoro is the proof-of-concept reader (`speak`).
Sesame CSM is the conversational upgrade:

```bash
# one-time (CUDA torch already needed for Sesame)
.venv\Scripts\pip install -r requirements-sesame.txt
.venv\Scripts\python brief.py speak-sesame --date YYYY-MM-DD
```

Hugging Face must already be logged in with access to `sesame/csm-1b` and `meta-llama/Llama-3.2-1B`.

After the named tunnel is up, put the public origin in `local.yaml`:

```yaml
token: ...
public_base_url: https://brief.yourdomain.com
```

Then `python brief.py publish --date YYYY-MM-DD` so the RSS enclosure URLs stay public.
