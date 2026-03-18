"""
Sourcing d'images depuis Google/Bing Images + conversion en clips video.

Chaque image est :
1. Preparee en format portrait 1080x1920 (fond blur + image centree)
2. Animee avec un zoom lent et fluide (pas de zoompan FFmpeg qui tremble)
"""

import os
import re
import random
import logging
import subprocess
import requests
from urllib.parse import quote_plus

import config

logger = logging.getLogger("pipeline.image_sourcer")

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en-US;q=0.8,en;q=0.7",
}

W = config.PIPELINE_VIDEO_WIDTH   # 1080
H = config.PIPELINE_VIDEO_HEIGHT  # 1920


# --- Recherche d'images ---

def _search_google_images(query, count=10):
    """Scrape Google Images pour recuperer des URLs d'images HD."""
    url = f"https://www.google.com/search?q={quote_plus(query)}&tbm=isch&hl=fr&tbs=isz:l"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        html = resp.text
    except Exception as e:
        logger.warning(f"Google Images scrape echoue : {e}")
        return []

    image_urls = []
    patterns = [
        r'\["(https?://[^"]+\.(?:jpg|jpeg|png|webp)(?:\?[^"]*)?)",[0-9]+,[0-9]+\]',
        r'"(https?://[^"]+\.(?:jpg|jpeg|png|webp)(?:\?[^"]*)?)"',
    ]
    for pattern in patterns:
        matches = re.findall(pattern, html)
        for m in matches:
            if "gstatic.com" in m or "google.com" in m or "googleapis.com" in m:
                continue
            if "favicon" in m.lower() or "icon" in m.lower():
                continue
            if m not in image_urls:
                image_urls.append(m)
            if len(image_urls) >= count:
                break
        if len(image_urls) >= count:
            break

    logger.info(f"Google Images : {len(image_urls)} URL(s) trouvee(s) pour '{query}'")
    return image_urls[:count]


def _search_bing_images(query, count=10):
    """Scrape Bing Images comme fallback."""
    url = f"https://www.bing.com/images/search?q={quote_plus(query)}&first=1&count={count}"
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        html = resp.text
    except Exception as e:
        logger.warning(f"Bing Images scrape echoue : {e}")
        return []

    image_urls = []
    pattern = r'"murl"\s*:\s*"(https?://[^"]+)"'
    matches = re.findall(pattern, html)
    for m in matches:
        m = m.replace("\\u0026", "&")
        if m not in image_urls:
            image_urls.append(m)
        if len(image_urls) >= count:
            break

    logger.info(f"Bing Images : {len(image_urls)} URL(s) trouvee(s) pour '{query}'")
    return image_urls[:count]


# --- Preparation portrait ---

def _prepare_portrait(img, target_w=W, target_h=H):
    """
    Prepare une image en portrait target_w x target_h.
    Images paysage : fond blur assombri + image principale centree.
    Images portrait : scale + crop centre.
    """
    from PIL import Image, ImageFilter, ImageEnhance

    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if src_ratio < target_ratio * 1.2:
        # Deja portrait ou presque carre -> scale + crop
        scale = max(target_w / src_w, target_h / src_h)
        new_w = int(src_w * scale)
        new_h = int(src_h * scale)
        img_scaled = img.resize((new_w, new_h), Image.LANCZOS)
        left = (new_w - target_w) // 2
        top = (new_h - target_h) // 2
        return img_scaled.crop((left, top, left + target_w, top + target_h))

    # Paysage -> fond blur + image centree
    canvas = Image.new("RGB", (target_w, target_h))

    # Fond blur
    bg_scale = max(target_w / src_w, target_h / src_h)
    bg_w = int(src_w * bg_scale)
    bg_h = int(src_h * bg_scale)
    bg = img.resize((bg_w, bg_h), Image.LANCZOS)
    bg_left = (bg_w - target_w) // 2
    bg_top = (bg_h - target_h) // 2
    bg_cropped = bg.crop((bg_left, bg_top, bg_left + target_w, bg_top + target_h))
    bg_blurred = bg_cropped.filter(ImageFilter.GaussianBlur(radius=25))
    bg_blurred = ImageEnhance.Brightness(bg_blurred).enhance(0.4)
    canvas.paste(bg_blurred, (0, 0))

    # Image principale centree
    fg_w = target_w
    fg_h = int(src_h * (target_w / src_w))
    if fg_h > int(target_h * 0.75):
        fg_h = int(target_h * 0.75)
        fg_w = int(src_w * (fg_h / src_h))

    fg = img.resize((fg_w, fg_h), Image.LANCZOS)
    x_offset = (target_w - fg_w) // 2
    y_offset = (target_h - fg_h) // 2 - int(target_h * 0.02)
    y_offset = max(0, y_offset)
    canvas.paste(fg, (x_offset, y_offset))

    return canvas


def _download_images(image_urls, output_dir, max_count=8):
    """Telecharge les images, les prepare en portrait."""
    from PIL import Image
    from io import BytesIO

    downloaded = []
    idx = 0

    for url in image_urls:
        if len(downloaded) >= max_count:
            break
        try:
            r = requests.get(url, headers=_HEADERS, timeout=15)
            r.raise_for_status()

            content_type = r.headers.get("content-type", "")
            if "image" not in content_type and not url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue

            img = Image.open(BytesIO(r.content))
            w, h = img.size

            if w < 800 or h < 400:
                logger.debug(f"Image trop petite ({w}x{h}), skip : {url[:60]}")
                continue

            img_rgb = img.convert("RGB")
            portrait = _prepare_portrait(img_rgb)
            dest = os.path.join(output_dir, f"img_{idx:03d}.jpg")
            portrait.save(dest, "JPEG", quality=95)
            downloaded.append(dest)
            idx += 1
            logger.info(f"Image telechargee ({w}x{h} -> {W}x{H}) : {url[:80]}...")

        except Exception as e:
            logger.debug(f"Echec telechargement image {url[:60]} : {e}")
            continue

    logger.info(f"{len(downloaded)} image(s) telechargee(s) sur {len(image_urls)} URL(s)")
    return downloaded


# --- Conversion image -> video (zoom lent, sans tremblement) ---

def _smooth_zoom_video(image_path, output_path, duration=5.0):
    """
    Cree un clip video a partir d'une image avec un zoom TRES lent et fluide.

    Methode : on genere la video avec FFmpeg en utilisant un filtre scale
    progressif simple. Pas de zoompan (qui tremble), juste un crop
    progressif sur une image upscalee.

    Le zoom est de 100% -> 108% sur la duree, centre sur l'image.
    C'est subtil et parfaitement fluide.
    """
    fps = 30
    total_frames = int(duration * fps)

    up_w = int(W * 1.08)
    up_h = int(H * 1.08)
    margin_w = up_w - W  # 86px de marge
    margin_h = up_h - H  # 154px de marge

    # Zoom in : commence large (coin 0,0) -> finit centre
    vf = (
        f"scale={up_w}:{up_h}:flags=lanczos,"
        f"crop={W}:{H}:"
        f"'({margin_w}/2)*t/{duration}':"
        f"'({margin_h}/2)*t/{duration}',"
        f"format=yuv420p"
    )

    cmd = [
        config.FFMPEG_PATH, "-y",
        "-loop", "1",
        "-i", image_path,
        "-vf", vf,
        "-t", str(duration),
        "-r", str(fps),
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-an",
        output_path,
    ]

    logger.debug(f"Smooth zoom : {image_path} -> {output_path} ({duration}s)")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        logger.error(f"FFmpeg smooth zoom echoue : {result.stderr[-500:]}")
        raise RuntimeError(f"FFmpeg smooth zoom echoue pour {image_path}")

    return output_path


# --- Concat ---

def _concat_clips(clip_paths, output_path, target_duration):
    """Concatene des clips video."""
    if not clip_paths:
        raise RuntimeError("Aucun clip a concatener.")

    if len(clip_paths) == 1:
        os.replace(clip_paths[0], output_path)
        return output_path

    concat_list = os.path.join(os.path.dirname(output_path), "kb_concat_list.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for cp in clip_paths:
            abs_path = os.path.abspath(cp).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{abs_path}'\n")

    cmd = [
        config.FFMPEG_PATH, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "20",
        "-t", str(target_duration),
        "-an",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True, check=True, timeout=300)
    return output_path


# --- Pipeline image -> video ---

def source_images_as_video(search_terms, output_dir, target_duration, count=8):
    """
    Pipeline : scrape images -> portrait + blur bg -> smooth zoom -> concat.
    """
    images_dir = os.path.join(output_dir, "source_images")
    clips_dir = os.path.join(output_dir, "img_clips")
    os.makedirs(images_dir, exist_ok=True)
    os.makedirs(clips_dir, exist_ok=True)

    # 1. Chercher et telecharger les images
    all_urls = []
    for term in search_terms:
        urls = _search_google_images(term, count=6)
        if not urls:
            urls = _search_bing_images(term, count=6)
        all_urls.extend(urls)
        if len(all_urls) >= count * 2:
            break

    seen = set()
    unique_urls = []
    for u in all_urls:
        if u not in seen:
            seen.add(u)
            unique_urls.append(u)

    if not unique_urls:
        logger.warning("Aucune image trouvee via Google/Bing Images.")
        return []

    downloaded = _download_images(unique_urls, images_dir, max_count=count)
    if not downloaded:
        logger.warning("Aucune image telechargee avec succes.")
        return []

    # 2. Calculer la duree par clip
    n_clips = len(downloaded)
    clip_duration = max(3.0, target_duration / n_clips + 0.5)

    logger.info(f"Creation de {n_clips} clips ({clip_duration:.1f}s chacun, "
                f"cible : {target_duration:.1f}s)")

    # 3. Generer les clips avec zoom fluide
    img_clips = []
    for i, img_path in enumerate(downloaded):
        clip_path = os.path.join(clips_dir, f"clip_{i:03d}.mp4")
        try:
            _smooth_zoom_video(img_path, clip_path, duration=clip_duration)
            img_clips.append(clip_path)
        except Exception as e:
            logger.warning(f"Smooth zoom echoue pour {img_path} : {e}")
            continue

    if not img_clips:
        return []

    # 4. Concatener
    concat_path = os.path.join(output_dir, "images_concat.mp4")
    _concat_clips(img_clips, concat_path, target_duration)

    logger.info(f"Video images finale : {concat_path}")
    return [concat_path]
