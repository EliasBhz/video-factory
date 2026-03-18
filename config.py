import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Chemin vers FFmpeg (laisser "ffmpeg" si dans le PATH, sinon chemin complet)
FFMPEG_PATH = r"C:\Users\PC-Millenium\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe"

# Whisper (fallback pour sous-titres si pas de timestamps TTS)
WHISPER_MODEL = "large-v3"
WHISPER_LANGUAGE = "fr"

# Sous-titres
SUBTITLE_ENABLED = True
SUBTITLE_FONT_SIZE = 45
SUBTITLE_MAX_WORDS = 4  # mots par ligne de sous-titre

# ============================
# Pipeline automatique
# ============================

# Dossiers pipeline
PIPELINE_OUTPUT_DIR = os.path.join(BASE_DIR, "pipeline_output")
NICHES_DIR = os.path.join(BASE_DIR, "niches")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
DATA_DIR = os.path.join(BASE_DIR, "data")
VOICE_SAMPLES_DIR = os.path.join(ASSETS_DIR, "voice_samples")
MUSIC_DIR = os.path.join(ASSETS_DIR, "music")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")

# LLM (scripter)
LLM_BACKEND = os.getenv("LLM_BACKEND", "openai")  # "openai" ou "anthropic"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")

# TTS (voicer)
TTS_BACKEND = os.getenv("TTS_BACKEND", "elevenlabs")  # "elevenlabs" ou "coqui"
ELEVENLABS_API_KEY = os.getenv("ELEVENLABS_API_KEY", "")
ELEVENLABS_VOICE_ID = os.getenv("ELEVENLABS_VOICE_ID", "")
ELEVENLABS_MODEL = os.getenv("ELEVENLABS_MODEL", "eleven_multilingual_v2")

# Sources video
PEXELS_API_KEY = os.getenv("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "")
MANUAL_SOURCES_DIR = os.path.join(ASSETS_DIR, "manual_sources")

# Upload multi-plateforme
TIKTOK_UPLOAD_ENABLED = True
TIKTOK_COOKIES_PATH = os.path.join(BASE_DIR, "cookies.txt")

YOUTUBE_UPLOAD_ENABLED = os.getenv("YOUTUBE_UPLOAD_ENABLED", "false").lower() == "true"
YOUTUBE_CLIENT_SECRETS = os.path.join(BASE_DIR, "client_secrets.json")
YOUTUBE_TOKEN_PATH = os.path.join(BASE_DIR, "youtube_token.json")

INSTAGRAM_UPLOAD_ENABLED = os.getenv("INSTAGRAM_UPLOAD_ENABLED", "false").lower() == "true"
INSTAGRAM_USERNAME = os.getenv("INSTAGRAM_USERNAME", "")
INSTAGRAM_PASSWORD = os.getenv("INSTAGRAM_PASSWORD", "")

# Scheduling
SCHEDULE_ENABLED = False
SCHEDULE_HOUR = int(os.getenv("SCHEDULE_HOUR", "10"))
SCHEDULE_MINUTE = int(os.getenv("SCHEDULE_MINUTE", "0"))

# Pipeline video output
PIPELINE_VIDEO_WIDTH = 1080
PIPELINE_VIDEO_HEIGHT = 1920
PIPELINE_MUSIC_VOLUME = 0.05  # 5% du volume original
