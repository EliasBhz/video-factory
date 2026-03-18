"""
Planification quotidienne via Windows Task Scheduler (schtasks).
"""

import os
import sys
import subprocess
import logging

import config

logger = logging.getLogger("pipeline.scheduler")

TASK_NAME = "VideoFactory_DailyPipeline"


def create_schedule(niche_name, hour=None, minute=None):
    """
    Cree une tache planifiee Windows qui execute le pipeline quotidiennement.

    Args:
        niche_name: nom de la niche a executer
        hour: heure d'execution (defaut: config.SCHEDULE_HOUR)
        minute: minute d'execution (defaut: config.SCHEDULE_MINUTE)
    """
    if hour is None:
        hour = config.SCHEDULE_HOUR
    if minute is None:
        minute = config.SCHEDULE_MINUTE

    python_exe = sys.executable
    cli_path = os.path.join(config.BASE_DIR, "cli.py")
    time_str = f"{hour:02d}:{minute:02d}"

    # Commande a executer
    command = f'"{python_exe}" "{cli_path}" --pipeline --niche {niche_name}'

    # Supprimer l'ancienne tache si elle existe
    delete_schedule()

    # Creer la nouvelle tache
    cmd = [
        "schtasks", "/create",
        "/tn", TASK_NAME,
        "/tr", command,
        "/sc", "daily",
        "/st", time_str,
        "/f",  # forcer l'ecrasement
    ]

    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, check=True
        )
        logger.info(f"Tache planifiee creee : {TASK_NAME} a {time_str} pour niche '{niche_name}'")
        print(f"[Scheduler] Tache planifiee creee : tous les jours a {time_str}")
        print(f"[Scheduler] Niche : {niche_name}")
        print(f"[Scheduler] Commande : {command}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Echec creation tache planifiee : {e.stderr}")
        print(f"[Scheduler] Erreur : {e.stderr}")
        return False
    except FileNotFoundError:
        logger.error("schtasks non disponible (Windows uniquement).")
        print("[Scheduler] Erreur : schtasks non disponible. Ce module necessite Windows.")
        return False


def delete_schedule():
    """Supprime la tache planifiee si elle existe."""
    try:
        subprocess.run(
            ["schtasks", "/delete", "/tn", TASK_NAME, "/f"],
            capture_output=True, text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass


def check_schedule():
    """Verifie si la tache planifiee existe et retourne ses infos."""
    try:
        result = subprocess.run(
            ["schtasks", "/query", "/tn", TASK_NAME, "/v", "/fo", "list"],
            capture_output=True, text=True,
        )
        if result.returncode == 0:
            return result.stdout
        return None
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
