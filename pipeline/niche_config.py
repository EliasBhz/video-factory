"""
Chargeur de profils de niche depuis des fichiers YAML.
"""

import os
import yaml

_NICHES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "niches")


def _default_niche():
    """Retourne un profil niche par defaut avec toutes les cles attendues."""
    return {
        "name": "default",
        "language": "fr",
        "topics": ["contenu viral"],
        "script_style": "énergique, conversationnel",
        "script_length_words": [150, 250],
        "hashtags": ["viral", "fyp", "pourtoi"],
        "source_mode": "stock",
        "stock_search_terms": ["video background"],
        "background_music_style": "upbeat",
        "llm_system_prompt": "Tu es un créateur de contenu viral. Crée un script accrocheur de 45-60 secondes.",
    }


def load_niche(name):
    """Charge un profil niche depuis niches/<name>.yaml. Retourne un dict."""
    yaml_path = os.path.join(_NICHES_DIR, f"{name}.yaml")
    if not os.path.isfile(yaml_path):
        raise FileNotFoundError(f"Profil niche introuvable : {yaml_path}")

    with open(yaml_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    # Fusionner avec les valeurs par defaut
    defaults = _default_niche()
    defaults.update(data)
    return defaults


def list_niches():
    """Liste les noms de niches disponibles (fichiers .yaml dans niches/)."""
    niches = []
    niches_dir = os.path.normpath(_NICHES_DIR)
    if os.path.isdir(niches_dir):
        for f in os.listdir(niches_dir):
            if f.endswith(".yaml") or f.endswith(".yml"):
                niches.append(os.path.splitext(f)[0])
    return sorted(niches)
