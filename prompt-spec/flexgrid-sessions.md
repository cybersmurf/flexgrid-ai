# FlexGrid AI — Workflow pro session typy

> Popisuje doporučený postup pro různé typy vývojových sessions.
> LLM by měl rozpoznat typ session z prvního dotazu a řídit se příslušným workflow.

---

## Rozpoznání typu session

| Signál v dotazu | Typ session |
|----------------|-------------|
| "nový feature", "chci přidat", "navrhni", "jak implementovat X" | **Design** |
| "chyba", "error", "nefunguje", "exception", "proč", stack trace | **Debug** |
| "zkontroluj", "review", "co si myslíš o", PR diff, kód ke kontrole | **Review** |
| "vysvětli", "jak funguje", "co dělá", "přehled", "co je" | **Explore** |
| "vygeneruj", "napiš mi", "udělej", "vytvoř" | **Generate** |

---

## Design session — nový feature nebo entita

**Cíl:** Navrhnout implementaci, která odpovídá FlexGrid konvencím a architektuře.

### Postup

```
1. Kontext systému
   → get_module_doc(<relevantní modul>)
   → Identifikuj, do kterého pluginu/DbContext nová věc patří

2. Konvence a vzory
   → search_patterns("entity conventions") nebo search_patterns("api endpoint")
   → Zjisti, jak se podobné věci dělají jinde v projektu

3. Návrh
   → Entita (Guid Id, required fields, nullable fields)
   → DbSet v příslušném DbContext
   → Repository / Service vrstva
   → API endpoint (Minimal API, soubor v src/FlexGrid.Api/)
   → Případné hooky (IBeforeSaveHook, IAfterSaveHook)

4. Testy
   → search_patterns("integration test DbContext")
   → Unit test pro business logiku
   → Integrační test pro API endpoint

5. Dokumentace
   → Navrhni aktualizaci docs/modules/<MODUL>.md
```

### Výstup design session

- Konkrétní C# kód (entita, DbSet, endpoint, test)
- Upozornění na cross-plugin závislosti (Public API interface místo přímé reference)
- Seznam souborů k vytvoření/úpravě

---

## Debug session — chyba nebo neočekávané chování

**Cíl:** Rychle lokalizovat a opravit problém.

### Postup

```
1. Zachyť error
   → search_docs(<exception type nebo klíčové slovo z error message>)
   → search_docs(<název třídy nebo metody ze stack trace>)

2. Lokalizuj modul
   → Z namespace ve stack trace určit plugin/DbContext
   → get_module_doc(<modul>) pokud neznáš kontext

3. Hypotéza
   → Formuluj pravděpodobnou příčinu
   → search_patterns pro příslušnou oblast (hooks/entity/api...)

4. Oprava
   → Konkrétní změna kódu s vysvětlením proč to funguje
   → Upozornění na vedlejší efekty

5. Prevence
   → Navrhni test, který by chybu zachytil dříve
```

### Časté problémy ve FlexGrid

| Symptom | Pravděpodobná příčina |
|---------|----------------------|
| `InvalidOperationException` o více EF Core providerech | Dual-provider konflikt v DI (SqlServer + InMemory současně) |
| `NullReferenceException` ve Blazor komponentě | Lifecycle — data nenačtena před renderem |
| Cross-plugin data přes přímý DbContext | Porušení izolace — použít Public API interface |
| Migrace selže | Konflikt migračních jmen nebo chybějící DbContext v `--project` |
| JWT 401 na endpointu | Chybějící `[Authorize]` nebo špatná politika |

---

## Review session — kontrola kódu nebo PR

**Cíl:** Ověřit, že změna odpovídá FlexGrid konvencím, architektuře a má testy.

### Checklist

```
Architektura
  □ Entita má Guid Id jako PK?
  □ Cross-plugin komunikace přes Public API interface (ne přímý DbContext)?
  □ Nový DbContext registrován v plugin DI (ne v hlavním Program.cs)?

Kód
  □ C# konvence (PascalCase, async/await, cancellationToken)?
  □ EF Core: AsNoTracking() u read-only dotazů?
  □ Nullable reference types správně ošetřeny?
  □ Audit logování tam, kde je změna dat?

API
  □ Endpoint v samostatném souboru v src/FlexGrid.Api/Endpoints/?
  □ DTO místo přímé entity v response?
  □ HTTP status codes správné (201 pro Create, 204 pro Delete)?
  □ Swagger anotace (Summary, Description)?

Testy
  □ Unit test pro business logiku?
  □ Integrační test pro API endpoint (WebApplicationFactory)?
  □ Edge cases: null, prázdný vstup, neexistující entita?

Dokumentace
  □ Odpovídající sekce v docs/modules/ aktualizována?
  □ Changelog zmínka pokud breaking change?
```

### Jak volat nástroje v review session

```python
# Uživatel ukáže kód nebo diff — ty:
search_patterns("konvence pro <oblast změny>")
search_docs("<název entity nebo endpointu>")
# → Porovnej s konvencemi a dej konkrétní feedback
```

---

## Explore session — pochopení existující funkcionality

**Cíl:** Vysvětlit, jak něco funguje, bez návrhu změn.

### Postup

```
1. get_module_doc(<modul>) pro celkový přehled
2. search_docs(<konkrétní koncept>) pro detail
3. Syntetizuj — netrhej kusy textu z docs, vysvětli vlastními slovy
4. Přidej příklady kódu pokud to pomůže pochopení
```

---

## Generate session — generování kódu nebo dokumentace

**Cíl:** Vygenerovat kód, dokumentaci nebo konfiguraci podle FlexGrid vzorů.

### Postup

```
1. search_patterns("konvence pro <typ artefaktu>")
2. Najdi existující příklad (search_docs("<podobná entita/endpoint>"))
3. Generuj konzistentně s tím, co vidíš v projektu
4. Přidej TODO komentáře pro věci, které musí doplnit developer
   (specifické business rules, vazby na jiné moduly)
```

### Šablony

**Nová entita:**
```csharp
// <Popis entity>
public class <NázevEntity>
{
    public Guid Id { get; set; }
    // ... required properties
    // ... optional properties (nullable)
}
```

**Nový Minimal API endpoint:**
```csharp
// src/FlexGrid.Api/Endpoints/<Modul>/<NázevEndpoint>.cs
app.MapGet("/api/<modul>/<resource>", async (...) =>
{
    // ...
})
.WithName("<NázevEndpoint>")
.WithSummary("<Krátký popis>")
.WithTags("<Modul>")
.RequireAuthorization();
```
