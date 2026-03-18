"""
Sourcing de videos : APIs stock (Pexels, Pixabay), yt-dlp, dossier manuel.
"""

import os
import random
import logging
import subprocess
import tempfile
import requests

import config

logger = logging.getLogger("pipeline.sourcer")


def _search_pexels(search_terms, count=5, output_dir=None):
    """Telecharge des videos depuis l'API Pexels. Essaie chaque terme jusqu'a trouver des resultats."""
    if not config.PEXELS_API_KEY:
        logger.warning("PEXELS_API_KEY non configuree, skip Pexels.")
        return []

    headers = {"Authorization": config.PEXELS_API_KEY}

    # Essayer chaque terme de recherche jusqu'a obtenir des resultats
    shuffled_terms = list(search_terms)
    random.shuffle(shuffled_terms)

    for query in shuffled_terms:
        params = {
            "query": query,
            "per_page": count,
            "size": "medium",
        }

        resp = requests.get(
            "https://api.pexels.com/videos/search",
            headers=headers,
            params=params,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        videos = []
        dl_idx = 0
        for i, item in enumerate(data.get("videos", [])):
            # Chercher le fichier HD de preference
            video_files = item.get("video_files", [])
            best = None
            for vf in video_files:
                if vf.get("quality") == "hd" and vf.get("width", 0) >= 720:
                    best = vf
                    break
            if not best and video_files:
                best = video_files[0]

            if not best:
                continue

            url = best["link"]
            ext = ".mp4"
            dest = os.path.join(output_dir, f"pexels_{dl_idx:02d}{ext}")

            logger.info(f"Telechargement Pexels : {url[:80]}...")
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            with open(dest, "wb") as f:
                f.write(r.content)
            videos.append(dest)
            dl_idx += 1

        logger.info(f"Pexels : {len(videos)} video(s) telechargee(s) pour '{query}'")
        if videos:
            return videos
        logger.info(f"Aucun resultat pour '{query}', essai du terme suivant...")

    return []


def _search_pixabay(search_terms, count=5, output_dir=None):
    """Telecharge des videos depuis l'API Pixabay."""
    if not config.PIXABAY_API_KEY:
        logger.warning("PIXABAY_API_KEY non configuree, skip Pixabay.")
        return []

    query = random.choice(search_terms)
    params = {
        "key": config.PIXABAY_API_KEY,
        "q": query,
        "video_type": "film",
        "per_page": count,
    }

    resp = requests.get(
        "https://pixabay.com/api/videos/",
        params=params,
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()

    videos = []
    for i, hit in enumerate(data.get("hits", [])):
        # Preference pour la version "medium" ou "small"
        video_data = hit.get("videos", {})
        best = video_data.get("medium") or video_data.get("small") or video_data.get("tiny")
        if not best:
            continue

        url = best["url"]
        dest = os.path.join(output_dir, f"pixabay_{i:02d}.mp4")

        logger.info(f"Telechargement Pixabay : {url[:80]}...")
        r = requests.get(url, timeout=120)
        r.raise_for_status()
        with open(dest, "wb") as f:
            f.write(r.content)
        videos.append(dest)

    logger.info(f"Pixabay : {len(videos)} video(s) telechargee(s) pour '{query}'")
    return videos


def _source_ytdlp(search_terms, count=3, output_dir=None):
    """Telecharge des videos courtes via yt-dlp (recherche YouTube)."""
    query = random.choice(search_terms) + " short vertical video"

    cmd = [
        "yt-dlp",
        f"ytsearch{count}:{query}",
        "--max-downloads", str(count),
        "--max-filesize", "50M",
        "-f", "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format", "mp4",
        "-o", os.path.join(output_dir, "ytdlp_%(autonumber)02d.%(ext)s"),
        "--no-playlist",
        "--quiet",
    ]

    try:
        subprocess.run(cmd, check=True, timeout=300, capture_output=True)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        logger.warning(f"yt-dlp echoue : {e}")
        return []

    videos = [
        os.path.join(output_dir, f)
        for f in os.listdir(output_dir)
        if f.startswith("ytdlp_") and f.endswith(".mp4")
    ]
    logger.info(f"yt-dlp : {len(videos)} video(s) telechargee(s)")
    return videos


def _source_manual(manual_dir, count=5):
    """Recupere des videos depuis un dossier local."""
    if not os.path.isdir(manual_dir):
        logger.warning(f"Dossier manuel introuvable : {manual_dir}")
        return []

    extensions = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
    all_videos = [
        os.path.join(manual_dir, f)
        for f in os.listdir(manual_dir)
        if os.path.splitext(f)[1].lower() in extensions
    ]

    if not all_videos:
        logger.warning(f"Aucune video dans {manual_dir}")
        return []

    selected = random.sample(all_videos, min(count, len(all_videos)))
    logger.info(f"Manuel : {len(selected)} video(s) selectionnee(s)")
    return selected


def source_videos(ctx):
    """
    Source des videos selon le mode defini dans la niche.

    Args:
        ctx: PipelineContext avec niche chargee

    Returns:
        Liste de chemins vers les fichiers video sources
    """
    niche = ctx.niche
    source_mode = niche.get("source_mode", "stock")

    # Utiliser les termes dynamiques du script en priorite, sinon fallback sur la niche
    if ctx.script_search_terms:
        search_terms = ctx.script_search_terms
        logger.info(f"Utilisation des search_terms du script : {search_terms}")
    else:
        search_terms = niche.get("stock_search_terms", ["video background"])
        logger.info(f"Fallback sur les search_terms de la niche : {search_terms}")
    sources_dir = os.path.join(ctx.output_dir, "sources")
    os.makedirs(sources_dir, exist_ok=True)

    videos = []

    if source_mode == "stock":
        # Essayer Pexels d'abord, puis Pixabay en complement
        videos = _search_pexels(search_terms, count=5, output_dir=sources_dir)
        if len(videos) < 3:
            videos += _search_pixabay(search_terms, count=5, output_dir=sources_dir)

    elif source_mode == "images":
        # Scrape Google/Bing Images + zoom fluide
        from pipeline.image_sourcer import source_images_as_video
        voice_duration = 0
        if ctx.voiceover_path:
            from pipeline.assembler import _get_duration
            voice_duration = _get_duration(ctx.voiceover_path)
        target = voice_duration + 1.5 if voice_duration > 0 else 90
        videos = source_images_as_video(
            search_terms, sources_dir,
            target_duration=target,
            count=niche.get("image_count", 10),
        )

    elif source_mode == "mixed":
        # Mix : images Google (sujet specifique) + videos Pexels (footage generique)
        from pipeline.image_sourcer import source_images_as_video
        from pipeline.assembler import _get_duration, _scale_and_crop

        voice_duration = 0
        if ctx.voiceover_path:
            voice_duration = _get_duration(ctx.voiceover_path)
        target = voice_duration + 1.5 if voice_duration > 0 else 90

        # Termes pour les images (sujet specifique, ex: "Peugeot 508")
        image_terms = search_terms
        # Termes pour les videos stock (footage generique)
        video_terms = niche.get("stock_search_terms", ["car driving road"])

        # Recuperer les videos stock Pexels
        stock_dir = os.path.join(sources_dir, "stock_videos")
        os.makedirs(stock_dir, exist_ok=True)
        stock_videos = _search_pexels(video_terms, count=5, output_dir=stock_dir)
        if len(stock_videos) < 2:
            stock_videos += _search_pixabay(video_terms, count=5, output_dir=stock_dir)

        # Recuperer les images (sujet specifique)
        img_count = niche.get("image_count", 6)
        image_clips = source_images_as_video(
            image_terms, sources_dir,
            target_duration=target,
            count=img_count,
        )

        # Combiner : les images sont deja un seul fichier concat,
        # les videos stock sont des fichiers individuels.
        # L'assembleur va les concat dans l'ordre et boucler si besoin.
        videos = []
        if image_clips:
            videos.extend(image_clips)
        if stock_videos:
            videos.extend(stock_videos)

        if videos:
            logger.info(f"Mode mixed : {len(image_clips)} clip(s) images + "
                        f"{len(stock_videos)} video(s) stock")

    elif source_mode == "auto":
        videos = _source_ytdlp(search_terms, count=5, output_dir=sources_dir)

    elif source_mode == "manual":
        manual_dir = niche.get("manual_sources_dir", config.MANUAL_SOURCES_DIR)
        videos = _source_manual(manual_dir, count=5)

    else:
        logger.warning(f"Mode source inconnu : {source_mode}, fallback sur stock.")
        videos = _search_pexels(search_terms, count=5, output_dir=sources_dir)

    if not videos:
        raise RuntimeError(f"Aucune video source trouvee (mode={source_mode})")

    return videos
