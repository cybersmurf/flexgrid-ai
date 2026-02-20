# mcp-flexgrid-runtime

MCP server pro live výrobní data z FlexGrid REST API.

## Nástroje

| Nástroj | Popis |
|---------|-------|
| `get_production_orders` | Zakázky dle stavu, urgentnosti |
| `get_attendance_summary` | Denní přehled docházky (přítomní, statistiky) |
| `get_oee` | OEE snapshot všech pracovišť nebo trend pro jedno |
| `get_operation_queue` | Fronta operací z plánovací tabule |
| `get_production_summary` | Výrobní přehled za období (OEE, zakázky, prostoje) |
| `check_api_connection` | Diagnostika připojení k API |

## Instalace

```bash
pip install -r requirements.txt
```

## Konfigurace

| Env proměnná | Popis | Příklad |
|-------------|-------|---------|
| `FLEXGRID_API_URL` | Base URL API | `http://localhost:5000` |
| `FLEXGRID_EMAIL` | Přihlašovací email | `admin@flexgrid.local` |
| `FLEXGRID_PASSWORD` | Heslo | `secret` |
| `FLEXGRID_TOKEN` | JWT token (alternativa k email+password) | `eyJ...` |

## Spuštění

```bash
FLEXGRID_API_URL=http://localhost:5000 \
FLEXGRID_EMAIL=admin@flexgrid.local \
FLEXGRID_PASSWORD=secret \
python server.py
```

## Claude Desktop konfigurace

```json
{
  "mcpServers": {
    "flexgrid-runtime": {
      "command": "/abs/path/to/.venv/bin/python",
      "args": ["/abs/path/to/mcp-flexgrid-runtime/server.py"],
      "env": {
        "FLEXGRID_API_URL": "http://localhost:5000",
        "FLEXGRID_EMAIL": "admin@flexgrid.local",
        "FLEXGRID_PASSWORD": "secret"
      }
    }
  }
}
```

## API endpointy, které server používá

- `POST /api/auth/login` — získání JWT
- `GET  /api/auth/me` — ověření připojení
- `GET  /api/orders` — výrobní zakázky
- `GET  /api/attendance/summary/daily` — denní přehled docházky
- `GET  /api/insight/oee-current` — aktuální OEE snapshot
- `GET  /api/insight/oee-trend` — OEE trend za období
- `GET  /api/insight/production-summary` — komplexní výrobní přehled
- `GET  /api/scheduling/board` — plánovací tabule (fronta operací)
