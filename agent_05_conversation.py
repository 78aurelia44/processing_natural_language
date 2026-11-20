"""05. Conversation : l'agent se souvient des tours précédents.

L'agent gwenflow garde son historique entre deux `run()` (ChatMemoryBuffer) :
il suffit d'enchaîner les appels sur la même instance.
"""

from gwenflow import Agent, ChatOpenAI

from settings import API_KEY, ENDPOINT, MODEL


INSTRUCTIONS = "Tu es un assistant qui répond en français, en une phrase."
TURNS = [
    "Je m'appelle Sylvain et j'habite à Rennes.",
    "Quel temps fait-il en général dans ma ville ?",
    "Rappelle-moi comment je m'appelle.",
]


agent = Agent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
)


if __name__ == "__main__":
    for turn in TURNS:
        response = agent.run(turn)
        print(f"> {turn}\n{response.content}\n")
