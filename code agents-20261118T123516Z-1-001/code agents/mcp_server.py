"""Petit serveur MCP (transport stdio) utilisé par agent_08_mcp.py.

Lancé automatiquement par l'agent en sous-processus : `python src/mcp_server.py`.
"""

from datetime import date

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("calendar")


@mcp.tool()
def get_today() -> str:
    """Retourne la date du jour au format ISO (YYYY-MM-DD)."""
    return date.today().isoformat()


@mcp.tool()
def days_between(start: str, end: str) -> int:
    """Nombre de jours entre deux dates ISO (YYYY-MM-DD), end - start."""
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


@mcp.tool()
def french_holidays(year: int) -> dict[str, str]:
    """Jours fériés fixes en France pour une année donnée (nom -> date ISO)."""
    return {
        "Jour de l'an": f"{year}-01-01",
        "Fête du Travail": f"{year}-05-01",
        "Victoire 1945": f"{year}-05-08",
        "Fête nationale": f"{year}-07-14",
        "Assomption": f"{year}-08-15",
        "Toussaint": f"{year}-11-01",
        "Armistice": f"{year}-11-11",
        "Noël": f"{year}-12-25",
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
