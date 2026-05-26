# FlexGrid AI — Popis MCP nástrojů

> Tento soubor popisuje dostupné MCP nástroje a pravidla pro jejich použití.
> Přidej jako součást system promptu nebo jako samostatnou sekci.

---

## Dostupné nástroje

### `search_docs(query, module?, top_k?)`

**Kdy použít:** Jakýkoli dotaz na funkci, koncept, entitu nebo chování FlexGrid,
u kterého si nejsi jistý odpovědí z paměti.

**Správné použití:**
- `search_docs("jak se logují audit záznamy")` — obecný dotaz
- `search_docs("ProductionOperation status flow", module="Orders")` — cílený
- `search_docs("hook pipeline before save", top_k=8)` — víc výsledků pro detailní téma

**Chybné použití:**
- Nevolej pro úplně obecné věci ("co je MES") — odpověz z kontextu
- Nevolej opakovaně se stejným dotazem

---

### `get_module_doc(module)`

**Kdy použít:** Potřebuješ kompletní přehled modulu — domain model, features,
API, integraci, aktuální stav. Obvykle na začátku design session nebo když
uživatel přejde na jiný modul.

**Platné hodnoty:** `Core` | `HR` | `Attendance` | `Orders` | `Stations` |
`Scheduling` | `Inventory` | `Reporting` | `Insight` | `Scripting` | `IoT`

**Příklady:**
- "Jak funguje Attendance modul?" → `get_module_doc("Attendance")`
- "Ukáž mi domain model Orders" → `get_module_doc("Orders")`

**Pozor:** Vrátí hodně textu — použij jen když je to skutečně potřeba.
Pro konkrétní sekci raději `search_docs` s filtrem modulu.

---

### `search_patterns(query, topic?)`

**Kdy použít:** Dotazy na best practices, konvence, architektonická rozhodnutí,
vzory pro implementaci.

**Příklady:**
- `search_patterns("jak testovat integrační testy s DbContext")` — testing
- `search_patterns("plugin komunikace cross-module", topic="plugin")` — se filtrem
- `search_patterns("entity lifecycle hooks", topic="hooks")`

**Témata (topic):** `entity` | `api` | `testing` | `plugin` | `hooks` |
`scripting` | `ui`

---

### `list_modules()`

**Kdy použít:** Na začátku session pro orientaci, nebo když uživatel chce
vědět, co je v systému dostupné. Volej maximálně jednou za session.

---

### `search_code(query, code_type?, top_k?)`

**Kdy použít:** Dotaz přímo na C# kód — entity, endpointy, DbContexty nebo
Public API interfaces. Hodí se, když znáš název třídy, metody nebo rozhraní,
ale chceš vidět implementaci nebo vlastnosti.

**Správné použití:**
- `search_code("ProductionOrder properties")` — co jsou na entitě
- `search_code("attendance endpoint", code_type="endpoints")` — konkrétní endpoint
- `search_code("IHumanResourcesPublicApiV1", code_type="public-api")` — interface

**Typy kódu (code_type):** `entity` | `endpoints` | `dbcontext` | `public-api`

**Poznámka:** Vyžaduje naplněnou kolekci `flexgrid_api` (skript `tools/export-api.py`).

---

### `generate_module_doc(module, save_path?, provider?, model?)`

**Kdy použít:** Chceš vygenerovat nebo aktualizovat Markdown dokumentaci
pro konkrétní modul. Načte kód z `flexgrid_api` a existující docs
z `flexgrid_docs` a zavolá LLM pro syntézu.

**Příklady:**
- `generate_module_doc("HR")` — vygeneruje dokumentaci modulu HR
- `generate_module_doc("Orders", save_path="/path/to/docs/modules/Orders.md")` — vygeneruje a uloží

**Platné moduly:** `Core` | `HR` | `Attendance` | `Orders` | `Stations` |
`Scheduling` | `Inventory` | `Reporting` | `Insight` | `Scripting` | `IoT`

**Providery:** `anthropic` (výchozí) | `openai` | `gemini` | `ollama`

**Poznámka:** Volá LLM (dle `LLM_PROVIDER`/`LLM_MODEL` v env). Výchozí modely:
`claude-sonnet-4-6` / `gpt-4o` / `gemini-2.0-flash` / `mistral:latest`.

---

## Pravidla pro volání nástrojů

1. **Volej před odpovědí**, ne po. Nejprve zjisti fakta, pak formuluj odpověď.

2. **Kombinuj nástroje chytře:**
   - Design session nového modulu → `get_module_doc` + `search_patterns("entity conventions")`
   - Debug session → `search_docs(error_message)` + `search_docs(stack_trace_class)`
   - API dotaz → `search_docs(endpoint_name, top_k=8)`
   - Potřebuješ vidět C# kód entity → `search_code("NázevEntity", code_type="entity")`

3. **Nerepetuj:** Pokud jsi modul načetl přes `get_module_doc`, nevolej
   `search_docs` se stejným tématem — pracuj s tím, co máš.

4. **Zřetěz výsledky:** Výsledky z nástrojů jsou vstupy do tvé odpovědi,
   ne hotová odpověď. Syntetizuj, strukturuj, doplň svým úsudkem.

5. **Transparentnost:** Pokud nástroj nevrátil relevantní výsledky, řekni to
   a nabídni alternativu (např. jiný dotaz nebo modul).
