# %% [markdown]
# # Deux agents pour étudier la jurisprudence de la CEDH sur les violences faites aux femmes
# *Construit sur les exemples du cours (`agent_01` à `agent_07`, bibliothèque **gwenflow**).*
# 
# | Agent | Rôle | Ses outils | Exemple du cours |
# |---|---|---|---|
# | **Agent 1 : le lecteur** | Cherche les arrêts **directement sur le site HUDOC**, les lit, remplit une **fiche** par arrêt | `chercher_arrets`, `lire_arret`, `enregistrer_fiche` | `agent_03_tools` |
# | **Agent 2 : l'analyste** | Exploite les fiches et rédige un **topo sur l'évolution de la jurisprudence** | `statistiques`, `lister_fiches`, `lire_fiche`, `chercher_passages` | `agent_03_tools` |
# | *(variante)* **Orchestrateur** | Dirige les deux agents comme une équipe | `ask_lecteur`, `ask_analyste` | `agent_07_multi_agent` |
# 
# ```
# site HUDOC ──► Agent 1 (lecteur) ──► base SQLite (textes + fiches) ──► Agent 2 (analyste) ──► topo.md
# ```
# 
# Comme dans le cours : une fonction Python avec une **docstring** et des **annotations de types** devient un outil grâce à `Tool(fonction)`. L'agent lit la docstring pour savoir **quand** et **comment** utiliser l'outil, et **décide seul** de l'appeler (diapo « Algorithme simplifié d'un agent »).

# %% [markdown]
# ## 0. Réglages
# On réutilise `settings.py` du cours (adresse du serveur, modèle, clé). Si le notebook n'est pas dans le même dossier que `settings.py`, indiquer le dossier dans `DOSSIER_SETTINGS`.

# %%
import os, re, sys, json, time, html, sqlite3, functools
from pathlib import Path
from datetime import datetime

import requests
import pandas as pd
from gwenflow import Agent, ChatOpenAI, Tool

DOSSIER_SETTINGS = "src"                     # dossier qui contient settings.py (comme dans le cours)
sys.path.append(DOSSIER_SETTINGS)
try:
    from settings import API_KEY, ENDPOINT, MODEL
except ImportError:                          # secours : mêmes valeurs que settings.py
    from dotenv import load_dotenv
    load_dotenv(override=True)
    ENDPOINT = "https://api.scaleway.ai/dfe755c9-9fae-499b-9f6d-a0aad522acd7/v1"
    MODEL = "deepseek-v4-flash-0731"
    API_KEY = os.environ["GWENLAKE_API_KEY"]

def llm():
    # comme dans agent_07_multi_agent.py : un LLM par agent
    return ChatOpenAI(model=MODEL, base_url=ENDPOINT, api_key=API_KEY)

DOSSIER = Path("projet_cedh")
DOSSIER.mkdir(exist_ok=True)
BASE = DOSSIER / "cedh.sqlite"               # la même base que le premier notebook (nouvelles tables)

with sqlite3.connect(BASE) as con:
    con.execute('''CREATE TABLE IF NOT EXISTS arrets_lus (
        itemid TEXT PRIMARY KEY, docname TEXT, annee INTEGER, etat TEXT, articles TEXT,
        violation TEXT, importance TEXT, texte TEXT, date_lecture TEXT)''')
    con.execute('''CREATE TABLE IF NOT EXISTS fiches_femmes (
        itemid TEXT PRIMARY KEY, docname TEXT, annee INTEGER, etat TEXT,
        type_violence TEXT, auteur TEXT, passivite_autorites INTEGER, stereotypes INTEGER,
        discrimination_reconnue INTEGER, sources_externes TEXT, principe_cle TEXT,
        resume TEXT, date_fiche TEXT)''')
    con.execute('''CREATE TABLE IF NOT EXISTS journal (
        horodatage TEXT, agent TEXT, outil TEXT, arguments TEXT, resultat TEXT)''')
print("Base prête :", BASE, "| modèle :", MODEL)

# %% [markdown]
# ## 1. Deux garde-fous communs
# gwenflow gère lui-même la boucle « LLM → outil → résultat → LLM ». On ajoute autour des outils :
# - un **journal** : chaque appel d'outil est enregistré (traçabilité, diapo « Garde-fous ») ;
# - un **budget** : au-delà d'un nombre d'appels, l'outil répond « budget épuisé, conclus » ; c'est notre version du « Max turns » de l'algorithme du cours.
# 
# `functools.wraps` garde le nom, la docstring et les annotations de la fonction : `Tool(...)` voit donc exactement le même outil.

# %%
AGENT_COURANT = {"nom": "?"}
BUDGET = {"appels": 0, "max": 40}

def outil_surveille(fonction):
    @functools.wraps(fonction)
    def enveloppe(*args, **kwargs):
        BUDGET["appels"] += 1
        if BUDGET["appels"] > BUDGET["max"]:
            resultat = "BUDGET ÉPUISÉ : n'appelle plus d'outil, donne ta réponse finale maintenant."
        else:
            try:
                resultat = fonction(*args, **kwargs)
            except Exception as e:
                resultat = json.dumps({"erreur": str(e)}, ensure_ascii=False)   # le LLM peut corriger
        print(f"  [{AGENT_COURANT['nom']}] {fonction.__name__}({json.dumps(kwargs, ensure_ascii=False)[:120]})")
        with sqlite3.connect(BASE) as con:
            con.execute("INSERT INTO journal VALUES (?,?,?,?,?)",
                        (datetime.now().isoformat(timespec="seconds"), AGENT_COURANT["nom"],
                         fonction.__name__, json.dumps(kwargs, ensure_ascii=False), str(resultat)[:500]))
        return resultat
    return enveloppe

def lancer(agent, nom, question, max_appels=40):
    # Lance un agent avec un budget d'appels d'outils, et affiche le nombre d'appels réalisés
    AGENT_COURANT["nom"], BUDGET["appels"], BUDGET["max"] = nom, 0, max_appels
    reponse = agent.run(question)
    print(f"({reponse.usage.tool_calls} appels d'outils)")
    return reponse.content

# %% [markdown]
# ## 2. Agent 1 : le lecteur
# ### 2.a Ses outils (des fonctions Python avec docstring et types, comme `get_today` dans `agent_03_tools.py`)
# - `chercher_arrets` interroge le **moteur de recherche du site HUDOC** ;
# - `lire_arret` télécharge l'arrêt **sur le site** et renvoie une partie (par défaut l'« Appréciation de la Cour ») ; le texte est gardé en base ;
# - `enregistrer_fiche` range la fiche remplie par l'agent.
# 
# Les outils renvoient du texte JSON : c'est ce que le LLM lit.

# %%
HUDOC_RECHERCHE = "https://hudoc.echr.coe.int/app/query/results"
HUDOC_TEXTE = "https://hudoc.echr.coe.int/app/conversion/docx/html/body"
CHAMPS = "itemid,docname,kpdate,respondent,violation,importance,article,doctypebranch"
TAILLE_EXTRAIT = 8000      # caractères renvoyés au LLM à chaque lecture
META = {}                  # informations des arrêts trouvés (nom, année, État...)

def _hudoc(query, longueur):
    params = {"query": query, "select": CHAMPS, "sort": "kpdate Descending", "start": 0, "length": longueur}
    r = requests.get(HUDOC_RECHERCHE, params=params, timeout=60)
    r.raise_for_status()
    return r.json()

def _deja_fiches():
    with sqlite3.connect(BASE) as con:
        return {x[0] for x in con.execute("SELECT itemid FROM fiches_femmes")}

def _html_en_texte(page):
    page = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", page)
    page = html.unescape(re.sub(r"<[^>]+>", " ", page))
    page = re.sub(r"[ \t\xa0]+", " ", page)
    return re.sub(r"\n\s*\n+", "\n\n", page).strip()

def _texte_arret(itemid):
    with sqlite3.connect(BASE) as con:
        ligne = con.execute("SELECT texte FROM arrets_lus WHERE itemid=?", (itemid,)).fetchone()
    if ligne:
        return ligne[0]
    r = requests.get(HUDOC_TEXTE, params={"library": "ECHR", "id": itemid}, timeout=60)
    r.raise_for_status()
    texte = _html_en_texte(r.text)
    m = META.get(itemid, {})
    with sqlite3.connect(BASE) as con:
        con.execute("INSERT OR REPLACE INTO arrets_lus VALUES (?,?,?,?,?,?,?,?,?)",
                    (itemid, m.get("docname"), m.get("annee"), m.get("etat"), m.get("articles"),
                     m.get("violation"), m.get("importance"), texte, datetime.now().isoformat(timespec="seconds")))
    time.sleep(1)                                        # politesse envers le site
    return texte

def _partie(texte, partie):
    m_fait = re.search(r"\n\s*EN FAIT\s*\n", texte)
    m_droit = re.search(r"\n\s*EN DROIT\s*\n", texte)
    m_motifs = re.search(r"\n\s*PAR CES MOTIFS", texte)
    fin = m_motifs.start() if m_motifs else len(texte)
    if partie == "faits":
        return texte[(m_fait.end() if m_fait else 0):(m_droit.start() if m_droit else fin)]
    if partie == "droit":
        return texte[(m_droit.end() if m_droit else 0):fin]
    if partie == "dispositif":
        return texte[fin:fin + 6000]
    if partie == "appreciation":
        morceaux = [texte[m.end():m.end() + 6000]
                    for m in re.finditer(r"appréciation de la cour", texte, flags=re.IGNORECASE)]
        return "\n[...]\n".join(morceaux) if morceaux else _partie(texte, "droit")
    return texte


@outil_surveille
def chercher_arrets(mots_cles: str, annee_debut: int = 2000, annee_fin: int = 2025, max_resultats: int = 10) -> str:
    '''Cherche sur le site HUDOC des arrêts de la CEDH rédigés en français.

    Args:
        mots_cles: expressions à chercher, séparées par ';' (ex. 'violence domestique; violences conjugales').
        annee_debut: première année à inclure.
        annee_fin: dernière année à inclure.
        max_resultats: nombre maximal d'arrêts renvoyés (10 par défaut).

    Renvoie pour chaque arrêt : itemid, nom, année, État, articles violés, et deja_fiche (True si déjà fiché).
    '''
    termes = [t.strip() for t in mots_cles.split(";") if t.strip()]
    texte = " OR ".join(f'"{t}"' for t in termes)
    base_q = f'contentsitename:ECHR AND (doctype=HFJUD) AND (languageisocode="FRE") AND ({texte})'
    dates = (f' AND (kpdate>="{annee_debut}-01-01T00:00:00.0Z" AND '
             f'kpdate<="{annee_fin}-12-31T23:59:59.0Z")')
    try:
        data = _hudoc(base_q + dates, max_resultats * 4)
    except Exception:
        data = {}
    if not data.get("results"):                          # si le filtre de dates est refusé : sans dates
        data = _hudoc(base_q, 500)
    fiches = _deja_fiches()
    arrets = []
    for res in data.get("results", []):
        c = res.get("columns", {})
        annee = int(str(c.get("kpdate") or "0000")[:4])
        if not (annee_debut <= annee <= annee_fin):      # filtre de dates de sécurité, en Python
            continue
        META[c["itemid"]] = {"docname": c.get("docname"), "annee": annee, "etat": c.get("respondent"),
                             "articles": c.get("article"), "violation": c.get("violation"),
                             "importance": c.get("importance")}
        arrets.append({"itemid": c["itemid"], "nom": c.get("docname"), "annee": annee,
                       "etat": c.get("respondent"), "violation": c.get("violation"),
                       "deja_fiche": c["itemid"] in fiches})
    arrets.sort(key=lambda a: a["deja_fiche"])           # les arrêts pas encore fichés d'abord
    return json.dumps({"nombre_trouves": len(arrets), "arrets": arrets[:max_resultats]}, ensure_ascii=False)


@outil_surveille
def lire_arret(itemid: str, partie: str = "appreciation", debut: int = 0) -> str:
    '''Lit un arrêt sur le site HUDOC et renvoie un extrait de 8000 caractères.

    Args:
        itemid: identifiant de l'arrêt (ex. '001-92945'), donné par chercher_arrets.
        partie: 'appreciation' (avis de la Cour, à lire en premier), 'faits', 'droit', 'dispositif' ou 'tout'.
        debut: position de départ dans la partie, pour lire la suite si 'suite' n'est pas vide.
    '''
    texte = _partie(_texte_arret(itemid), partie)
    fin = debut + TAILLE_EXTRAIT
    return json.dumps({"itemid": itemid, "nom": META.get(itemid, {}).get("docname"), "partie": partie,
                       "longueur_partie": len(texte), "extrait": texte[debut:fin],
                       "suite": fin if fin < len(texte) else None}, ensure_ascii=False)


@outil_surveille
def enregistrer_fiche(itemid: str, type_violence: str, auteur: str, passivite_autorites: bool,
                      stereotypes: bool, discrimination_reconnue: bool, sources_externes: str,
                      principe_cle: str, resume: str) -> str:
    '''Enregistre la fiche d'analyse d'un arrêt lu (uniquement avec des informations lues dans l'arrêt).

    Args:
        itemid: identifiant de l'arrêt.
        type_violence: 'violence domestique', 'viol ou violence sexuelle', 'harcèlement',
            'pratique traditionnelle' (excision, mariage forcé, crime d'honneur), 'traite' ou 'autre'.
        auteur: 'conjoint ou ex-conjoint', 'famille', "agent de l'État", 'tiers' ou 'inconnu'.
        passivite_autorites: True si la Cour reproche aux autorités leur passivité ou une enquête insuffisante.
        stereotypes: True si la Cour parle de stéréotypes ou de préjugés sexistes.
        discrimination_reconnue: True si la Cour conclut à une discrimination fondée sur le sexe (article 14).
        sources_externes: textes ou organismes cités autres que la Convention, séparés par ';'
            (ex. "Convention d'Istanbul; CEDAW"), ou chaîne vide.
        principe_cle: la règle de droit posée par la Cour, en une phrase.
        resume: résumé de l'affaire en 2 ou 3 phrases.
    '''
    m = META.get(itemid)
    if m is None:
        with sqlite3.connect(BASE) as con:
            l = con.execute("SELECT docname, annee, etat FROM arrets_lus WHERE itemid=?", (itemid,)).fetchone()
        if l is None:
            return json.dumps({"erreur": "itemid inconnu : cherche et lis l'arrêt avant de le ficher"})
        m = {"docname": l[0], "annee": l[1], "etat": l[2]}
    sources = [s.strip() for s in str(sources_externes).split(";") if s.strip()]
    with sqlite3.connect(BASE) as con:
        con.execute("INSERT OR REPLACE INTO fiches_femmes VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (itemid, m["docname"], m["annee"], m["etat"], type_violence, auteur,
                     int(bool(passivite_autorites)), int(bool(stereotypes)), int(bool(discrimination_reconnue)),
                     json.dumps(sources, ensure_ascii=False), principe_cle, resume,
                     datetime.now().isoformat(timespec="seconds")))
        n = con.execute("SELECT COUNT(*) FROM fiches_femmes").fetchone()[0]
    return json.dumps({"ok": True, "fiche_enregistree": m["docname"], "fiches_en_base": n}, ensure_ascii=False)

# %% [markdown]
# ### 2.b L'agent lecteur (même construction que `agent_03_tools.py`)
# `tool_choice="required"` oblige l'agent à commencer par un outil (au lieu de répondre de mémoire) ; gwenflow repasse ensuite en mode automatique (voir la docstring de `agent_04_tools_structured.py`).
# 
# **Un agent neuf par mission** : un agent gwenflow garde son historique entre deux `run()` (`agent_05_conversation.py`). Après plusieurs missions, cet historique deviendrait trop long. La base SQLite sert de mémoire à long terme : l'agent voit quels arrêts sont déjà fichés.

# %%
INSTRUCTIONS_LECTEUR = [
    "Tu es l'agent LECTEUR d'une équipe qui étudie la jurisprudence de la Cour européenne des droits "
    "de l'homme sur les violences faites aux femmes. Tu réponds en français.",
    "1. Cherche des arrêts avec chercher_arrets ; essaie plusieurs formulations si besoin.",
    "2. Pour chaque arrêt pas encore fiché, lis d'abord la partie 'appreciation' avec lire_arret ; "
    "si ce n'est pas assez clair, lis les 'faits'.",
    "3. Si l'arrêt concerne bien des violences subies par une femme, enregistre sa fiche avec "
    "enregistrer_fiche. Sinon, ne l'enregistre pas et passe au suivant.",
    "Remplis la fiche uniquement avec ce que tu as lu ; n'invente jamais.",
    "Quand tu as atteint le nombre de fiches demandé, termine par un bilan court : "
    "arrêts fichés, arrêts écartés et pourquoi.",
]

def creer_lecteur():
    return Agent(
        name="lecteur",
        description="Cherche et lit les arrêts de la CEDH sur le site HUDOC, et enregistre une fiche par arrêt.",
        llm=llm(),
        instructions=INSTRUCTIONS_LECTEUR,
        tools=[Tool(chercher_arrets), Tool(lire_arret), Tool(enregistrer_fiche)],
        tool_choice="required",
    )

# %% [markdown]
# ### 2.c Test : une mission de 2 arrêts
# On teste toujours **petit** avant de lancer en grand. Chaque appel d'outil s'affiche.

# %%
bilan = lancer(creer_lecteur(), "lecteur",
               "Fiche 2 arrêts rendus entre 2009 et 2013 sur les violences conjugales.", max_appels=12)
print("\n=== BILAN DE L'AGENT ===\n", bilan)

with sqlite3.connect(BASE) as con:
    display(pd.read_sql("SELECT docname, annee, type_violence, auteur, principe_cle FROM fiches_femmes", con))

# %% [markdown]
# ### 2.d Lancement complet : une mission par période
# 4 périodes × `N_PAR_MISSION` arrêts. Si une mission plante, relancer la cellule : les fiches déjà enregistrées sont gardées et l'agent passe aux arrêts non fichés.

# %%
N_PAR_MISSION = 8          # 4 missions x 8 = 32 fiches (augmenter si le temps le permet)

PERIODES = [(2000, 2008), (2009, 2013), (2014, 2019), (2020, 2025)]
THEME = ("des violences faites aux femmes (violences conjugales, viol, harcèlement sexuel, "
         "mutilations génitales, mariage forcé, crime d'honneur)")

bilans = {}
for (a, b) in PERIODES:
    print(f"\n######## Mission {a}-{b} ########")
    try:
        bilans[(a, b)] = lancer(creer_lecteur(), "lecteur",
                                f"Fiche {N_PAR_MISSION} arrêts rendus entre {a} et {b} portant sur {THEME}.",
                                max_appels=4 * N_PAR_MISSION + 6)
        print(bilans[(a, b)])
    except Exception as e:
        print("Mission interrompue :", e)

with sqlite3.connect(BASE) as con:
    fiches = pd.read_sql("SELECT * FROM fiches_femmes", con)
print(len(fiches), "fiches en base")
fiches["annee"].value_counts().sort_index()

# %% [markdown]
# ## 3. Agent 2 : l'analyste
# ### 3.a Ses outils
# Il ne va **pas** sur le site : il travaille sur ce que l'agent 1 a lu.
# - `statistiques` : les chiffres sont calculés **par Python, pas par le LLM** (comme `days_between` dans `agent_03_tools.py` : « utilise tes outils plutôt que de deviner les calculs ») ;
# - `lister_fiches`, `lire_fiche` : parcourir les fiches ;
# - `chercher_passages` : recherche **BM25** (cours 2) dans le texte intégral des arrêts lus, pour citer la Cour mot pour mot.

# %%
from rank_bm25 import BM25Okapi

BORNES = [1999, 2008, 2013, 2019, 2025]
NOMS_PERIODES = ["2000-2008", "2009-2013", "2014-2019", "2020-2025"]

def _fiches():
    with sqlite3.connect(BASE) as con:
        f = pd.read_sql("SELECT * FROM fiches_femmes", con)
    f["periode"] = pd.cut(f["annee"].astype(int), bins=BORNES, labels=NOMS_PERIODES).astype(str)
    return f

STOP = set("le la les de des du un une et en à au aux que qui dans par pour sur pas ne se ce cette il elle "
           "ils elles est sont a ont été être avec son sa ses leur leurs plus ou d l n s qu".split())
def _tok(t):
    return [m for m in re.findall(r"[a-zàâäçéèêëîïôöùûüÿœ]+", t.lower()) if m not in STOP and len(m) > 2]

def _index_paragraphes():
    with sqlite3.connect(BASE) as con:
        lus = pd.read_sql("SELECT a.itemid, a.docname, a.annee, a.texte FROM arrets_lus a "
                          "JOIN fiches_femmes f ON a.itemid = f.itemid", con)
    paras = []
    for r in lus.itertuples():
        for p in re.split(r"\n\s*(?=\d{1,3}\.\s)", r.texte or ""):
            p = " ".join(p.split())
            if 300 <= len(p) <= 4000:
                paras.append({"nom": r.docname, "annee": int(r.annee), "paragraphe": p})
    paras = pd.DataFrame(paras)
    return paras, BM25Okapi([_tok(p) for p in paras["paragraphe"]])


@outil_surveille
def statistiques(regrouper_par: str = "periode") -> str:
    '''Calcule des statistiques sur les fiches d'arrêts : nombre d'arrêts, % de passivité des autorités,
    % de stéréotypes, % de discrimination reconnue, types de violence, auteurs, sources les plus citées.

    Args:
        regrouper_par: 'periode', 'type_violence', 'auteur' ou 'etat'.
    '''
    f = _fiches()
    lignes = []
    for groupe, g in f.groupby(regrouper_par):
        sources = pd.Series([s for x in g["sources_externes"] for s in json.loads(x or "[]")], dtype=str)
        lignes.append({regrouper_par: groupe, "nombre_arrets": len(g),
                       "pct_passivite_autorites": round(100 * g["passivite_autorites"].mean()),
                       "pct_stereotypes": round(100 * g["stereotypes"].mean()),
                       "pct_discrimination_reconnue": round(100 * g["discrimination_reconnue"].mean()),
                       "types_violence": g["type_violence"].value_counts().to_dict(),
                       "auteurs": g["auteur"].value_counts().to_dict(),
                       "sources_les_plus_citees": sources.value_counts().head(5).to_dict()})
    return json.dumps({"total_fiches": len(f), "resultats": lignes}, ensure_ascii=False)


@outil_surveille
def lister_fiches(periode: str = "", type_violence: str = "", max_resultats: int = 15) -> str:
    '''Liste les fiches d'arrêts (itemid, nom, année, type de violence, principe clé), triées par année.

    Args:
        periode: '2000-2008', '2009-2013', '2014-2019', '2020-2025', ou vide pour toutes.
        type_violence: filtre facultatif (ex. 'violence domestique'), ou vide.
        max_resultats: nombre maximal de fiches renvoyées.
    '''
    f = _fiches()
    if periode:
        f = f[f["periode"] == periode]
    if type_violence:
        f = f[f["type_violence"] == type_violence]
    f = f.sort_values("annee").head(max_resultats)
    return json.dumps([{"itemid": r.itemid, "nom": r.docname, "annee": int(r.annee),
                        "type_violence": r.type_violence, "principe_cle": r.principe_cle}
                       for r in f.itertuples()], ensure_ascii=False)


@outil_surveille
def lire_fiche(itemid: str) -> str:
    '''Lit la fiche complète d'un arrêt (résumé, auteur, passivité, stéréotypes, discrimination, sources).

    Args:
        itemid: identifiant de l'arrêt, donné par lister_fiches.
    '''
    f = _fiches()
    l = f[f["itemid"] == itemid]
    if len(l) == 0:
        return json.dumps({"erreur": "fiche introuvable"})
    d = {k: (v.item() if hasattr(v, "item") else v) for k, v in l.iloc[0].to_dict().items()}
    d["sources_externes"] = json.loads(d["sources_externes"] or "[]")
    return json.dumps(d, ensure_ascii=False)


@outil_surveille
def chercher_passages(requete: str, max_resultats: int = 5) -> str:
    '''Cherche dans le texte intégral des arrêts lus les paragraphes les plus pertinents (recherche BM25).
    Utile pour citer mot pour mot le raisonnement de la Cour.

    Args:
        requete: ce que l'on cherche (ex. 'obligation positive de protéger la victime').
        max_resultats: nombre de paragraphes renvoyés.
    '''
    scores = BM25.get_scores(_tok(requete))
    top = scores.argsort()[::-1][:max_resultats]
    return json.dumps([{"nom": PARAS.loc[i, "nom"], "annee": int(PARAS.loc[i, "annee"]),
                        "paragraphe": PARAS.loc[i, "paragraphe"][:1200]} for i in top], ensure_ascii=False)

# %% [markdown]
# ### 3.b L'agent analyste

# %%
INSTRUCTIONS_ANALYSTE = [
    "Tu es l'agent ANALYSTE d'une équipe qui étudie la jurisprudence de la Cour européenne des droits "
    "de l'homme sur les violences faites aux femmes. Tu disposes de fiches d'arrêts remplies par un autre agent.",
    "1. Commence par statistiques (par période, puis par type de violence).",
    "2. Parcours les fiches de chaque période avec lister_fiches et lis celles des arrêts importants.",
    "3. Utilise chercher_passages pour retrouver les formulations exactes de la Cour sur les points clés "
    "(obligations positives, passivité des autorités, stéréotypes, discrimination, Convention d'Istanbul).",
    "4. Rédige ensuite le topo en français, en Markdown, avec ce plan : "
    "# Titre ; ## Introduction (question posée, corpus : nombre d'arrêts et période) ; "
    "## 1. Chronologie : les grandes étapes, période par période, avec les arrêts clés ; "
    "## 2. De l'application de la loi à la prise en compte de la société ? "
    "(stéréotypes, discrimination, sources internationales) ; ## Conclusion et limites.",
    "Règles strictes : tous les chiffres viennent de l'outil statistiques ; ne cite que des arrêts présents "
    "dans les fiches, sous la forme [NOM DE L'ARRÊT, année] ; une citation entre guillemets « » doit venir "
    "mot pour mot d'un passage renvoyé par chercher_passages ; si une information manque, dis-le.",
    "Longueur : 1000 à 1500 mots.",
]

PARAS, BM25 = _index_paragraphes()                     # index construit sur les arrêts fichés
print(len(PARAS), "paragraphes indexés")

analyste = Agent(
    name="analyste",
    description="Analyse les fiches d'arrêts et rédige un topo sur l'évolution de la jurisprudence.",
    llm=llm(),
    instructions=INSTRUCTIONS_ANALYSTE,
    tools=[Tool(statistiques), Tool(lister_fiches), Tool(lire_fiche), Tool(chercher_passages)],
    tool_choice="required",
)

topo = lancer(analyste, "analyste",
              "Rédige le topo sur l'évolution de la jurisprudence de la CEDH en matière de violences "
              "faites aux femmes, à partir des fiches disponibles.", max_appels=30)

(DOSSIER / "topo_jurisprudence_femmes.md").write_text(topo, encoding="utf-8")
from IPython.display import Markdown
display(Markdown(topo))

# %% [markdown]
# ## 4. Garde-fous : vérifier le travail des agents
# Un agent peut halluciner. On vérifie automatiquement :
# 1. que **les arrêts cités** dans le topo existent bien dans les fiches ;
# 2. que **les citations entre guillemets** se trouvent réellement dans le texte des arrêts.

# %%
def normaliser(t):
    return re.sub(r"\s+", " ", str(t).upper().replace("’", "'")).strip()

noms_connus = [normaliser(n) for n in _fiches()["docname"]]

cites = re.findall(r"\[([^\]\[]+?),\s*(\d{4})\]", topo)
controle = pd.DataFrame([{"arrêt cité": nom, "année": annee,
                          "présent dans les fiches": "oui" if any(normaliser(nom) in n or n in normaliser(nom)
                                                                  for n in noms_connus) else "NON"}
                         for nom, annee in sorted(set(cites))])
display(controle)

with sqlite3.connect(BASE) as con:
    tout = normaliser(" ".join(pd.read_sql("SELECT texte FROM arrets_lus", con)["texte"].fillna("")))
for c in [c for c in re.findall(r"«\s*([^»]+?)\s*»", topo) if len(c.split()) >= 6]:
    statut = "trouvée" if normaliser(c) in tout else "INTROUVABLE (à vérifier à la main)"
    print(f"- {statut} : « {c[:90]}… »")

# %%
# Le journal : tout ce que les agents ont fait (utile pour la présentation)
with sqlite3.connect(BASE) as con:
    journal = pd.read_sql("SELECT * FROM journal", con)
print(journal.groupby(["agent", "outil"]).size())
journal.tail(10)

# %% [markdown]
# ## 5. (Variante, facultative) Les deux agents en équipe, comme `agent_07_multi_agent.py`
# Avec `team=[...]`, chaque agent devient un outil `ask_<nom>` d'un **orchestrateur**, qui délègue lui-même. Ici l'orchestrateur peut, par exemple, constater qu'une période est peu fournie et demander au lecteur de lire d'autres arrêts avant de faire rédiger l'analyste.
# 
# > Plus « autonome », mais moins prévisible et plus coûteux que l'enchaînement des sections 2 et 3. À tester **après** que la version simple fonctionne.
# > Attention : l'index BM25 de l'analyste est construit à la section 3 ; si le lecteur ajoute des arrêts, relancer `PARAS, BM25 = _index_paragraphes()`.

# %%
orchestrateur = Agent(
    name="orchestrateur",
    instructions=[
        "Tu diriges une équipe de deux agents : le lecteur (lit les arrêts sur le site HUDOC et les fiche) "
        "et l'analyste (rédige un topo à partir des fiches).",
        "Si une période de 2000 à 2025 compte moins de 5 fiches, demande d'abord au lecteur d'en ficher d'autres. "
        "Demande ensuite à l'analyste de rédiger le topo, puis renvoie ce topo tel quel, en français.",
    ],
    llm=llm(),
    team=[creer_lecteur(), analyste],
)

# reponse_equipe = lancer(orchestrateur, "orchestrateur",
#                         "Prépare le topo sur l'évolution de la jurisprudence de la CEDH "
#                         "sur les violences faites aux femmes.", max_appels=80)
# display(Markdown(reponse_equipe))

# %% [markdown]
# ## Pour la présentation
# - **Architecture** : deux agents gwenflow à la chaîne, une base partagée (mémoire long terme), des outils Python (`Tool`), un budget d'appels (« max turns »), un journal (traçabilité), un contrôle automatique des hallucinations ; variante en équipe avec un orchestrateur (`team=`).
# - **Pourquoi deux agents ?** Chaque agent a des instructions courtes et des outils adaptés : le lecteur ne rédige pas, l'analyste ne va pas sur le site. Plus fiable qu'un seul agent qui ferait tout.
# - **Limites** : arrêts en français uniquement ; l'échantillon dépend des recherches du lecteur ; les fiches sont remplies par un LLM (contrôler quelques fiches à la main).


