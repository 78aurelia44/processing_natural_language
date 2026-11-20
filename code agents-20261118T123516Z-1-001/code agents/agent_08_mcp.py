"""08. Serveur MCP : les outils de l'agent viennent d'un serveur MCP externe.

Le serveur (src/mcp_server.py) est lancé en sous-processus via stdio ; l'agent
découvre ses outils (get_today, days_between, french_holidays) automatiquement
grâce à `MCPServerStdio` passé dans `mcp_servers`.
"""

import sys

from gwenflow import Agent, ChatOpenAI
from gwenflow.tools.mcp import MCPServerStdio

from settings import API_KEY, ENDPOINT, MCP_SERVER_PATH, MODEL


INSTRUCTIONS = [
    "Tu es un assistant qui répond en français, de façon concise.",
    "Utilise tes outils pour les dates et les calculs, ne devine jamais.",
]
QUESTION = "Quel est le prochain jour férié en France et dans combien de jours ?"


agent = Agent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
    mcp_servers=[MCPServerStdio({"command": sys.executable, "args": [str(MCP_SERVER_PATH)]})],
)


if __name__ == "__main__":
    response = agent.run(QUESTION)
    print(response.content)
    print(f"({response.usage.tool_calls} appels d'outils)")
