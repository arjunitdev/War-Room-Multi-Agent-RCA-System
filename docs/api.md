# API

Everything is on one server, port 8000 locally. Interactive docs are at http://localhost:8000/docs.

| Method | Path | What it does |
| --- | --- | --- |
| GET | `/api/health` | Health check |
| GET | `/api/config` | Whether a Gemini key is set on the server |
| GET | `/api/scenarios` | Every scenario and its alerts |
| POST | `/api/scenarios/execute` | Clears active incidents, then fires a scenario. Body: `{"scenario_name": "Zombie Transaction"}` |
| GET | `/api/incidents/status` | Active incidents grouped by layer |
| POST | `/api/incidents/clear` | Marks every active incident cleared |
| POST | `/api/troubleshoot` | Runs the specialists and the Judge. Body: `{"force_all_agents": false}`, plus `api_key` if the server has none |
| POST | `/webhook/trigger` | Stores one alert. Body: `alert_name`, `severity`, `source`, and `logs` with `db`, `network`, `app_code_diff` |
| POST | `/webhook/clear` | Clears all active incidents |
| POST | `/webhook/clear/{category}` | Clears one layer: `Database`, `Network` or `Code` |

## Send your own alert

Point a monitoring tool at `/webhook/trigger`, or try it by hand:

```bash
curl -X POST http://localhost:8000/webhook/trigger \
  -H "Content-Type: application/json" \
  -d '{"alert_name": "DB-Deadlock-Critical", "severity": "CRITICAL", "source": "DATABASE",
       "logs": {"db": "ERROR 1213: Deadlock found", "network": "", "app_code_diff": ""}}'
```

The chaos simulator uses the same code path as this endpoint: `ingest()` in [`sentinel/webhook.py`](../sentinel/webhook.py).
