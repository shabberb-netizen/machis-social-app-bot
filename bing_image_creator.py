import io
import os
import random
import string
import time
from urllib.parse import urlparse, urlunparse
import requests
from google.genai import types
from PIL import Image as PILImage

try:
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.common.exceptions import TimeoutException
    from seleniumbase import Driver
    SELENIUM_AVAILABLE = True
except Exception as exc:
    print(f"Warning: Selenium/SeleniumBase unavailable ({exc}). Using Gemini fallback.")
    Keys = By = WebDriverWait = EC = TimeoutException = Driver = None
    SELENIUM_AVAILABLE = False

try:
    import piexif
    PIEXIF_AVAILABLE = True
except Exception:
    piexif = None
    PIEXIF_AVAILABLE = False


def print_colored_text(text, color, bold=True):
    color_mapping = {
        "black": "\033[30m",
        "blue": "\033[34m",
        "red": "\033[31m",
        "yellow": "\033[33m",
        "green": "\033[32m",
    }
    color_code = color_mapping.get(str(color).lower(), "")
    if bold:
        color_code += "\033[1m"
    print(f"{color_code}{text}\033[0m")


class BingImageCreator:
    def __init__(self, prompts, cookie_value=None, save_folder="images"):
        self.prompts = prompts if isinstance(prompts, list) else [prompts]
        self.cookie_value = cookie_value
        self.save_folder = save_folder
        self.current_prompt = ""
        self.driver = Driver(headless2=True, no_sandbox=True) if SELENIUM_AVAILABLE else None

    def set_prompts(self, new_prompts):
        self.prompts = new_prompts if isinstance(new_prompts, list) else [new_prompts]

    def set_save_folder(self, new_save_folder):
        self.save_folder = new_save_folder

    def navigate_to_bing_create_page(self):
        if self.driver:
            self.driver.get("https://www.bing.com/images/create")

    def set_cookie(self):
        if self.driver and self.cookie_value:
            self.driver.add_cookie({"name": "_U", "value": self.cookie_value})

    def enter_prompt(self, prompt):
        if not self.driver:
            return
        try:
            search_box = self.driver.find_element("id", "sb_form_q")
            search_box.clear()
            formatted_prompt = prompt.replace("\n", ",").strip()
            search_box.send_keys(formatted_prompt[:480])
            time.sleep(3)
            search_box.send_keys(Keys.RETURN)
            time.sleep(1)
        except Exception as e:
            print(f"Error: {e}")

    def wait_for_loader(self):
        if not self.driver:
            return False
        time.sleep(3)
        try:
            if self.driver.find_elements(By.CLASS_NAME, "block_icon"):
                raise Exception("Prompt is blocked")
            wait = WebDriverWait(self.driver, 30)
            wait.until(EC.presence_of_element_located((By.ID, "giloader")))
            wait.until(EC.invisibility_of_element_located((By.ID, "giloader")))
            time.sleep(3)
            return True
        except Exception as e:
            print(f"Error: {e}")
            return False

    def refresh_and_recheck(self, timeout=10):
        if not self.driver:
            return False
        self.driver.refresh()
        time.sleep(3)
        try:
            WebDriverWait(self.driver, timeout).until_not(
                EC.presence_of_element_located((By.CSS_SELECTOR, '#girrcc > div:first-child.girr_blocked'))
            )
            return True
        except Exception as e:
            print(f"Error: {e}")
            return False

    @staticmethod
    def remove_middle_text(text, max_length, indicator="___"):
        if len(text) > max_length:
            excess_chars = len(text) - max_length
            chars_to_remove = (excess_chars + 1) // 2
            start_index = (len(text) - max_length - chars_to_remove) // 2
            end_index = start_index + max_length
            text = text[:start_index] + indicator + text[end_index:]
        return text

    @classmethod
    def sanitize_filename(cls, filename):
        valid_chars = set(f"-_.() {string.ascii_letters}{string.digits}")
        sanitized = "".join(c if c in valid_chars else "_" for c in (filename or ""))
        sanitized = cls.remove_middle_text(sanitized, 196).strip("_")[-196:]
        if not sanitized:
            rand = "".join(random.choices(string.ascii_letters + string.digits, k=8))
            sanitized = f"unnamed_{rand}"
        return sanitized

    @staticmethod
    def generate_random_string():
        return "".join(random.choices(string.ascii_letters + string.digits, k=3))

    def download_images(self):
        if not self.driver:
            return
        try:
            image_elements = self.driver.find_elements(By.CSS_SELECTOR, ".img_cont .mimg")
            if not image_elements:
                return
            os.makedirs(self.save_folder, exist_ok=True)
            random_string = self.generate_random_string()
            for element in image_elements:
                url = element.get_attribute("src")
                if not url:
                    continue
                sanitized_alt = self.sanitize_filename(element.get_attribute("alt"))
                parsed = urlparse(url)
                new_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, "", ""))
                new_url += "?pid=ImgGn"
                resp = requests.get(new_url, timeout=30)
                file_path = os.path.join(self.save_folder, f"{sanitized_alt}_{random_string}.jpg")
                with open(file_path, "wb") as f:
                    f.write(resp.content)
                self.add_description_to_image(file_path, self.current_prompt)
        except Exception as e:
            print(f"Error: {e}")

    @staticmethod
    def add_description_to_image(file_path, description):
        if not PIEXIF_AVAILABLE:
            return
        try:
            img = PILImage.open(file_path)
            exif_bytes = img.info.get("exif")
            if exif_bytes:
                exif_dict = piexif.load(exif_bytes)
                exif_dict["0th"][piexif.ImageIFD.ImageDescription] = description
                img.save(file_path, exif=piexif.dump(exif_dict))
            img.close()
        except Exception as e:
            print(f"EXIF warning: {e}")

    def run(self):
        if not self.driver:
            print("Selenium/SeleniumBase not installed; skipping Bing browser run.")
            return
        try:
            for prompt in self.prompts:
                self.current_prompt = prompt
                self.navigate_to_bing_create_page()
                self.set_cookie()
                self.driver.refresh()
                self.enter_prompt(prompt)
                if self.wait_for_loader() or self.refresh_and_recheck():
                    self.download_images()
        finally:
            self.driver.quit()


def to_telegram_photo(image_bytes: bytes) -> io.BytesIO:
    bio = io.BytesIO(image_bytes)
    bio.name = "output.jpg"
    return bio


def _extract_inline_image(resp) -> bytes | None:
    for cand in getattr(resp, "candidates", None) or []:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                return inline.data
    return None


def generate_image_bytes(
    client,
    image_model: str,
    text_model: str,
    prompt: str,
    reference_bytes: bytes | None = None,
) -> tuple[bytes | None, str]:
    if client is None:
        return None, "Missing GEMINI_API_KEY"

    if reference_bytes:
        try:
            resp = client.models.generate_content(
                model=text_model,
                contents=[
                    types.Part.from_bytes(data=reference_bytes, mime_type="image/jpeg"),
                    prompt or "Edit this image cleanly while keeping identity identical.",
                ],
                config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
            )
            data = _extract_inline_image(resp)
            if data:
                return data, f"{text_model} (edit)"
        except Exception as exc:
            print(f"Image edit error: {exc}")

    try:
        res = client.models.generate_images(
            model=image_model,
            prompt=prompt,
            config=types.GenerateImagesConfig(number_of_images=1),
        )
        if res.generated_images:
            return res.generated_images[0].image.image_bytes, image_model
    except Exception as exc:
        print(f"generate_images error: {exc}")

    return None, image_model
