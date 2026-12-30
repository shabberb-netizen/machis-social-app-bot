"""Clean, robust Stability AI image generation bot."""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Optional

import requests

logger = logging.getLogger(__name__)

STABILITY_ENDPOINTS: dict[str, str] = {
    "core": "https://api.stability.ai/v2beta/stable-image/generate/core",
    "ultra": "https://api.stability.ai/v2beta/stable-image/generate/ultra",
    "sd3": "https://api.stability.ai/v2beta/stable-image/generate/sd3",
}

VALID_ASPECT_RATIOS = (
    "21:9",
    "16:9",
    "3:2",
    "5:4",
    "1:1",
    "4:5",
    "2:3",
    "9:16",
    "9:21",
)
VALID_OUTPUT_FORMATS = ("png", "jpeg", "webp")
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}

DEFAULT_ENDPOINT = "core"
DEFAULT_OUTPUT_DIR = Path("output")
DEFAULT_TIMEOUT_SECONDS = 60
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 2.0


class StabilityError(RuntimeError):
    """Base exception for Stability AI client errors."""


class StabilityAuthError(StabilityError):
    """Raised when authentication or authorization fails (HTTP 401/403)."""


class StabilityRateLimitError(StabilityError):
    """Raised when the API rate limit is exceeded (HTTP 429)."""


class StabilityValidationError(StabilityError):
    """Raised when request parameters or API inputs are invalid (HTTP 400/422)."""


class StabilityContentFilterError(StabilityError):
    """Raised when the generated image is blocked by content moderation."""


class StabilityAPIError(StabilityError):
    """Raised for unexpected Stability AI API or network failures."""

    def __init__(self, message: str, status_code: Optional[int] = None) -&gt; None:
        super().__init__(message)
        self.status_code = status_code


def _extract_error_message(response: requests.Response) -&gt; str:
    """Extract a readable error message from a Stability AI HTTP response."""
    try:
        payload = response.json()
        if isinstance(payload, dict):
            errors = payload.get("errors")
            if isinstance(errors, list) and errors:
                return "; ".join(str(item) for item in errors)
            message = payload.get("message") or payload.get("name")
            if message:
                return str(message)
    except ValueError:
        pass
    text = response.text.strip()
    return text[:500] if text else f"HTTP {response.status_code}"


class ImageBot:
    """Client wrapper for generating images via Stability AI v2beta APIs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        output_dir: Path = DEFAULT_OUTPUT_DIR,
    ) -&gt; None:
        resolved_key = (api_key or os.getenv("STABILITY_API_KEY") or "").strip()
        if not resolved_key:
            raise StabilityAuthError(
                "Stability AI API key is required. Set STABILITY_API_KEY or pass api_key."
            )
        if endpoint not in STABILITY_ENDPOINTS:
            valid = ", ".join(STABILITY_ENDPOINTS)
            raise StabilityValidationError(
                f"Unsupported endpoint '{endpoint}'. Choose one of: {valid}."
            )
        if timeout &lt;= 0:
            raise StabilityValidationError("timeout must be a positive integer.")
        if max_retries &lt; 0:
            raise StabilityValidationError("max_retries cannot be negative.")
        if backoff_seconds &lt; 0:
            raise StabilityValidationError("backoff_seconds cannot be negative.")

        self.api_key = resolved_key
        self.endpoint = endpoint
        self.endpoint_url = STABILITY_ENDPOINTS[endpoint]
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.output_dir = Path(output_dir)

        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "image/*",
            }
        )

    def __enter__(self) -&gt; ImageBot:
        return self

    def __exit__(self, exc_type, exc, tb) -&gt; None:
        self.close()

    def close(self) -&gt; None:
        """Close the underlying HTTP session."""
        self.session.close()

    def _compute_retry_delay(self, response: Optional[requests.Response], attempt: int) -&gt; float:
        """Compute retry delay using Retry-After when available, else exponential backoff."""
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    return max(0.0, float(retry_after))
                except ValueError:
                    pass
        return self.backoff_seconds * (2 ** attempt)

    def _raise_for_response(self, response: requests.Response) -&gt; None:
        """Map non-200 HTTP responses to typed Stability AI exceptions."""
        status = response.status_code
        detail = _extract_error_message(response)
        if status in (401, 403):
            raise StabilityAuthError(f"Authentication failed ({status}): {detail}")
        if status == 429:
            raise StabilityRateLimitError(f"Rate limit exceeded (429): {detail}")
        if status in (400, 413, 422):
            raise StabilityValidationError(f"Invalid request ({status}): {detail}")
        raise StabilityAPIError(f"Stability AI request failed ({status}): {detail}", status_code=status)

    def _post_with_retries(self, data: dict[str, str]) -&gt; requests.Response:
        """POST generation payload with retry handling for transient failures."""
        last_error: Optional[Exception] = None

        for attempt in range(self.max_retries + 1):
            response: Optional[requests.Response] = None
            try:
                logger.info(
                    "Sending Stability AI request (%s), attempt %d/%d.",
                    self.endpoint,
                    attempt + 1,
                    self.max_retries + 1,
                )
                response = self.session.post(
                    self.endpoint_url,
                    files={"none": ("", b"")},
                    data=data,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                last_error = exc
                if attempt &gt;= self.max_retries:
                    break
                delay = self._compute_retry_delay(None, attempt)
                logger.warning("Network error (%s); retrying in %.1fs.", exc, delay)
                time.sleep(delay)
                continue

            if response.status_code == 200:
                finish_reason = response.headers.get("finish-reason", "").upper()
                if finish_reason == "CONTENT_FILTERED":
                    raise StabilityContentFilterError(
                        "Generated image was blocked by Stability AI content moderation."
                    )
                if not response.content:
                    raise StabilityAPIError(
                        "Stability AI returned HTTP 200 with an empty response body.",
                        status_code=200,
                    )
                return response

            if response.status_code in RETRYABLE_STATUS_CODES and attempt &lt; self.max_retries:
                delay = self._compute_retry_delay(response, attempt)
                logger.warning(
                    "Transient HTTP %d from Stability AI; retrying in %.1fs.",
                    response.status_code,
                    delay,
                )
                time.sleep(delay)
                continue

            self._raise_for_response(response)

        raise StabilityAPIError(f"Stability AI request failed after retries: {last_error}")

    def _resolve_output_path(self, output_format: str, output_path: Optional[Path]) -&gt; Path:
        """Resolve and create the parent directory for the output image file."""
        if output_path is None:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            suffix = uuid.uuid4().hex[:8]
            return self.output_dir / f"generated_{timestamp}_{suffix}.{output_format}"

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        return destination

    def generate_image(
        self,
        prompt: str,
        *,
        negative_prompt: Optional[str] = None,
        aspect_ratio: str = "1:1",
        output_format: str = "png",
        style_preset: Optional[str] = None,
        seed: Optional[int] = None,
        output_path: Optional[Path] = None,
    ) -&gt; Path:
        """Generate an image from a text prompt and save it atomically to disk."""
        cleaned_prompt = (prompt or "").strip()
        if not cleaned_prompt:
            raise StabilityValidationError("Prompt must be a non-empty string.")
        if aspect_ratio not in VALID_ASPECT_RATIOS:
            valid = ", ".join(VALID_ASPECT_RATIOS)
            raise StabilityValidationError(
                f"Invalid aspect_ratio '{aspect_ratio}'. Choose one of: {valid}."
            )
        if output_format not in VALID_OUTPUT_FORMATS:
            valid = ", ".join(VALID_OUTPUT_FORMATS)
            raise StabilityValidationError(
                f"Invalid output_format '{output_format}'. Choose one of: {valid}."
            )
        if seed is not None and not (0 &lt;= seed &lt;= 4294967294):
            raise StabilityValidationError("seed must be between 0 and 4294967294.")

        data: dict[str, str] = {
            "prompt": cleaned_prompt,
            "aspect_ratio": aspect_ratio,
            "output_format": output_format,
        }
        if negative_prompt and negative_prompt.strip():
            data["negative_prompt"] = negative_prompt.strip()
        if style_preset and style_preset.strip():
            data["style_preset"] = style_preset.strip()
        if seed is not None:
            data["seed"] = str(seed)

        response = self._post_with_retries(data)
        destination = self._resolve_output_path(output_format, output_path)
        temp_path = destination.with_suffix(f"{destination.suffix}.tmp")
        try:
            temp_path.write_bytes(response.content)
            temp_path.replace(destination)
        except OSError as exc:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise StabilityError(f"Failed to save image to '{destination}': {exc}") from exc

        logger.info("Saved generated image to %s (%d bytes)", destination, len(response.content))
        return destination


def parse_args(argv: Optional[list[str]] = None) -&gt; argparse.Namespace:
    """Parse command-line arguments for the Stability AI image bot."""
    parser = argparse.ArgumentParser(description="Generate images with Stability AI.")
    parser.add_argument("prompt", help="Text prompt describing the image to generate.")
    parser.add_argument(
        "--endpoint",
        default=DEFAULT_ENDPOINT,
        choices=tuple(STABILITY_ENDPOINTS.keys()),
        help="Stability AI generation endpoint.",
    )
    parser.add_argument(
        "--negative-prompt",
        default=None,
        help="Optional prompt describing elements to exclude.",
    )
    parser.add_argument(
        "--aspect-ratio",
        default="1:1",
        choices=VALID_ASPECT_RATIOS,
        help="Output aspect ratio.",
    )
    parser.add_argument(
        "--output-format",
        default="png",
        choices=VALID_OUTPUT_FORMATS,
        help="Output image format.",
    )
    parser.add_argument(
        "--style-preset",
        default=None,
        help="Optional Stability AI style preset.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help="Optional deterministic seed (0 to 4294967294).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional explicit output file path.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for auto-named output images.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Request timeout in seconds.",
    )
    parser.add_argument(
        "--retries",
        type=int,
        default=DEFAULT_MAX_RETRIES,
        help="Maximum retries for transient network/API errors.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -&gt; int:
    """CLI entry point."""
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        with ImageBot(
            endpoint=args.endpoint,
            timeout=args.timeout,
            max_retries=args.retries,
            output_dir=args.output_dir,
        ) as bot:
            saved_path = bot.generate_image(
                prompt=args.prompt,
                negative_prompt=args.negative_prompt,
                aspect_ratio=args.aspect_ratio,
                output_format=args.output_format,
                style_preset=args.style_preset,
                seed=args.seed,
                output_path=args.output,
            )
        print(saved_path)
        return 0
    except StabilityError as exc:
        logger.error("Image generation failed: %s", exc)
        return 1
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.exception("Unexpected error: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())

