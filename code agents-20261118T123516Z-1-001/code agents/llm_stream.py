"""Streaming : la réponse arrive morceau par morceau, au lieu d'un bloc.

Sans stream, `client.chat.completions.create(...)` bloque jusqu'à ce que le
modèle ait fini, puis renvoie toute la réponse d'un coup.

Avec `stream=True`, l'appel renvoie tout de suite un itérateur : le serveur
envoie des "chunks" (Server-Sent Events) au fur et à mesure que le modèle
génère des tokens. Chaque chunk ne contient qu'un petit bout de texte, dans
`chunk.choices[0].delta.content`. On les affiche dès réception, et on les
concatène pour reconstituer la réponse complète à la fin.
"""

import os
import time

from dotenv import load_dotenv
from openai import OpenAI


ENDPOINT = "https://api.scaleway.ai/dfe755c9-9fae-499b-9f6d-a0aad522acd7/v1"
MODEL = "deepseek-v4-flash-0731"

QUESTION = "Raconte-moi la légende de la ville d'Ys en cinq phrases."


load_dotenv(override=True)  # charge les variables du fichier .env

client = OpenAI(base_url=ENDPOINT, api_key=os.environ["GWENLAKE_API_KEY"])


# 1. Sans stream : on attend toute la réponse avant d'afficher quoi que ce soit.
print("=== Sans stream ===")
t0 = time.perf_counter()
response = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": QUESTION}],
)
print(f"(premier affichage après {time.perf_counter() - t0:.1f}s)")
print(response.choices[0].message.content)
print()


# 2. Avec stream : chaque chunk est affiché dès qu'il arrive.
print("=== Avec stream ===")
t0 = time.perf_counter()
stream = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": QUESTION}],
    stream=True,
)

chunks = []       # on garde les morceaux pour reconstituer le texte complet
first = True
for chunk in stream:
    # certains chunks n'ont pas de choices (ex : le dernier avec les stats d'usage)
    if not chunk.choices:
        continue
    delta = chunk.choices[0].delta.content
    if not delta:  # chunk sans texte (ex : rôle seul, fin de génération)
        continue
    if first:
        print(f"(premier chunk après {time.perf_counter() - t0:.1f}s)")
        first = False
    print(delta, end="", flush=True)  # flush : afficher sans attendre le "\n"
    chunks.append(delta)
print()

full_text = "".join(chunks)
print()
print(f"{len(chunks)} chunks reçus, {len(full_text)} caractères au total.")
