# Working on Sentinel

Notes for coding agents (and people) changing this repo. Keep this file short.

## Commands

```bash
uv sync                          # install Python packages from uv.lock
uv run python run.py --reload    # build web/ if needed, serve on :8000
cd web && npm ci && npm run dev  # React with hot reload on :3000, proxied to :8000
uv lock                          # after changing dependencies in pyproject.toml
python docs/images/make_diagrams.py docs/images   # redraw the README diagrams
```

## Where things live

- Server routes: `sentinel/app.py`. Alert inbox: `sentinel/webhook.py`.
- Agent prompts: `sentinel/agents/specialists.py` and `sentinel/agents/judge.py`.
- Every Gemini call goes through `generate_structured()` in `sentinel/agents/gemini.py`.
- Scenarios: `sentinel/incidents/scenarios.py`.

## Rules

- A specialist only ever gets its own layer's log field. Don't pass other layers' logs to it.
- Agent answers must fit `sentinel/agents/schemas.py`. Add rules as Pydantic validators, not JSON schema keywords, so Gemini still gets a plain schema.
- Keep `tool.vercel.entrypoint` in `pyproject.toml` pointing at `sentinel.app:app`.
- `web/src/index.css` is precompiled. New Tailwind classes won't appear until it's rebuilt.
- Never commit `.env` or a real API key.
- When you add a file, add a line for it in `docs/files.md`.
