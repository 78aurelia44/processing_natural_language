# %%
import json 
import os #pour lire la clé
from dotenv import load_dotenv #pour lire le fichier .env
from openai import OpenAI #pour parler au modèle
import pandas as pd 

ENDPOINT = "https://api.scaleway.ai/dfe755c9-9fae-499b-9f6d-a0aad522acd7/v1" #adresse du serveur
MODEL = "deepseek-v4-flash-0731" #nom du modèle

 
load_dotenv(override=True) # charge les variables du fichier .env 


client = OpenAI(base_url=ENDPOINT, api_key=os.environ["GWENLAKE_API_KEY"]) #on crée l'objet client qui sait où envoyer les demandes et avec quelle clé

response = client.chat.completions.create( #on envoie une conversation de deux messages
    model=MODEL,
    messages=[#system donne la consigne permanente ""/ user pose la question ""
         {"role": "system", "content": "A chaque fois que tu réponds, tu donnes une analogie avec un personnage de Disney."},
         {"role": "user", "content": "hello, tu peux me dire un truc sur toi?"},
         ],
)

if response.choices and response.choices[0].message.content: #le serveur renvoie une liste de choices qui ne contient qu'un seul élément par defaut: choise0 est cette réponse unique
     print(response.choices[0].message.content) #affiche la réponse unique

exit(1) #arrete tout

# %% 
#plus d'infos, réponse en JSON
response = client.chat.completions.create(
    model=MODEL,
    messages=[
        {
            "role": "system",
             "content": "Tu réponds uniquement en JSON valide, avec les clés "
                        '"société" (string) et "language" (string).',
         },
         {"role": "user", "content": "Cherche dans ce texte s'il y a une société: Accentue vient d'annoncer des profits records."},
     ],
     max_tokens=32768,
     temperature=0, #temperature la plus basse possible pour que réponse soit le plus similaire possible (si 1 c'est haut)
     stream=False,
     response_format={"type": "json_object"}, #pour etre sur que ce sera un json
 )

if response.choices and response.choices[0].message.content:
     data = json.loads(response.choices[0].message.content)
     print(data)
     print(json.dumps(data, indent=2, ensure_ascii=False))

# %% 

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

# %%
