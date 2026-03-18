"""
Generation de scripts video via LLM (OpenAI ou Anthropic).
"""

import json
import random
import logging

import config
from pipeline.niche_config import load_niche

logger = logging.getLogger("pipeline.scripter")


def _get_used_topics(niche_name):
    """Recupere les sujets deja utilises depuis l'historique pour eviter les doublons."""
    from pipeline import load_history
    history = load_history()
    used = set()
    for run in history:
        if run.get("niche_name") == niche_name and run.get("script_title"):
            used.add(run["script_title"].lower().strip())
    return used


def _build_prompt(niche, used_topics):
    """Construit le prompt utilisateur pour la generation de script."""
    topic = random.choice(niche["topics"])
    min_words, max_words = niche.get("script_length_words", [150, 250])

    avoid_str = ""
    if used_topics:
        recent = list(used_topics)[-10:]  # les 10 derniers sujets
        avoid_str = f"\n\nSujets deja traites (NE PAS repeter) :\n- " + "\n- ".join(recent)

    user_prompt = f"""Theme/niche : {niche['name']}
Sujet suggere : {topic}
Style : {niche.get('script_style', 'energique et conversationnel')}
Longueur cible : {min_words}-{max_words} mots
Langue : {niche.get('language', 'fr')}
{avoid_str}

Reponds UNIQUEMENT en JSON valide avec cette structure :
{{
  "title": "titre court et accrocheur pour la video",
  "description": "description courte pour les plateformes (1-2 phrases)",
  "script": "le script complet a lire en voix off",
  "search_terms": ["terme1", "terme2", "terme3"]
}}

Pour "search_terms" : fournis 3 a 5 termes de recherche EN ANGLAIS, optimises pour trouver des videos pertinentes sur des banques d'images stock (Pexels, Pixabay). Les termes doivent etre specifiques au sujet du script, pas generiques."""

    return user_prompt


def _generate_openai(system_prompt, user_prompt):
    """Genere via l'API OpenAI."""
    from openai import OpenAI

    client = OpenAI(api_key=config.OPENAI_API_KEY)
    response = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.9,
        max_tokens=1024,
    )
    return response.choices[0].message.content


def _generate_anthropic(system_prompt, user_prompt):
    """Genere via l'API Anthropic."""
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    response = client.messages.create(
        model=config.ANTHROPIC_MODEL,
        max_tokens=1024,
        system=system_prompt,
        messages=[
            {"role": "user", "content": user_prompt},
        ],
    )
    return response.content[0].text


def _parse_response(raw_text):
    """Parse la reponse JSON du LLM. Gere les blocs ```json...```."""
    text = raw_text.strip()

    # Retirer les blocs markdown si presents
    if text.startswith("```"):
        lines = text.split("\n")
        # Retirer la premiere et derniere ligne (```)
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines)

    data = json.loads(text)

    return {
        "title": data.get("title", "Sans titre"),
        "description": data.get("description", ""),
        "script": data.get("script", ""),
        "search_terms": data.get("search_terms", []),
    }


def generate_script(ctx):
    """
    Genere un script video pour le contexte donne.

    Args:
        ctx: PipelineContext avec niche chargee

    Returns:
        dict avec "title", "description", "script"
    """
    niche = ctx.niche
    system_prompt = niche.get("llm_system_prompt", "Tu es un createur de contenu viral.")
    used_topics = _get_used_topics(ctx.niche_name)
    user_prompt = _build_prompt(niche, used_topics)

    logger.info(f"Generation script via {config.LLM_BACKEND}...")

    backend = config.LLM_BACKEND.lower()
    if backend == "openai":
        if not config.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY non configuree. Ajoutez-la dans .env")
        raw = _generate_openai(system_prompt, user_prompt)
    elif backend == "anthropic":
        if not config.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY non configuree. Ajoutez-la dans .env")
        raw = _generate_anthropic(system_prompt, user_prompt)
    else:
        raise ValueError(f"Backend LLM inconnu : {backend}. Utilisez 'openai' ou 'anthropic'.")

    result = _parse_response(raw)

    word_count = len(result["script"].split())
    logger.info(f"Script genere : '{result['title']}' ({word_count} mots)")
    if result.get("search_terms"):
        logger.info(f"Search terms du script : {result['search_terms']}")

    return result
