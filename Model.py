import os

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image").strip()


def get_model_config() -> dict:
    return {
        "text_model": TEXT_MODEL,
        "image_model": IMAGE_MODEL,
    }
