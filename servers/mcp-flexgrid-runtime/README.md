# mcp-flexgrid-runtime

> **Stav:** Plánováno (Step 2)

MCP server pro čtení live dat z FlexGrid REST API.

## Plánované nástroje

- `get_production_orders` — Zakázky dle statusu/filtru
- `get_attendance_summary` — Docházkový přehled za den/týden
- `get_oee` — OEE metriky pro pracoviště
- `get_operation_queue` — Fronta operací pro pracoviště

## Konfigurace (plánováno)

```env
FLEXGRID_API_URL=http://localhost:5000
FLEXGRID_API_KEY=...
```

Viz `AI_STACK_ANALYSIS.md` v hlavním FlexGrid repo pro detaily.
