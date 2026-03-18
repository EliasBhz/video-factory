"""
Sous-titrage pour le pipeline video-factory.

Fonctions de generation ASS et incrustation FFmpeg.
La transcription Whisper est optionnelle (fallback si pas de timestamps TTS).
"""

import os
import subprocess
import config


def transcribe_clip(clip_path):
    """Transcrit un clip avec faster-whisper (word_timestamps) et retourne les mots avec timestamps."""
    from faster_whisper import WhisperModel

    model = WhisperModel(config.WHISPER_MODEL, compute_type="float16")
    kwargs = {"word_timestamps": True}
    if config.WHISPER_LANGUAGE:
        kwargs["language"] = config.WHISPER_LANGUAGE

    segments_gen, info = model.transcribe(clip_path, **kwargs)

    words = []
    for segment in segments_gen:
        for w in (segment.words or []):
            words.append({
                "word": w.word.strip(),
                "start": w.start,
                "end": w.end,
            })
    return words


def _format_ass_time(seconds):
    """Convertit des secondes en format ASS (H:MM:SS.cc)."""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds % 1) * 100))
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_ass(words, output_path):
    """Genere un fichier ASS avec style viral (groupes de N mots)."""
    max_words = config.SUBTITLE_MAX_WORDS
    font_size = config.SUBTITLE_FONT_SIZE

    header = f"""[Script Info]
Title: Video Factory Subtitles
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{font_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines = []
    # Grouper les mots par paquets
    for i in range(0, len(words), max_words):
        group = words[i:i + max_words]
        text = " ".join(w["word"] for w in group)
        start = group[0]["start"]
        end = group[-1]["end"]
        ass_start = _format_ass_time(start)
        ass_end = _format_ass_time(end)
        lines.append(f"Dialogue: 0,{ass_start},{ass_end},Default,,0,0,0,,{text}")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(header)
        f.write("\n".join(lines))
        f.write("\n")

    return output_path


def burn_subtitles(video_path, ass_path, output_path):
    """Incruste les sous-titres ASS dans la video avec FFmpeg."""
    # Sur Windows, echapper les backslashes et les deux-points dans le chemin ASS
    ass_filter_path = ass_path.replace("\\", "/").replace(":", "\\:")
    cmd = [
        config.FFMPEG_PATH, "-y",
        "-i", video_path,
        "-vf", f"ass='{ass_filter_path}'",
        "-c:v", "libx264",
        "-preset", "fast",
        "-crf", "23",
        "-c:a", "copy",
        output_path,
    ]
    subprocess.run(cmd, capture_output=True, check=True)
    return output_path
