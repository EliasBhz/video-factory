"""
Assemblage final : concat videos sources + voix off + musique de fond + sous-titres ASS.
"""

import os
import glob
import random
import subprocess
import logging
import tempfile

import config
from subtitler import generate_ass, burn_subtitles

logger = logging.getLogger("pipeline.assembler")

W = config.PIPELINE_VIDEO_WIDTH   # 1080
H = config.PIPELINE_VIDEO_HEIGHT  # 1920


def _ffprobe_path():
    """Derive le chemin ffprobe depuis le chemin ffmpeg configure."""
    ffmpeg = config.FFMPEG_PATH
    dirpath = os.path.dirname(ffmpeg)
    if dirpath:
        return os.path.join(dirpath, "ffprobe.exe" if os.name == "nt" else "ffprobe")
    return "ffprobe"


def _get_duration(file_path):
    """Obtient la duree d'un fichier media via ffprobe."""
    cmd = [
        _ffprobe_path(),
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        file_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    try:
        return float(result.stdout.strip())
    except (ValueError, AttributeError):
        return 0.0


def _scale_and_crop(input_path, output_path, target_duration=None):
    """
    Redimensionne une video en 1080x1920 (portrait) avec crop centre.
    Si la video est paysage, utilise un fond blur + video centree.
    """
    # Determiner les dimensions source
    probe_cmd = [
        _ffprobe_path(),
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=p=0:s=x",
        input_path,
    ]
    result = subprocess.run(probe_cmd, capture_output=True, text=True, timeout=30)
    try:
        parts = result.stdout.strip().split("x")
        src_w, src_h = int(parts[0]), int(parts[1])
    except (ValueError, IndexError):
        src_w, src_h = 1920, 1080  # fallback paysage

    is_portrait = src_h > src_w

    if is_portrait:
        # Deja portrait : scale + crop centre
        vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    else:
        # Paysage : fond blur + video centree
        vf = (
            f"split[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},boxblur=20:5[bgout];"
            f"[fg]scale={W}:-2:force_original_aspect_ratio=decrease[fgout];"
            f"[bgout][fgout]overlay=(W-w)/2:(H-h)/2"
        )

    cmd = [
        config.FFMPEG_PATH, "-y",
        "-i", input_path,
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-an",  # pas d'audio pour les clips sources
        "-r", "30",
    ]

    if target_duration:
        cmd.extend(["-t", str(target_duration)])

    cmd.append(output_path)
    subprocess.run(cmd, capture_output=True, check=True, timeout=300)
    return output_path


def _concat_videos(video_paths, output_path, target_duration):
    """
    Concatene des videos pour couvrir la duree cible.
    Les videos sont boucles si necessaire.
    """
    scaled_dir = os.path.join(os.path.dirname(output_path), "scaled")
    os.makedirs(scaled_dir, exist_ok=True)

    # Scale chaque video
    scaled = []
    total_duration = 0
    idx = 0

    while total_duration < target_duration:
        src = video_paths[idx % len(video_paths)]
        scaled_path = os.path.join(scaled_dir, f"scaled_{idx:03d}.mp4")
        remaining = target_duration - total_duration

        _scale_and_crop(src, scaled_path, target_duration=remaining)
        dur = _get_duration(scaled_path)
        if dur <= 0:
            idx += 1
            continue

        scaled.append(scaled_path)
        total_duration += dur
        idx += 1

        # Securite : pas plus de 20 segments
        if idx > 20:
            break

    if not scaled:
        raise RuntimeError("Aucune video source n'a pu etre scalee.")

    if len(scaled) == 1:
        # Un seul fichier, pas besoin de concat
        os.replace(scaled[0], output_path)
        return output_path

    # Creer le fichier concat
    concat_list = os.path.join(os.path.dirname(output_path), "concat_list.txt")
    with open(concat_list, "w", encoding="utf-8") as f:
        for sp in scaled:
            # Utiliser des chemins absolus pour eviter les problemes de CWD
            abs_path = os.path.abspath(sp).replace("\\", "/").replace("'", "'\\''")
            f.write(f"file '{abs_path}'\n")

    cmd = [
        config.FFMPEG_PATH, "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list,
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-t", str(target_duration),
        output_path,
    ]
    subprocess.run(cmd, capture_output=True, check=True, timeout=300)
    return output_path


def _mix_audio(voiceover_path, output_path, target_duration):
    """
    Mixe la voix off avec une musique de fond.
    La musique est a PIPELINE_MUSIC_VOLUME (15%) du volume.
    """
    # Chercher une musique de fond
    music_path = None
    if os.path.isdir(config.MUSIC_DIR):
        music_files = [
            os.path.join(config.MUSIC_DIR, f)
            for f in os.listdir(config.MUSIC_DIR)
            if f.endswith((".mp3", ".wav", ".ogg", ".m4a"))
        ]
        if music_files:
            music_path = random.choice(music_files)

    if music_path:
        # Mixer voix + musique
        vol = config.PIPELINE_MUSIC_VOLUME
        cmd = [
            config.FFMPEG_PATH, "-y",
            "-i", voiceover_path,
            "-i", music_path,
            "-filter_complex",
            f"[0:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[voice];"
            f"[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
            f"volume={vol},aloop=loop=-1:size=44100*{int(target_duration + 10)}[music];"
            f"[voice][music]amix=inputs=2:duration=first:dropout_transition=2[out]",
            "-map", "[out]",
            "-t", str(target_duration),
            output_path,
        ]
        subprocess.run(cmd, capture_output=True, check=True, timeout=120)
    else:
        # Pas de musique, copier le voiceover tel quel
        cmd = [
            config.FFMPEG_PATH, "-y",
            "-i", voiceover_path,
            "-t", str(target_duration),
            "-c:a", "aac",
            "-b:a", "192k",
            output_path,
        ]
        subprocess.run(cmd, capture_output=True, check=True, timeout=60)

    return output_path


def _combine_av(video_path, audio_path, output_path):
    """Combine la piste video et la piste audio."""
    cmd = [
        config.FFMPEG_PATH, "-y",
        "-i", video_path,
        "-i", audio_path,
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        "-movflags", "+faststart",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True, check=True, timeout=120)
    return output_path


def assemble_video(ctx):
    """
    Assemble la video finale :
    1. Concat + scale videos sources -> 1080x1920
    2. Mix audio (voix + musique)
    3. Combine A/V
    4. Genere sous-titres ASS
    5. Brule sous-titres

    Args:
        ctx: PipelineContext avec voiceover et sources

    Returns:
        Chemin vers la video finale
    """
    out = ctx.output_dir

    # Duree cible = duree du voiceover
    voice_duration = _get_duration(ctx.voiceover_path)
    if voice_duration <= 0:
        raise RuntimeError("Impossible de determiner la duree du voiceover.")

    # Ajouter une petite marge pour l'outro
    target_duration = voice_duration + 1.5

    logger.info(f"Assemblage : duree cible = {target_duration:.1f}s, {len(ctx.source_videos)} source(s)")

    # 1. Concat + scale
    logger.info("Etape 1/5 : Concat + scale des videos sources...")
    video_only = os.path.join(out, "video_only.mp4")
    _concat_videos(ctx.source_videos, video_only, target_duration)

    # 2. Mix audio
    logger.info("Etape 2/5 : Mixage audio (voix + musique)...")
    audio_mixed = os.path.join(out, "audio_mixed.aac")
    _mix_audio(ctx.voiceover_path, audio_mixed, target_duration)

    # 3. Combine A/V
    logger.info("Etape 3/5 : Combinaison audio/video...")
    combined = os.path.join(out, "combined.mp4")
    _combine_av(video_only, audio_mixed, combined)

    # 4. Generer les sous-titres ASS
    logger.info("Etape 4/5 : Generation des sous-titres ASS...")
    ass_path = os.path.join(out, "subtitles.ass")

    if ctx.word_timestamps:
        # Utiliser les timestamps du TTS
        generate_ass(ctx.word_timestamps, ass_path)
    else:
        # Fallback : transcrire le voiceover avec Whisper pour obtenir les timestamps
        from subtitler import transcribe_clip
        words = transcribe_clip(ctx.voiceover_path)
        if words:
            generate_ass(words, ass_path)
        else:
            logger.warning("Aucun timestamp disponible, video sans sous-titres.")
            # Renommer combined -> final
            final_path = os.path.join(out, "final.mp4")
            os.replace(combined, final_path)
            return final_path

    # 5. Bruler les sous-titres
    logger.info("Etape 5/5 : Incrustation des sous-titres...")
    final_path = os.path.join(out, "final.mp4")
    burn_subtitles(combined, ass_path, final_path)

    logger.info(f"Video finale : {final_path} ({_get_duration(final_path):.1f}s)")
    return final_path
