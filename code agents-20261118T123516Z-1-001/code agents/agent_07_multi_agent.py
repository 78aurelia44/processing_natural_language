"""07. Multi-agents : un orchestrateur délègue à deux spécialistes.

Avec `team=[...]`, chaque membre devient un outil `ask_<name>` de l'orchestrateur,
qui l'appelle avec une sous-question et récupère sa réponse.
"""

from gwenflow import Agent, ChatOpenAI, Tool

from settings import API_KEY, ENDPOINT, MODEL


QUESTION = "Prépare-moi un briefing d'une phrase sur Brest : météo et population."

ORCHESTRATOR_INSTRUCTIONS = [
    "Tu diriges une équipe d'agents spécialistes.",
    "Délègue chaque sous-question au bon spécialiste, puis rédige la réponse finale en français.",
]


def get_weather(city: str) -> str:
    """Retourne la météo actuelle d'une ville."""
    return f"Pluie fine et 14°C à {city}"


def get_population(city: str) -> str:
    """Retourne la population d'une ville."""
    return {"Brest": "140 000 habitants", "Rennes": "225 000 habitants"}.get(city, "inconnue")


def llm():
    return ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY)


weather_agent = Agent(
    name="weather_agent",
    description="Connaît la météo actuelle de n'importe quelle ville.",
    instructions="Tu es météorologue. Utilise ton outil et réponds en une phrase.",
    llm=llm(),
    tools=[Tool(get_weather)],
)

demographics_agent = Agent(
    name="demographics_agent",
    description="Connaît la population des villes.",
    instructions="Tu es démographe. Utilise ton outil et réponds en une phrase.",
    llm=llm(),
    tools=[Tool(get_population)],
)

orchestrator = Agent(
    name="orchestrator",
    instructions=ORCHESTRATOR_INSTRUCTIONS,
    llm=llm(),
    team=[weather_agent, demographics_agent],
)


if __name__ == "__main__":
    response = orchestrator.run(QUESTION)
    print(response.content)
