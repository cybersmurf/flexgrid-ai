#!/usr/bin/env python3
"""
mcp-flexgrid-docs — MCP server pro dokumentaci FlexGrid

Vystavuje sémantické vyhledávání nad Chroma kolekcí `flexgrid_docs`,
naplněnou skriptem tools/export-docs.py z hlavního FlexGrid repo.

Konfigurace (env proměnné):
    CHROMA_URL   — HTTP adresa Chroma serveru (např. http://localhost:8000)
                   Pokud není nastaveno, použije lokální PersistentClient.
    CHROMA_PATH  — Cesta pro lokální Chroma data (výchozí: .chroma)

Spuštění:
    python server.py                                  # stdio (Claude Desktop)
    CHROMA_URL=http://localhost:8000 python server.py
"""

from __future__ import annotations

import logging
import os
from typing import Optional

import chromadb
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Konfigurace
# ---------------------------------------------------------------------------

CHROMA_URL = os.environ.get("CHROMA_URL")
CHROMA_PATH = os.environ.get("CHROMA_PATH", ".chroma")
COLLECTION_NAME = "flexgrid_docs"
API_COLLECTION_NAME = "flexgrid_api"

# LLM konfigurace pro generate_module_doc
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "anthropic")   # anthropic | openai | gemini | ollama
LLM_MODEL = os.environ.get("LLM_MODEL", "")                  # prázdné = výchozí model pro daného providera
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")

_DEFAULT_MODELS: dict[str, str] = {
    "anthropic": "claude-sonnet-4-6",
    "openai":    "gpt-4o",
    "gemini":    "gemini-2.0-flash",
    "ollama":    "mistral:latest",
}

VALID_MODULES = {
    "CORE", "HR", "ATTENDANCE", "ORDERS", "STATIONS",
    "SCHEDULING", "INVENTORY", "REPORTING", "INSIGHT", "SCRIPTING", "IOT",
}

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="flexgrid-docs",
    instructions=(
        "MCP server pro dokumentaci FlexGrid MES. "
        "Umožňuje sémantické vyhledávání v docs (RAG přes Chroma). "
        "Používej search_docs pro obecné dotazy, get_module_doc pro kompletní "
        "dokumentaci konkrétního modulu a search_patterns pro architektonické vzory."
    ),
)

# ---------------------------------------------------------------------------
# Chroma klient (lazy singleton)
# ---------------------------------------------------------------------------

_client = None
_collection = None
_api_collection = None


def get_chroma_client():
    global _client
    if _client is not None:
        return _client
    if CHROMA_URL:
        log.info("Připojuji se na Chroma HTTP server: %s", CHROMA_URL)
        _client = chromadb.HttpClient(host=CHROMA_URL)
    else:
        log.info("Používám lokální Chroma PersistentClient: %s", CHROMA_PATH)
        _client = chromadb.PersistentClient(path=CHROMA_PATH)
    return _client


def get_collection():
    global _collection
    if _collection is None:
        _collection = get_chroma_client().get_or_create_collection(COLLECTION_NAME)
    return _collection


def get_api_collection():
    global _api_collection
    if _api_collection is None:
        try:
            _api_collection = get_chroma_client().get_collection(API_COLLECTION_NAME)
        except Exception:
            _api_collection = None
    return _api_collection


# ---------------------------------------------------------------------------
# Nástroje
# ---------------------------------------------------------------------------

@mcp.tool()
def search_docs(
    query: str,
    module: Optional[str] = None,
    top_k: int = 5,
) -> str:
    """
    Hledá v dokumentaci FlexGrid MES pomocí sémantického vyhledávání (RAG).

    Args:
        query:  Co hledáš — popis problému, funkce, konceptu.
        module: Nepovinný filtr modulu: Core | HR | Attendance | Orders |
                Stations | Scheduling | Inventory | Reporting | Insight |
                Scripting | IoT
        top_k:  Počet výsledků (1–20, výchozí 5).
    """
    collection = get_collection()
    top_k = max(1, min(top_k, 20))

    where: dict | None = None
    if module:
        normalized = module.upper()
        if normalized not in VALID_MODULES:
            return (
                f"Neznámý modul '{module}'. "
                f"Platné hodnoty: {', '.join(sorted(VALID_MODULES))}"
            )
        where = {"module": normalized}

    try:
        results = collection.query(
            query_texts=[query],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        return f"Chyba při vyhledávání: {e}"

    docs = results["documents"][0]
    metas = results["metadatas"][0]
    dists = results["distances"][0]

    if not docs:
        return "Nenalezeny žádné relevantní dokumenty."

    lines: list[str] = []
    for doc, meta, dist in zip(docs, metas, dists):
        # Chroma cosine distance: 0 = identický, 2 = opačný; relevance 0–100 %
        relevance = round(max(0.0, (1.0 - dist / 2.0)) * 100, 1)
        lines.append(
            f"### [{meta['module']}] {meta['section']}  "
            f"_(relevance {relevance} %)_\n"
        )
        lines.append(f"*Zdroj: `{meta['path']}`*\n")
        lines.append(doc)
        lines.append("\n---\n")

    return "\n".join(lines)


@mcp.tool()
def get_module_doc(module: str) -> str:
    """
    Vrátí kompletní dokumentaci pro konkrétní FlexGrid modul.

    Args:
        module: Název modulu — Core | HR | Attendance | Orders | Stations |
                Scheduling | Inventory | Reporting | Insight | Scripting | IoT
    """
    collection = get_collection()
    normalized = module.upper()

    if normalized not in VALID_MODULES:
        return (
            f"Neznámý modul '{module}'. "
            f"Platné hodnoty: {', '.join(sorted(VALID_MODULES))}"
        )

    try:
        results = collection.get(
            where={"module": normalized},
            include=["documents", "metadatas"],
        )
    except Exception as e:
        return f"Chyba při načítání dokumentace: {e}"

    if not results["documents"]:
        return (
            f"Dokumentace pro modul '{module}' nenalezena v Chroma. "
            "Spusť export-docs.py pro naplnění kolekce."
        )

    # Seřadit chunky podle sekce (abecedně — preamble začíná názvem modulu)
    pairs = sorted(
        zip(results["documents"], results["metadatas"]),
        key=lambda p: p[1].get("section", ""),
    )

    lines: list[str] = [f"# Dokumentace modulu {normalized}\n\n"]
    for doc, meta in pairs:
        lines.append(doc)
        lines.append("\n\n---\n\n")

    return "".join(lines)


@mcp.tool()
def search_patterns(
    query: str,
    topic: Optional[str] = None,
) -> str:
    """
    Hledá best practices, architektonické vzory a konvence ve FlexGrid.

    Args:
        query: Co hledáš (např. "plugin DbContext", "entity hooks", "testing").
        topic: Nepovinný filtr tématu:
               entity | api | testing | plugin | hooks | scripting | ui
    """
    collection = get_collection()

    # Rozšíříme dotaz o klíčová slova pro lepší precision
    augmented_query = f"best practices patterns architecture conventions {query}"
    if topic:
        augmented_query = f"{topic} {augmented_query}"

    # Filtrujeme na typy dokumentů relevantní pro vzory
    where = {"doc_type": {"$in": ["guide", "api", "context", "adr"]}}

    try:
        results = collection.query(
            query_texts=[augmented_query],
            n_results=5,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        return f"Chyba při vyhledávání vzorů: {e}"

    docs = results["documents"][0]
    metas = results["metadatas"][0]
    dists = results["distances"][0]

    if not docs:
        return "Nenalezeny žádné relevantní vzory nebo best practices."

    lines: list[str] = []
    for doc, meta, dist in zip(docs, metas, dists):
        relevance = round(max(0.0, (1.0 - dist / 2.0)) * 100, 1)
        lines.append(
            f"### [{meta['doc_type'].upper()}] {meta['section']}  "
            f"_(relevance {relevance} %)_\n"
        )
        lines.append(f"*Zdroj: `{meta['path']}`*\n")
        lines.append(doc)
        lines.append("\n---\n")

    return "\n".join(lines)


@mcp.tool()
def list_modules() -> str:
    """
    Vypíše dostupné FlexGrid moduly a počty dokumentačních chunků v Chroma.
    Pomáhá zjistit, která dokumentace je dostupná.
    """
    collection = get_collection()

    try:
        all_metas = collection.get(include=["metadatas"])["metadatas"]
    except Exception as e:
        return f"Chyba při načítání metadat: {e}"

    if not all_metas:
        return (
            "Kolekce je prázdná. Spusť export-docs.py pro naplnění:\n"
            "  python tools/export-docs.py --dry-run"
        )

    counts: dict[str, int] = {}
    for meta in all_metas:
        module = meta.get("module", "UNKNOWN")
        counts[module] = counts.get(module, 0) + 1

    total = sum(counts.values())
    lines = [f"## Dostupné moduly v Chroma ({total} chunků celkem)\n"]

    for module, count in sorted(counts.items()):
        bar = "█" * min(count // 2, 20)
        lines.append(f"- **{module:<35}** {count:>3} chunků  {bar}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Nástroj: prohledávání C# kódu
# ---------------------------------------------------------------------------

@mcp.tool()
def search_code(
    query: str,
    code_type: Optional[str] = None,
    top_k: int = 5,
) -> str:
    """
    Hledá v C# zdrojovém kódu FlexGrid — entity, endpointy, DbContexty,
    Public API interfaces.

    Args:
        query:     Co hledáš (např. "ProductionOrder properties", "Worker skills",
                   "attendance endpoint", "IProductionPublicApiV1").
        code_type: Volitelný filtr: entity | endpoints | dbcontext | public-api
        top_k:     Počet výsledků (1–20, výchozí 5).
    """
    col = get_api_collection()
    if col is None:
        return (
            "Kolekce `flexgrid_api` není dostupná. "
            "Spusť: `python tools/export-api.py --chroma-path <path> --clear`"
        )

    top_k = max(1, min(top_k, 20))
    where: dict | None = None
    if code_type:
        valid = {"entity", "endpoints", "dbcontext", "public-api"}
        if code_type not in valid:
            return f"Neplatný code_type '{code_type}'. Platné: {', '.join(sorted(valid))}"
        where = {"type": code_type}

    try:
        results = col.query(
            query_texts=[query],
            n_results=top_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        return f"Chyba při vyhledávání: {e}"

    docs = results["documents"][0]
    metas = results["metadatas"][0]
    dists = results["distances"][0]

    if not docs:
        return "Žádné výsledky nenalezeny v kódu."

    lines: list[str] = []
    for doc, meta, dist in zip(docs, metas, dists):
        relevance = round(max(0.0, (1.0 - dist / 2.0)) * 100, 1)
        label = f"[{meta.get('type','?').upper()}] {meta.get('name','?')}"
        lines.append(f"### {label}  _(relevance {relevance} %)_\n")
        lines.append(f"*`{meta.get('path','')}`*\n")
        lines.append(doc)
        lines.append("\n---\n")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM helper — podporuje Anthropic, OpenAI, Gemini, Ollama
# ---------------------------------------------------------------------------

def _call_llm(system: str, user: str, provider: str, model: str) -> str:
    """Zavolá LLM podle providera a vrátí textovou odpověď."""
    if provider == "anthropic":
        import anthropic as _ant
        client = _ant.Anthropic()
        resp = client.messages.create(
            model=model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return resp.content[0].text

    elif provider in ("openai", "gemini", "ollama"):
        import openai as _oai
        if provider == "ollama":
            client = _oai.OpenAI(base_url=f"{OLLAMA_URL}/v1", api_key="ollama")
        elif provider == "gemini":
            api_key = os.environ.get("GEMINI_API_KEY", "")
            client = _oai.OpenAI(
                base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
                api_key=api_key,
            )
        else:  # openai
            client = _oai.OpenAI()  # čte OPENAI_API_KEY z env
        resp = client.chat.completions.create(
            model=model,
            max_tokens=4096,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""

    else:
        raise ValueError(f"Neznámý provider '{provider}'. Platné: anthropic, openai, gemini, ollama")


# ---------------------------------------------------------------------------
# Nástroj: generování dokumentace modulu pomocí LLM
# ---------------------------------------------------------------------------

@mcp.tool()
def generate_module_doc(
    module: str,
    save_path: Optional[str] = None,
    provider: Optional[str] = None,
    model: Optional[str] = None,
) -> str:
    """
    Vygeneruje (nebo zaktualizuje) dokumentaci pro FlexGrid modul pomocí LLM.

    Postup:
      1. Načte entity, endpointy a DbContext z kolekce flexgrid_api.
      2. Načte existující dokumentaci z kolekce flexgrid_docs.
      3. Zavolá LLM pro syntézu uceleného Markdown dokumentu.
      4. Vrátí vygenerovaný Markdown (+ volitelně uloží do souboru).

    Args:
        module:    Název modulu — Core | HR | Attendance | Orders | Stations |
                   Scheduling | Inventory | Reporting | Insight | Scripting | IoT
        save_path: Nepovinná cesta, kam uložit výsledný Markdown
                   (např. /path/to/docs/modules/HR.md).
                   Pokud není zadáno, dokument se jen vrátí.
        provider:  LLM provider: anthropic | openai | gemini | ollama
                   (výchozí: env LLM_PROVIDER nebo "anthropic")
        model:     Název modelu (výchozí podle providera:
                   anthropic→claude-sonnet-4-6, openai→gpt-4o,
                   gemini→gemini-2.0-flash, ollama→mistral:latest)
    """
    _provider = (provider or LLM_PROVIDER).lower()
    _model = model or LLM_MODEL or _DEFAULT_MODELS.get(_provider, "")

    normalized = module.upper()
    if normalized not in VALID_MODULES:
        return (
            f"Neznámý modul '{module}'. "
            f"Platné hodnoty: {', '.join(sorted(VALID_MODULES))}"
        )

    # ── 1. Kód z flexgrid_api ──────────────────────────────────────────────
    api_col = get_api_collection()
    code_sections: list[str] = []

    if api_col is not None:
        try:
            code_results = api_col.query(
                query_texts=[f"{normalized} module entities endpoints"],
                n_results=15,
                include=["documents", "metadatas"],
            )
            for doc, meta in zip(code_results["documents"][0], code_results["metadatas"][0]):
                label = f"[{meta.get('type','?').upper()}] {meta.get('name','?')} ({meta.get('path','')})" 
                code_sections.append(f"```\n// {label}\n{doc}\n```")
        except Exception as e:
            log.warning("Chyba při načítání kódu pro %s: %s", normalized, e)

    # ── 2. Existující dokumentace z flexgrid_docs ──────────────────────────
    doc_col = get_collection()
    existing_sections: list[str] = []

    try:
        doc_results = doc_col.get(
            where={"module": normalized},
            include=["documents", "metadatas"],
        )
        pairs = sorted(
            zip(doc_results["documents"], doc_results["metadatas"]),
            key=lambda p: p[1].get("section", ""),
        )
        for doc, meta in pairs:
            existing_sections.append(f"### {meta.get('section', '')}\n{doc}")
    except Exception as e:
        log.warning("Chyba při načítání docs pro %s: %s", normalized, e)

    if not code_sections and not existing_sections:
        return (
            f"Nenalezena žádná data pro modul '{normalized}'. "
            "Spusť export-docs.py a export-api.py pro naplnění Chroma."
        )

    # ── 3. Sestavení promptu ───────────────────────────────────────────────
    code_block = "\n\n".join(code_sections) if code_sections else "(žádná data z kódu)"
    docs_block = "\n\n".join(existing_sections) if existing_sections else "(žádná existující dokumentace)"

    system_prompt = (
        "Jsi technický spisovatel specializovaný na FlexGrid MES. "
        "Píšeš přesnou, strukturovanou dokumentaci ve formátu Markdown. "
        "Výstup musí začínat nadpisem # a obsahovat sekce: "
        "Přehled, Doménový model (entity a jejich klíčové vlastnosti), "
        "API endpointy, Integrace a závislosti, Aktuální stav. "
        "Piš česky, technicky přesně a stručně."
    )

    user_prompt = (
        f"Vygeneruj kompletní dokumentaci pro modul **{normalized}** systému FlexGrid MES.\n\n"
        f"## Zdrojový kód (entity, endpointy, DbContext)\n\n{code_block}\n\n"
        f"## Existující dokumentace (referenční materiál)\n\n{docs_block}\n\n"
        "Syntetizuj vše do jednoho uceleného Markdown dokumentu. "
        "Pokud existující dokumentace obsahuje informace, které v kódu nejsou, zachovej je. "
        "Oprav případné nesrovnalosti podle kódu."
    )

    # ── 4. Volání LLM ─────────────────────────────────────────────────────
    log.info("generate_module_doc: provider=%s model=%s", _provider, _model)
    try:
        generated = _call_llm(system_prompt, user_prompt, _provider, _model)
    except Exception as e:
        return f"Chyba při volání LLM ({_provider}/{_model}): {e}"

    # ── 5. Volitelné uložení ───────────────────────────────────────────────
    if save_path:
        try:
            import pathlib
            pathlib.Path(save_path).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(save_path).write_text(generated, encoding="utf-8")
            footer = f"\n\n---\n*Dokument uložen: `{save_path}`*"
        except Exception as e:
            footer = f"\n\n---\n*Varování: nepodařilo se uložit do `{save_path}`: {e}*"
    else:
        footer = ""

    return generated + footer


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    mcp.run()
