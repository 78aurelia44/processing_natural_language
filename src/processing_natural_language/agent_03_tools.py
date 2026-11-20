"""03. Outils : l'agent appelle des fonctions Python pour répondre.

Une fonction avec docstring et annotations de types devient un outil
en l'enveloppant dans `Tool(fn)`. L'agent décide seul quand l'appeler.
"""

from datetime import date

from gwenflow import Agent, ChatOpenAI, Tool

from settings import API_KEY, ENDPOINT, MODEL


INSTRUCTIONS = [
    "Tu es un assistant qui répond en français, de façon concise.",
    "Utilise tes outils plutôt que de deviner les dates ou les calculs.",
]
QUESTION = "Combien de jours reste-t-il avant Noël ?"


def get_today() -> str:
    """Retourne la date du jour au format ISO (YYYY-MM-DD)."""
    return date.today().isoformat()


def days_between(start: str, end: str) -> int:
    """Nombre de jours entre deux dates ISO (YYYY-MM-DD), end - start."""
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


agent = Agent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
    tools=[Tool(get_today), Tool(days_between)],
)


if __name__ == "__main__":
    response = agent.run(QUESTION)
    print(response.content)
    print(f"({response.usage.tool_calls} appels d'outils)")
