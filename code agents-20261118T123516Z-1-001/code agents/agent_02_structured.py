"""02. Sortie structurée : l'agent renvoie un objet Pydantic validé.

- pydantic-ai : `output_type=City`, résultat dans `result.output`
- gwenflow    : `response_model=City`, résultat dans `response.parsed`
"""

from pydantic import BaseModel
from pydantic_ai import Agent as PydanticAgent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from gwenflow import Agent as GwenflowAgent, ChatOpenAI

from settings import API_KEY, ENDPOINT, MODEL


INSTRUCTIONS = "Tu es un assistant de géographie qui répond en français."
QUESTION = "Donne-moi la fiche de la ville de Rennes."


class City(BaseModel):
    name: str
    country: str
    region: str
    population: int
    fun_fact: str


# --- pydantic-ai --------------------------------------------------------------

pydantic_agent = PydanticAgent(
    model=OpenAIChatModel(MODEL, provider=OpenAIProvider(base_url=ENDPOINT, api_key=API_KEY)),
    instructions=INSTRUCTIONS,
    output_type=City,
)


# --- gwenflow -----------------------------------------------------------------

gwenflow_agent = GwenflowAgent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
    response_model=City,
)


if __name__ == "__main__":
    print("=== pydantic-ai ===")
    city: City = pydantic_agent.run_sync(QUESTION).output
    print(city.model_dump_json(indent=2))

    print("\n=== gwenflow ===")
    city: City = gwenflow_agent.run(QUESTION).parsed
    print(city.model_dump_json(indent=2))
