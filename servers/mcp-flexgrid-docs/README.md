# mcp-flexgrid-docs

MCP server pro sémantické vyhledávání v dokumentaci FlexGrid MES.

## Jak to funguje

```
Claude / Gemini / OpenAI
        │  MCP (stdio nebo HTTP)
        ▼
  server.py (FastMCP)
        │  chromadb client
        ▼
  Chroma DB — kolekce `flexgrid_docs`
        │  naplněno přes
        ▼
  tools/export-docs.py (z FlexGrid repo)
        │  parsuje
        ▼
  docs/*.md, docs/modules/*.md, docs/ADR/*.md, CLAUDE.md
```

## Instalace

```bash
pip install -r requirements.txt
```

## Spuštění

```bash
# Lokální Chroma (data v .chroma/)
python server.py

# Vzdálený Chroma HTTP server
CHROMA_URL=http://localhost:8000 python server.py

# Vlastní cesta pro lokální data
CHROMA_PATH=/data/flexgrid-chroma python server.py
```

## Nástroje

### `search_docs(query, module?, top_k?)`

Sémantické vyhledávání přes všechny dokumenty.

```
query:   "Jak funguje plugin DbContext?"
module:  "HR"       (volitelný filtr)
top_k:   5          (výchozí)
```

### `get_module_doc(module)`

Vrátí kompletní dokumentaci modulu.

```
module:  "Orders"
```

Platné moduly: `Core | HR | Attendance | Orders | Stations | Scheduling |
Inventory | Reporting | Insight | Scripting | IoT`

### `search_patterns(query, topic?)`

Hledá best practices a architektonické vzory.

```
query:   "entity hooks lifecycle"
topic:   "plugin"   (volitelný filtr: entity|api|testing|plugin|hooks|scripting|ui)
```

### `list_modules()`

Vypíše dostupné moduly a počty chunků — ověření, že Chroma je naplněná.

## Claude Desktop konfigurace

Lokální setup (PersistentClient — bez Docker):

```json
{
  "mcpServers": {
    "flexgrid-docs": {
      "command": "/Users/petrsramek/Develop/FlexGrid/flexgrid-ai/servers/mcp-flexgrid-docs/.venv/bin/python",
      "args": ["/Users/petrsramek/Develop/FlexGrid/flexgrid-ai/servers/mcp-flexgrid-docs/server.py"],
      "env": {
        "CHROMA_PATH": "/Users/petrsramek/Develop/FlexGrid/chroma-data"
      }
    }
  }
}
```

## Prerekvizity

Před spuštěním musí být Chroma naplněná:

```bash
cd /path/to/flexgrid
docker run -d -p 8000:8000 chromadb/chroma
pip install chromadb
python tools/export-docs.py --chroma-url http://localhost:8000 --clear
```
