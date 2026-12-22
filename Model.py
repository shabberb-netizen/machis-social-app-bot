import os

TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip()
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "imagen-3.0-generate-002").strip()


def get_model_config() -> dict:
    return {
        "text_model": TEXT_MODEL,
        "image_model": IMAGE_MODEL,
    }
