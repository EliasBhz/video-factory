"""
Pipeline automatique de contenu quotidien par niche.

Orchestrateur principal : PipelineContext + run_pipeline().
"""

import os
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import config
from pipeline.niche_config import load_niche

logger = logging.getLogger("pipeline")


@dataclass
class PipelineContext:
    """Contient toutes les donnees d'un run de pipeline."""
    niche_name: str
    niche: dict = field(default_factory=dict)
    run_id: str = ""
    output_dir: str = ""

    # Resultats de chaque etape
    script: str = ""
    script_title: str = ""
    script_description: str = ""
    voiceover_path: str = ""
    word_timestamps: list = field(default_factory=list)
    script_search_terms: list = field(default_factory=list)
    source_videos: list = field(default_factory=list)
    assembled_video: str = ""
    upload_results: dict = field(default_factory=dict)

    # Etat
    status: str = "pending"  # pending, running, done, error
    error: str = ""
    current_step: str = ""
    started_at: Optional[str] = None
    finished_at: Optional[str] = None

    def to_dict(self):
        return {
            "run_id": self.run_id,
            "niche_name": self.niche_name,
            "status": self.status,
            "current_step": self.current_step,
            "script_title": self.script_title,
            "assembled_video": self.assembled_video,
            "upload_results": self.upload_results,
            "error": self.error,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
        }


def _save_history(ctx):
    """Ajoute le run a l'historique."""
    history_path = config.HISTORY_PATH
    os.makedirs(os.path.dirname(history_path), exist_ok=True)

    history = []
    if os.path.isfile(history_path):
        try:
            with open(history_path, "r", encoding="utf-8") as f:
                history = json.load(f)
        except (json.JSONDecodeError, OSError):
            history = []

    history.append(ctx.to_dict())

    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)


def load_history():
    """Charge l'historique des runs."""
    if not os.path.isfile(config.HISTORY_PATH):
        return []
    try:
        with open(config.HISTORY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def run_pipeline(niche_name, upload=True, progress_callback=None, script_file=None):
    """
    Execute le pipeline complet pour une niche donnee.

    Etapes :
    1. Chargement du profil niche
    2. Generation du script (scripter)
    3. Generation voix off (voicer)
    4. Sourcing video (sourcer)
    5. Assemblage final (assembler)
    6. Upload multi-plateforme (multi_uploader)
    7. Enregistrement historique
    """
    from pipeline.scripter import generate_script
    from pipeline.voicer import generate_voiceover
    from pipeline.sourcer import source_videos
    from pipeline.assembler import assemble_video
    from pipeline.multi_uploader import upload_video

    def _update(step, msg):
        ctx.current_step = step
        logger.info(f"[{step}] {msg}")
        if progress_callback:
            progress_callback(f"[{step}] {msg}")

    # Initialiser le contexte
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S") + f"_{niche_name}"
    output_dir = os.path.join(config.PIPELINE_OUTPUT_DIR, run_id)
    os.makedirs(output_dir, exist_ok=True)

    ctx = PipelineContext(
        niche_name=niche_name,
        run_id=run_id,
        output_dir=output_dir,
        status="running",
        started_at=datetime.now().isoformat(),
    )

    try:
        # 1. Charger le profil niche
        _update("niche", f"Chargement du profil '{niche_name}'...")
        ctx.niche = load_niche(niche_name)

        # 2. Generer le script (ou charger depuis fichier JSON)
        if script_file:
            _update("scripter", f"Chargement du script depuis {script_file}...")
            with open(script_file, "r", encoding="utf-8") as f:
                script_data = json.load(f)
        else:
            _update("scripter", "Generation du script...")
            script_data = generate_script(ctx)
        ctx.script = script_data["script"]
        ctx.script_title = script_data["title"]
        ctx.script_description = script_data.get("description", "")
        ctx.script_search_terms = script_data.get("search_terms", [])
        _update("scripter", f"Script genere : '{ctx.script_title}'")

        # 3. Generer la voix off
        _update("voicer", "Generation de la voix off...")
        voice_data = generate_voiceover(ctx)
        ctx.voiceover_path = voice_data["audio_path"]
        ctx.word_timestamps = voice_data.get("word_timestamps", [])
        _update("voicer", "Voix off generee.")

        # 4. Sourcer les videos
        _update("sourcer", "Recherche de videos sources...")
        ctx.source_videos = source_videos(ctx)
        _update("sourcer", f"{len(ctx.source_videos)} video(s) source(s) trouvee(s).")

        # 5. Assembler la video
        _update("assembler", "Assemblage de la video finale...")
        ctx.assembled_video = assemble_video(ctx)
        _update("assembler", f"Video assemblee : {ctx.assembled_video}")

        # 6. Upload
        if upload:
            _update("uploader", "Upload sur les plateformes...")
            ctx.upload_results = upload_video(ctx)
            _update("uploader", f"Upload termine : {ctx.upload_results}")

        ctx.status = "done"
        ctx.finished_at = datetime.now().isoformat()
        _update("done", "Pipeline terminee avec succes !")

    except Exception as e:
        ctx.status = "error"
        ctx.error = str(e)
        ctx.finished_at = datetime.now().isoformat()
        logger.error(f"Pipeline echouee : {e}", exc_info=True)
        if progress_callback:
            progress_callback(f"[ERREUR] {e}")

    finally:
        _save_history(ctx)

    return ctx
