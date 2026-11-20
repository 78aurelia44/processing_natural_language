import json
import os
from dotenv import load_dotenv
from openai import OpenAI
import pandas as pd

ENDPOINT = "https://api.scaleway.ai/dfe755c9-9fae-499b-9f6d-a0aad522acd7/v1"
MODEL = "deepseek-v4-flash-0731"


load_dotenv(override=True) # charge les variables du fichier .env


client = OpenAI(base_url=ENDPOINT, api_key=os.environ["GWENLAKE_API_KEY"])

# response = client.chat.completions.create(
#     model=MODEL,
#     messages=[
#         {"role": "system", "content": "A chaque fois que tu réponds, tu donnes une analogie avec un personnage de Disney."},
#         {"role": "user", "content": "hello, tu peux me dire un truc sur toi?"},
#     ],
# )

# if response.choices and response.choices[0].message.content:
#     print(response.choices[0].message.content)

# exit(1)

# plus d'infos, réponse en JSON
# response = client.chat.completions.create(
#     model=MODEL,
#     messages=[
#         {
#             "role": "system",
#             "content": "Tu réponds uniquement en JSON valide, avec les clés "
#                        '"société" (string) et "language" (string).',
#         },
#         {"role": "user", "content": "Cherche dans ce texte s'il y a une société: Accentue vient d'annoncer des profits records."},
#     ],
#     max_tokens=32768,
#     temperature=1,
#     stream=False,
#     response_format={"type": "json_object"},
# )

# if response.choices and response.choices[0].message.content:
#     data = json.loads(response.choices[0].message.content)
#     print(data)
#     # print(json.dumps(data, indent=2, ensure_ascii=False))



textes = [
    "Accenture annonce des profits records",
    "Apple rencontre des difficultés.",
    "On pense que Mistral ne va plus publier de modèle",
]

data = []

for texte in textes:

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": "Tu réponds uniquement en JSON valide, avec les clés et avec un indicateur de sentiment lié au texte"
                        '"société" (string) et "language" (string) et sentiment (float).',
            },
            {"role": "user", "content": f"Cherche dans ce texte s'il y a une société: <texte>{texte}</texte>."},
        ],
        temperature=0,
        response_format={"type": "json_object"},
    )

    if response.choices and response.choices[0].message.content:
        x = json.loads(response.choices[0].message.content)
        data.append(x)

print(pd.DataFrame(data))
