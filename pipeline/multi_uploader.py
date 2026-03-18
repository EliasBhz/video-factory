"""
Upload multi-plateforme : TikTok, YouTube Shorts, Instagram Reels.
"""

import os
import logging

import config

logger = logging.getLogger("pipeline.multi_uploader")


def _build_caption(ctx):
    """Construit la description avec hashtags pour les plateformes."""
    niche = ctx.niche
    hashtags = " ".join(f"#{tag}" for tag in niche.get("hashtags", []))
    description = ctx.script_description or ctx.script_title
    caption = f"{description}\n\n{hashtags}"
    return caption[:2200]  # limite TikTok


def _upload_tiktok(video_path, title, caption):
    """Upload sur TikTok via tiktok-uploader (cookies Netscape)."""
    if not config.TIKTOK_UPLOAD_ENABLED:
        logger.info("TikTok upload desactive.")
        return {"status": "skipped", "reason": "disabled"}

    if not os.path.exists(config.TIKTOK_COOKIES_PATH):
        logger.warning(f"Cookies TikTok introuvables : {config.TIKTOK_COOKIES_PATH}")
        return {"status": "error", "reason": "cookies_missing"}

    try:
        from tiktok_uploader.upload import upload_video

        upload_video(
            filename=video_path,
            description=caption[:2200],
            cookies=config.TIKTOK_COOKIES_PATH,
            headless=True,
        )
        logger.info("TikTok : upload reussi.")
        return {"status": "success"}
    except ImportError:
        logger.warning("tiktok-uploader non installe.")
        return {"status": "error", "reason": "package_missing"}
    except Exception as e:
        logger.error(f"TikTok upload echoue : {e}")
        return {"status": "error", "reason": str(e)}


def _upload_youtube(video_path, title, caption):
    """Upload sur YouTube Shorts via l'API YouTube Data v3."""
    if not config.YOUTUBE_UPLOAD_ENABLED:
        logger.info("YouTube upload desactive.")
        return {"status": "skipped", "reason": "disabled"}

    if not os.path.isfile(config.YOUTUBE_CLIENT_SECRETS):
        logger.warning(f"client_secrets.json introuvable : {config.YOUTUBE_CLIENT_SECRETS}")
        return {"status": "error", "reason": "client_secrets_missing"}

    try:
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

        creds = None
        if os.path.isfile(config.YOUTUBE_TOKEN_PATH):
            creds = Credentials.from_authorized_user_file(config.YOUTUBE_TOKEN_PATH, SCOPES)

        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                from google.auth.transport.requests import Request
                creds.refresh(Request())
            else:
                flow = InstalledAppFlow.from_client_secrets_file(
                    config.YOUTUBE_CLIENT_SECRETS, SCOPES
                )
                creds = flow.run_local_server(port=0)

            with open(config.YOUTUBE_TOKEN_PATH, "w") as f:
                f.write(creds.to_json())

        youtube = build("youtube", "v3", credentials=creds)

        body = {
            "snippet": {
                "title": title[:100],
                "description": caption,
                "categoryId": "22",  # People & Blogs
            },
            "status": {
                "privacyStatus": "public",
                "selfDeclaredMadeForKids": False,
            },
        }

        media = MediaFileUpload(video_path, mimetype="video/mp4", resumable=True)
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )

        response = request.execute()
        video_id = response.get("id", "")
        logger.info(f"YouTube : upload reussi (id={video_id}).")
        return {"status": "success", "video_id": video_id}

    except ImportError as e:
        logger.warning(f"Dependance YouTube manquante : {e}")
        return {"status": "error", "reason": "package_missing"}
    except Exception as e:
        logger.error(f"YouTube upload echoue : {e}")
        return {"status": "error", "reason": str(e)}


def _upload_instagram(video_path, caption):
    """Upload sur Instagram Reels via instagrapi."""
    if not config.INSTAGRAM_UPLOAD_ENABLED:
        logger.info("Instagram upload desactive.")
        return {"status": "skipped", "reason": "disabled"}

    if not config.INSTAGRAM_USERNAME or not config.INSTAGRAM_PASSWORD:
        logger.warning("Identifiants Instagram non configures.")
        return {"status": "error", "reason": "credentials_missing"}

    try:
        from instagrapi import Client

        cl = Client()
        cl.login(config.INSTAGRAM_USERNAME, config.INSTAGRAM_PASSWORD)

        media = cl.clip_upload(
            video_path,
            caption=caption[:2200],
        )
        logger.info(f"Instagram : upload reussi (media_id={media.pk}).")
        return {"status": "success", "media_id": str(media.pk)}

    except ImportError:
        logger.warning("instagrapi non installe.")
        return {"status": "error", "reason": "package_missing"}
    except Exception as e:
        logger.error(f"Instagram upload echoue : {e}")
        return {"status": "error", "reason": str(e)}


def upload_video(ctx):
    """
    Upload la video finale sur toutes les plateformes activees.

    Args:
        ctx: PipelineContext avec assembled_video

    Returns:
        dict avec les resultats par plateforme
    """
    video_path = ctx.assembled_video
    if not video_path or not os.path.isfile(video_path):
        raise FileNotFoundError(f"Video finale introuvable : {video_path}")

    title = ctx.script_title or f"Video {ctx.niche_name}"
    caption = _build_caption(ctx)

    results = {}

    logger.info("Upload TikTok...")
    results["tiktok"] = _upload_tiktok(video_path, title, caption)

    logger.info("Upload YouTube Shorts...")
    results["youtube"] = _upload_youtube(video_path, title, caption)

    logger.info("Upload Instagram Reels...")
    results["instagram"] = _upload_instagram(video_path, caption)

    # Resume
    for platform, result in results.items():
        status = result.get("status", "unknown")
        logger.info(f"  {platform}: {status}")

    return results
