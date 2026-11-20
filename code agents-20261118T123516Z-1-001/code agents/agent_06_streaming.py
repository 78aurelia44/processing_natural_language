"""06. Streaming : la réponse s'affiche au fur et à mesure.

`async for event in agent.arun_stream(...)` : les morceaux de texte sont des
`AgentEventContent`. Le flux contient aussi les événements de raisonnement,
d'outils, et la réponse finale complète, qu'on ignore ici.
"""

import asyncio

from gwenflow import Agent, ChatOpenAI
from gwenflow.types import AgentEventContent

from settings import API_KEY, ENDPOINT, MODEL


INSTRUCTIONS = "Tu es un conteur breton. Tu réponds en français."
QUESTION = "Raconte-moi la légende de la ville d'Ys en cinq phrases."


agent = Agent(
    llm=ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY),
    instructions=INSTRUCTIONS,
)


async def main():
    async for event in agent.arun_stream(QUESTION):
        if isinstance(event, AgentEventContent):
            print(event.content, end="", flush=True)
    print()


if __name__ == "__main__":
    asyncio.run(main())
