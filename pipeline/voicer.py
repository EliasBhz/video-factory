"""
Generation de voix off clonee via ElevenLabs ou Coqui TTS (fallback).
"""

import os
import logging

import config

logger = logging.getLogger("pipeline.voicer")


def _generate_elevenlabs(text, output_path):
    """
    Genere un voiceover via ElevenLabs avec timestamps mot-a-mot.

    Retourne dict avec "audio_path" et "word_timestamps".
    """
    from elevenlabs import ElevenLabs

    client = ElevenLabs(api_key=config.ELEVENLABS_API_KEY)

    # Generation avec timestamps
    response = client.text_to_speech.convert_with_timestamps(
        voice_id=config.ELEVENLABS_VOICE_ID,
        text=text,
        model_id=config.ELEVENLABS_MODEL,
        output_format="mp3_44100_128",
    )

    # Decoder l'audio et extraire les timestamps
    import base64
    audio_bytes = base64.b64decode(response.audio_base_64)
    word_timestamps = []

    if response.alignment:
        chars = response.alignment.characters
        starts = response.alignment.character_start_times_seconds
        ends = response.alignment.character_end_times_seconds

        # Reconstruire les mots a partir des caracteres
        current_word = ""
        word_start = None
        word_end = None

        for j, char in enumerate(chars):
            if char == " ":
                if current_word:
                    word_timestamps.append({
                        "word": current_word,
                        "start": word_start,
                        "end": word_end,
                    })
                    current_word = ""
                    word_start = None
            else:
                if word_start is None:
                    word_start = starts[j]
                word_end = ends[j]
                current_word += char

        # Dernier mot
        if current_word and word_start is not None:
            word_timestamps.append({
                "word": current_word,
                "start": word_start,
                "end": word_end,
            })

    # Filtrer les timestamps de ponctuation seule
    word_timestamps = [w for w in word_timestamps if w["word"].strip("?!.,;:")]

    # Ecrire l'audio
    with open(output_path, "wb") as f:
        f.write(audio_bytes)

    logger.info(f"ElevenLabs : {len(word_timestamps)} mots, audio ecrit dans {output_path}")

    return {
        "audio_path": output_path,
        "word_timestamps": word_timestamps,
    }


def _generate_coqui(text, output_path):
    """
    Fallback : genere un voiceover via Coqui TTS local.

    Note: Coqui TTS ne fournit pas de timestamps mot-a-mot nativement.
    On utilise Whisper pour les obtenir apres coup si necessaire.
    """
    from TTS.api import TTS

    # Utiliser un modele multilingue
    tts = TTS(model_name="tts_models/multilingual/multi-dataset/xtts_v2")

    # Chercher un sample de voix pour le clonage
    voice_sample = None
    if os.path.isdir(config.VOICE_SAMPLES_DIR):
        samples = [f for f in os.listdir(config.VOICE_SAMPLES_DIR)
                    if f.endswith((".wav", ".mp3", ".flac"))]
        if samples:
            voice_sample = os.path.join(config.VOICE_SAMPLES_DIR, samples[0])

    if voice_sample:
        tts.tts_to_file(
            text=text,
            file_path=output_path,
            speaker_wav=voice_sample,
            language="fr",
        )
    else:
        tts.tts_to_file(
            text=text,
            file_path=output_path,
            language="fr",
        )

    logger.info(f"Coqui TTS : audio ecrit dans {output_path}")

    return {
        "audio_path": output_path,
        "word_timestamps": [],  # Pas de timestamps natifs avec Coqui
    }


def generate_voiceover(ctx):
    """
    Genere le voiceover pour le script du contexte.

    Args:
        ctx: PipelineContext avec script genere

    Returns:
        dict avec "audio_path" et "word_timestamps"
    """
    if not ctx.script:
        raise ValueError("Aucun script a convertir en voix.")

    output_path = os.path.join(ctx.output_dir, "voiceover.mp3")

    backend = config.TTS_BACKEND.lower()
    if backend == "elevenlabs":
        if not config.ELEVENLABS_API_KEY:
            raise ValueError("ELEVENLABS_API_KEY non configuree. Ajoutez-la dans .env")
        if not config.ELEVENLABS_VOICE_ID:
            raise ValueError("ELEVENLABS_VOICE_ID non configure. Ajoutez-le dans .env")
        return _generate_elevenlabs(ctx.script, output_path)

    elif backend == "coqui":
        return _generate_coqui(ctx.script, output_path)

    else:
        raise ValueError(f"Backend TTS inconnu : {backend}. Utilisez 'elevenlabs' ou 'coqui'.")
