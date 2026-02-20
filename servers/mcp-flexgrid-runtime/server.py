#!/usr/bin/env python3
"""
mcp-flexgrid-runtime — MCP server pro live data z FlexGrid REST API

Poskytuje read-only přístup k výrobním datům FlexGrid přes REST API.
Nevyžaduje přímý přístup k databázi — komunikuje přes standardní HTTP API.

Konfigurace (env proměnné):
    FLEXGRID_API_URL   — Base URL API (povinné, např. http://localhost:5000)
    FLEXGRID_EMAIL     — Přihlašovací email (pro automatický login)
    FLEXGRID_PASSWORD  — Heslo (pro automatický login)
    FLEXGRID_TOKEN     — JWT token (alternativa k email+password)

Spuštění:
    FLEXGRID_API_URL=http://localhost:5000 \
    FLEXGRID_EMAIL=admin@flexgrid.local \
    FLEXGRID_PASSWORD=secret \
    python server.py
"""

from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
from typing import Any, Optional

import httpx
from mcp.server.fastmcp import FastMCP

# ---------------------------------------------------------------------------
# Konfigurace
# ---------------------------------------------------------------------------

API_URL = os.environ.get("FLEXGRID_API_URL", "http://localhost:5000").rstrip("/")
EMAIL = os.environ.get("FLEXGRID_EMAIL", "")
PASSWORD = os.environ.get("FLEXGRID_PASSWORD", "")
STATIC_TOKEN = os.environ.get("FLEXGRID_TOKEN", "")

REQUEST_TIMEOUT = 10.0

logging.basicConfig(level=logging.INFO, format="%(levelname)s  %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MCP server
# ---------------------------------------------------------------------------

mcp = FastMCP(
    name="flexgrid-runtime",
    instructions=(
        "MCP server pro live výrobní data FlexGrid MES. "
        "Poskytuje přístup k zakázkám, docházce, OEE metrikám a frontě operací. "
        "Data jsou read-only z FlexGrid REST API."
    ),
)

# ---------------------------------------------------------------------------
# HTTP klient + autentizace
# ---------------------------------------------------------------------------

class FlexGridClient:
    """Jednoduchý HTTP klient s lazy JWT autentizací."""

    def __init__(self):
        self._token: str | None = STATIC_TOKEN or None
        self._token_expires: datetime | None = None
        self._client = httpx.Client(
            base_url=API_URL,
            timeout=REQUEST_TIMEOUT,
        )

    def _ensure_token(self) -> None:
        """Přihlásí se a získá JWT token, pokud ještě nemáme platný."""
        if self._token and (
            self._token_expires is None or datetime.now() < self._token_expires
        ):
            return

        if not EMAIL or not PASSWORD:
            raise RuntimeError(
                "Není nastaven FLEXGRID_TOKEN ani FLEXGRID_EMAIL+FLEXGRID_PASSWORD. "
                "Nastav tyto env proměnné."
            )

        log.info("Přihlašuji se do FlexGrid API jako %s", EMAIL)
        resp = self._client.post(
            "/api/auth/login",
            json={"email": EMAIL, "password": PASSWORD},
        )
        resp.raise_for_status()
        data = resp.json()

        if not data.get("success"):
            raise RuntimeError(f"Přihlášení selhalo: {data.get('error')}")

        self._token = data["accessToken"]
        expires_at = data.get("expiresAt")
        if expires_at:
            # Odečteme 60 s jako buffer
            self._token_expires = datetime.fromisoformat(expires_at) - timedelta(seconds=60)

        log.info("Přihlášení OK, token platí do %s", self._token_expires)

    def get(self, path: str, **params) -> Any:
        self._ensure_token()
        resp = self._client.get(
            path,
            params={k: v for k, v in params.items() if v is not None},
            headers={"Authorization": f"Bearer {self._token}"},
        )
        resp.raise_for_status()
        return resp.json()


_client: FlexGridClient | None = None


def client() -> FlexGridClient:
    global _client
    if _client is None:
        _client = FlexGridClient()
    return _client


def _fmt_error(e: Exception) -> str:
    if isinstance(e, httpx.HTTPStatusError):
        return f"HTTP {e.response.status_code}: {e.response.text[:200]}"
    if isinstance(e, RuntimeError):
        return str(e)
    return f"Chyba: {e}"


# ---------------------------------------------------------------------------
# Nástroje
# ---------------------------------------------------------------------------

@mcp.tool()
def get_production_orders(
    status: Optional[str] = None,
    limit: int = 20,
    urgent_only: bool = False,
) -> str:
    """
    Vrátí výrobní zakázky z FlexGrid.

    Args:
        status:      Filtr stavu: Planned | Released | InProgress | Completed |
                     Closed | Cancelled. Bez filtru vrátí všechny aktivní.
        limit:       Maximální počet zakázek (1–100, výchozí 20).
        urgent_only: True = pouze urgentní zakázky.
    """
    try:
        data = client().get(
            "/api/orders",
            page=1,
            pageSize=min(max(1, limit), 100),
            status=status,
        )
    except Exception as e:
        return _fmt_error(e)

    items = data.get("items") or data if isinstance(data, list) else []
    if urgent_only:
        items = [o for o in items if o.get("isUrgent")]

    if not items:
        return "Žádné zakázky nenalezeny."

    lines = [f"## Výrobní zakázky ({len(items)} výsledků)\n"]
    for o in items:
        planned = o.get("plannedStartAt", "")[:10] if o.get("plannedStartAt") else "—"
        end = o.get("plannedEndAt", "")[:10] if o.get("plannedEndAt") else "—"
        urgent = " 🔴 URGENTNÍ" if o.get("isUrgent") else ""
        delayed = " ⚠️ ZPOŽDĚNÍ" if o.get("isDelayed") else ""
        pct = o.get("completionPercentage", 0)

        lines.append(
            f"- **{o['orderNumber']}** {o.get('name') or ''}  "
            f"`{o['status']}`{urgent}{delayed}\n"
            f"  Množství: {o['producedQuantity']}/{o['plannedQuantity']} {o.get('unit','')}  "
            f"({pct:.0f} %)  |  "
            f"Plán: {planned} → {end}"
        )

    total = data.get("totalCount") if isinstance(data, dict) else None
    if total and total > len(items):
        lines.append(f"\n_Zobrazeno {len(items)} z {total} zakázek._")

    return "\n".join(lines)


@mcp.tool()
def get_attendance_summary(
    target_date: Optional[str] = None,
    work_center_id: Optional[str] = None,
) -> str:
    """
    Vrátí denní přehled docházky.

    Args:
        target_date:    Datum ve formátu YYYY-MM-DD (výchozí: dnes).
        work_center_id: UUID pracoviště pro filtrování (volitelné).
    """
    day = target_date or date.today().isoformat()
    try:
        summary = client().get(
            "/api/attendance/summary/daily",
            date=day,
            workCenterId=work_center_id,
        )
    except Exception as e:
        return _fmt_error(e)

    wc_name = summary.get("workCenterName") or "všechna pracoviště"
    lines = [
        f"## Docházka — {day}  ({wc_name})\n",
        f"| Metrika | Hodnota |",
        f"|---------|---------|",
        f"| Naplánováno | {summary.get('totalScheduled', '—')} |",
        f"| Přítomno    | {summary.get('totalPresent', '—')} |",
        f"| Chybí       | {summary.get('totalAbsent', '—')} |",
        f"| Pozdní příchod | {summary.get('totalLate', '—')} |",
        f"| Odpracováno celkem | {summary.get('totalWorkedHours', 0):.1f} h |",
        f"| Míra přítomnosti | {summary.get('attendanceRate', 0):.1f} % |",
    ]

    present = summary.get("presentWorkers") or []
    if present:
        lines.append(f"\n### Přítomní pracovníci ({len(present)})")
        for w in present[:15]:
            wc = w.get("currentWorkCenterName") or "—"
            worked = w.get("workedHoursToday", 0)
            lines.append(f"- Worker `{w['workerId']}` — {wc}  ({worked:.1f} h dnes)")
        if len(present) > 15:
            lines.append(f"_… a dalších {len(present) - 15} pracovníků_")

    absent = summary.get("absentWorkers") or []
    if absent:
        lines.append(f"\n### Nepřítomní ({len(absent)})")
        for w in absent[:10]:
            lines.append(f"- Worker `{w['workerId']}`")
        if len(absent) > 10:
            lines.append(f"_… a dalších {len(absent) - 10}_")

    return "\n".join(lines)


@mcp.tool()
def get_oee(
    work_center_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> str:
    """
    Vrátí OEE metriky (Overall Equipment Effectiveness).

    Args:
        work_center_id: UUID pracoviště pro trend (povinné pro trend,
                        volitelné pro aktuální snapshot).
        from_date:      Začátek období YYYY-MM-DD (výchozí: posledních 7 dní).
        to_date:        Konec období YYYY-MM-DD (výchozí: dnes).

    Bez work_center_id vrátí aktuální snapshot všech pracovišť.
    S work_center_id vrátí trend za zvolené období.
    """
    today = date.today().isoformat()
    week_ago = (date.today() - timedelta(days=7)).isoformat()

    try:
        if work_center_id:
            # Trend pro konkrétní pracoviště
            data = client().get(
                "/api/insight/oee-trend",
                from_=from_date or week_ago,
                to=to_date or today,
                workCenterId=work_center_id,
            )
            items = data.get("items") or data if isinstance(data, list) else []
            if not items:
                return f"OEE trend pro pracoviště {work_center_id} nenalezen."

            lines = [f"## OEE trend — pracoviště {work_center_id}\n",
                     f"| Datum | OEE | Dostupnost | Výkon | Kvalita |",
                     f"|-------|-----|-----------|-------|---------|"]
            for row in items:
                d = (row.get("date") or "")[:10]
                oee = row.get("oee", 0) * 100
                avail = row.get("availability", 0) * 100
                perf = row.get("performance", 0) * 100
                qual = row.get("quality", 0) * 100
                lines.append(f"| {d} | {oee:.1f} % | {avail:.1f} % | {perf:.1f} % | {qual:.1f} % |")
            return "\n".join(lines)

        else:
            # Aktuální snapshot všech pracovišť
            data = client().get("/api/insight/oee-current")
            items = data.get("items") or data if isinstance(data, list) else []
            if not items:
                return "OEE data nejsou k dispozici."

            lines = [f"## OEE snapshot — aktuální stav\n",
                     f"| Pracoviště | OEE | Dostupnost | Výkon | Kvalita | Stav |",
                     f"|-----------|-----|-----------|-------|---------|------|"]
            for snap in items:
                oee = snap.get("oee", 0) * 100
                avail = snap.get("availability", 0) * 100
                perf = snap.get("performance", 0) * 100
                qual = snap.get("quality", 0) * 100
                name = snap.get("workCenterName", snap.get("workCenterId", "?"))
                status = snap.get("currentStatus", "—")
                lines.append(
                    f"| {name} | {oee:.1f} % | {avail:.1f} % | {perf:.1f} % | {qual:.1f} % | {status} |"
                )
            return "\n".join(lines)

    except Exception as e:
        return _fmt_error(e)


@mcp.tool()
def get_operation_queue(
    work_center_id: Optional[str] = None,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    limit: int = 30,
) -> str:
    """
    Vrátí frontu (naplánované operace) z plánovací tabule.

    Args:
        work_center_id: UUID pracoviště (volitelné — bez filtru vrátí vše).
        from_date:      Začátek období YYYY-MM-DD (výchozí: dnes).
        to_date:        Konec období YYYY-MM-DD (výchozí: dnes + 7 dní).
        limit:          Max počet operací (výchozí 30).
    """
    today = date.today().isoformat()
    next_week = (date.today() + timedelta(days=7)).isoformat()

    try:
        data = client().get(
            "/api/scheduling/board",
            start=from_date or today,
            end=to_date or next_week,
        )
    except Exception as e:
        return _fmt_error(e)

    # Board vrátí strukturu s pracovišti a operacemi
    work_centers = data.get("workCenters") or []
    if not work_centers:
        return "Plánovací tabule je prázdná nebo data nejsou dostupná."

    lines = [f"## Fronta operací ({from_date or today} → {to_date or next_week})\n"]
    total_shown = 0

    for wc in work_centers:
        wc_name = wc.get("name", wc.get("id", "?"))
        if work_center_id and wc.get("id") != work_center_id:
            continue

        operations = wc.get("operations") or []
        if not operations:
            continue

        lines.append(f"### {wc_name}")
        for op in operations[:limit - total_shown]:
            order_num = op.get("orderNumber", "?")
            start = (op.get("plannedStart") or "")[:16].replace("T", " ")
            end = (op.get("plannedEnd") or "")[:16].replace("T", " ")
            status = op.get("status", "?")
            qty = op.get("quantityPlanned", "?")
            lines.append(
                f"- `{order_num}` — {op.get('operationName', '')}  "
                f"`{status}`  qty: {qty}  |  {start} → {end}"
            )
            total_shown += 1
            if total_shown >= limit:
                break

        if total_shown >= limit:
            lines.append(f"\n_Zobrazeno max {limit} operací._")
            break

    if total_shown == 0:
        return (
            "Žádné operace v daném období."
            + (f" (pracoviště {work_center_id})" if work_center_id else "")
        )

    return "\n".join(lines)


@mcp.tool()
def get_production_summary(
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
) -> str:
    """
    Vrátí kompletní výrobní přehled za období (zakázky, OEE, prostoje, zmetky).

    Args:
        from_date: Začátek období YYYY-MM-DD (výchozí: posledních 7 dní).
        to_date:   Konec období YYYY-MM-DD (výchozí: dnes).
    """
    today = date.today().isoformat()
    week_ago = (date.today() - timedelta(days=7)).isoformat()
    f = from_date or week_ago
    t = to_date or today

    try:
        data = client().get("/api/insight/production-summary", from_=f, to=t)
    except Exception as e:
        return _fmt_error(e)

    prod = data.get("production") or {}
    orders = data.get("orders") or {}
    downtime = data.get("downtime") or {}

    lines = [
        f"## Výrobní přehled  {f} → {t}\n",
        f"### Produkce",
        f"| Metrika | Hodnota |",
        f"|---------|---------|",
        f"| OEE | {data.get('oee', 0) * 100:.1f} % |",
        f"| Vyrobeno | {prod.get('totalGoodQuantity', '—')} ks |",
        f"| Zmetky | {prod.get('totalScrapQuantity', '—')} ks |",
        f"| Scrap rate | {prod.get('scrapRate', 0) * 100:.1f} % |",
        f"",
        f"### Zakázky",
        f"| Stav | Počet |",
        f"|------|-------|",
        f"| Dokončeno | {orders.get('completed', '—')} |",
        f"| V průběhu | {orders.get('inProgress', '—')} |",
        f"| Zpožděno  | {orders.get('delayed', '—')} |",
        f"",
        f"### Prostoje",
        f"| Metrika | Hodnota |",
        f"|---------|---------|",
        f"| Celkový čas prostojů | {downtime.get('totalMinutes', 0):.0f} min |",
        f"| Počet událostí | {downtime.get('count', '—')} |",
    ]

    return "\n".join(lines)


@mcp.tool()
def check_api_connection() -> str:
    """
    Ověří připojení k FlexGrid API a vrátí informace o přihlášeném uživateli.
    Použij pro diagnostiku při problémech s připojením.
    """
    try:
        user = client().get("/api/auth/me")
        return (
            f"✅ Připojení OK\n\n"
            f"- API: {API_URL}\n"
            f"- Uživatel: {user.get('fullName') or user.get('email')}\n"
            f"- Role: {', '.join(user.get('roles') or [])}\n"
        )
    except Exception as e:
        return (
            f"❌ Chyba připojení k {API_URL}\n\n"
            f"{_fmt_error(e)}\n\n"
            f"Zkontroluj FLEXGRID_API_URL, FLEXGRID_EMAIL, FLEXGRID_PASSWORD."
        )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if not API_URL or API_URL == "http://localhost:5000":
        log.warning(
            "FLEXGRID_API_URL není nastaveno — používám výchozí %s", API_URL
        )
    mcp.run()
