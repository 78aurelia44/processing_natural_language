"""04. Outils + sortie structurée : l'agent appelle un outil puis renvoie un objet Pydantic.

Attention avec gwenflow 1.2.4 : `response_model` envoie un `response_format` JSON
strict dès le premier appel, en même temps que les outils. DeepSeek (via Scaleway)
répond alors directement en JSON sans appeler l'outil et invente la date.
`tool_choice="required"` force un premier appel d'outil (gwenflow repasse ensuite
en "auto"). Le correctif de fond est dans patches/gwenflow-deferred-structured-output.patch.
"""

from datetime import date

from pydantic import BaseModel

from gwenflow import Agent, ChatOpenAI, Tool

from settings import API_KEY, ENDPOINT, MODEL


INSTRUCTIONS = [
    "Tu es un assistant qui répond en français, de façon concise.",
    "Utilise l'outil get_today si on te demande la date du jour.",
]
QUESTION = "Quel jour sommes-nous et combien de jours reste-t-il avant Noël ?"


class Answer(BaseModel):
    today: date
    days_until_christmas: int
    message: str


def get_today() -> str:
    """Retourne la date du jour au format ISO (YYYY-MM-DD)."""
    return date.today().isoformat()


agent = Agent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
    tools=[Tool(get_today)],
    response_model=Answer,
    tool_choice="required",  # voir la docstring du module
)


if __name__ == "__main__":
    answer: Answer = agent.run(QUESTION).parsed
    print(answer.model_dump_json(indent=2))
