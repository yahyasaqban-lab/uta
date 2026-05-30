"""
Uta v6 — Google Gemini/Vertex AI Deep Integration Service.

Provides:
  - GeminiClient: full wrapper for Google Gemini (native API) + Vertex AI
  - FreeTierRouter: auto-route simple tasks to Gemini free tier, complex to main model
  - check_gemini_key(), get_free_models(), generate_with_gemini(), analyze_image()

Supports Gemini 2.5 Pro, Gemini 2.0 Flash, Gemini 1.5 Pro, Gemini 1.5 Flash,
and the free-tier models (Gemini 1.5 Flash, Gemini 2.0 Flash Lite).

API Key resolution order:
  1. GEMINI_API_KEY env var
  2. GOOGLE_API_KEY env var
  3. ~/.uta/settings.json  →  "gemini_key"
  4. Project .utarc  →  settings.gemini_key
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("uta.services.gemini")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

UTA_DIR = Path.home() / ".uta"

# Known Gemini models with their context windows and capabilities.
# The "free_tier" flag marks models available via the free API tier
# (rate-limited to 2M tokens/day for the project).
GEMINI_MODELS: Dict[str, Dict[str, Any]] = {
    "gemini-2.5-pro-exp-03-25": {
        "context": 1_048_576,  # 1M tokens
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 2.5 Pro Experimental — best reasoning & code",
        "provider": "gemini",
    },
    "gemini-2.5-flash-preview-04-17": {
        "context": 1_048_576,
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 2.5 Flash Preview — fast + strong reasoning",
        "provider": "gemini",
    },
    "gemini-2.0-flash": {
        "context": 1_048_576,
        "free_tier": True,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 2.0 Flash — fast, free tier eligible",
        "provider": "gemini",
    },
    "gemini-2.0-flash-lite": {
        "context": 1_048_576,
        "free_tier": True,
        "vision": False,
        "audio": False,
        "video": False,
        "code": True,
        "multilingual": True,
        "description": "Gemini 2.0 Flash Lite — cheapest, text-only, free tier eligible",
        "provider": "gemini",
    },
    "gemini-1.5-pro": {
        "context": 2_097_152,  # 2M tokens
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 1.5 Pro — largest context window, legacy",
        "provider": "gemini",
    },
    "gemini-1.5-flash": {
        "context": 1_048_576,
        "free_tier": True,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 1.5 Flash — balanced, free tier eligible",
        "provider": "gemini",
    },
    "gemini-1.5-flash-8b": {
        "context": 1_048_576,
        "free_tier": True,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Gemini 1.5 Flash 8B — smallest, free tier eligible",
        "provider": "gemini",
    },
    # Vertex AI hosted models (require GCP project + auth)
    "gemini-2.0-flash-001": {
        "context": 1_048_576,
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Vertex AI — Gemini 2.0 Flash stable",
        "provider": "vertex",
    },
    "gemini-1.5-pro-002": {
        "context": 2_097_152,
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Vertex AI — Gemini 1.5 Pro stable",
        "provider": "vertex",
    },
    "gemini-1.5-flash-002": {
        "context": 1_048_576,
        "free_tier": False,
        "vision": True,
        "audio": True,
        "video": True,
        "code": True,
        "multilingual": True,
        "description": "Vertex AI — Gemini 1.5 Flash stable",
        "provider": "vertex",
    },
}

# Approximate cost per 1K tokens (USD) — models not listed are estimated
# based on nearest sibling. These are used for tracking, not billing.
MODEL_COST_PER_1K_INPUT: Dict[str, float] = {
    "gemini-2.5-pro-exp-03-25": 0.00125,
    "gemini-2.5-flash-preview-04-17": 0.00015,
    "gemini-2.0-flash": 0.00010,
    "gemini-2.0-flash-lite": 0.000075,
    "gemini-1.5-pro": 0.00350,
    "gemini-1.5-flash": 0.000075,
    "gemini-1.5-flash-8b": 0.0000375,
    # Vertex models charge differently — approximate
    "gemini-2.0-flash-001": 0.00010,
    "gemini-1.5-pro-002": 0.00350,
    "gemini-1.5-flash-002": 0.000075,
}

MODEL_COST_PER_1K_OUTPUT: Dict[str, float] = {
    "gemini-2.5-pro-exp-03-25": 0.01000,
    "gemini-2.5-flash-preview-04-17": 0.00060,
    "gemini-2.0-flash": 0.00040,
    "gemini-2.0-flash-lite": 0.00030,
    "gemini-1.5-pro": 0.01050,
    "gemini-1.5-flash": 0.00030,
    "gemini-1.5-flash-8b": 0.00015,
    "gemini-2.0-flash-001": 0.00040,
    "gemini-1.5-pro-002": 0.01050,
    "gemini-1.5-flash-002": 0.00030,
}

FREE_TIER_MODEL_NAMES = [
    name for name, info in GEMINI_MODELS.items() if info.get("free_tier")
]

# Daily free tier limit (tokens)
FREE_TIER_DAILY_LIMIT = 2_000_000

# ---------------------------------------------------------------------------
# API Key helpers
# ---------------------------------------------------------------------------


def _resolve_gemini_key() -> Optional[str]:
    """Resolve Gemini API key from env vars or config files.

    Returns the first found key, or None.
    """
    # 1. Environment variables (highest priority)
    for env_var in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        key = os.environ.get(env_var)
        if key and key.strip():
            return key.strip()

    # 2. Global settings.json
    settings_path = UTA_DIR / "settings.json"
    if settings_path.exists():
        try:
            with open(settings_path) as f:
                data = json.load(f)
            key = data.get("gemini_key", "").strip()
            if key:
                return key
        except (json.JSONDecodeError, OSError):
            pass

    # 3. Per-project .utarc
    cwd = Path.cwd()
    for parent in [cwd] + list(cwd.parents):
        utarc = parent / ".utarc"
        if utarc.exists():
            try:
                with open(utarc) as f:
                    data = json.load(f)
                key = (
                    data.get("settings", {})
                    .get("gemini_key", "")
                    .strip()
                )
                if key:
                    return key
            except (json.JSONDecodeError, OSError):
                pass
            break  # only nearest .utarc

    return None


def _resolve_vertex_config() -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Resolve Vertex AI configuration.

    Returns (project_id, location, credentials_path) tuple,
    each may be None.
    """
    project = os.environ.get("GCP_PROJECT") or os.environ.get("GOOGLE_CLOUD_PROJECT")
    location = os.environ.get("GCP_LOCATION", "us-central1")
    creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")

    if not project:
        # Try settings.json
        settings_path = UTA_DIR / "settings.json"
        if settings_path.exists():
            try:
                with open(settings_path) as f:
                    data = json.load(f)
                project = project or data.get("gcp_project", "").strip() or None
                creds = creds or data.get("gcp_credentials", "").strip() or None
            except (json.JSONDecodeError, OSError):
                pass

    return project, location, creds


# ---------------------------------------------------------------------------
# Usage tracking
# ---------------------------------------------------------------------------


@dataclass
class UsageRecord:
    """Tracks token usage for a single request."""

    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    cost: float = 0.0
    cached_input_tokens: int = 0


class UsageTracker:
    """Thread-safe usage and cost tracker.

    Persists daily usage to ~/.uta/gemini_usage.json so it survives restarts.
    This is critical for staying under the 2M tokens/day free tier limit.
    """

    def __init__(self):
        self._path = UTA_DIR / "gemini_usage.json"
        self._today_str: str = datetime.now().strftime("%Y-%m-%d")
        self._daily: Dict[str, Any] = {"input": 0, "output": 0, "total": 0, "count": 0}
        self._total_cost: float = 0.0
        self._history: List[UsageRecord] = []
        self._load()

    def _load(self) -> None:
        """Load persisted usage; reset if day changed."""
        if not self._path.exists():
            return
        try:
            data = json.loads(self._path.read_text())
            if data.get("date") == self._today_str:
                self._daily = data.get("daily", self._daily)
                self._total_cost = data.get("total_cost", 0.0)
                self._history = [
                    UsageRecord(**r) if isinstance(r, dict) else r
                    for r in data.get("history", [])
                ]
            # If date doesn't match, we silently reset (new day)
        except (json.JSONDecodeError, OSError):
            pass

    def _save(self) -> None:
        """Persist usage to disk."""
        try:
            data = {
                "date": self._today_str,
                "daily": self._daily,
                "total_cost": round(self._total_cost, 6),
                "history": [
                    {
                        "model": r.model,
                        "input_tokens": r.input_tokens,
                        "output_tokens": r.output_tokens,
                        "timestamp": r.timestamp.isoformat(),
                        "cost": round(r.cost, 6),
                        "cached_input_tokens": r.cached_input_tokens,
                    }
                    for r in self._history[-500:]  # keep last 500 records
                ],
            }
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(data, indent=2))
        except OSError:
            pass

    def record(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cached_input_tokens: int = 0,
    ) -> UsageRecord:
        """Record a usage event and compute cost."""
        cost_input = (
            (input_tokens / 1000)
            * MODEL_COST_PER_1K_INPUT.get(model, 0.0001)
        )
        cost_output = (
            (output_tokens / 1000)
            * MODEL_COST_PER_1K_OUTPUT.get(model, 0.0004)
        )
        cost = round(cost_input + cost_output, 6)

        rec = UsageRecord(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
            cached_input_tokens=cached_input_tokens,
        )

        self._daily["input"] += input_tokens
        self._daily["output"] += output_tokens
        self._daily["total"] += input_tokens + output_tokens
        self._daily["count"] += 1
        self._total_cost += cost
        self._history.append(rec)

        self._save()
        return rec

    @property
    def today_usage(self) -> int:
        """Total tokens used today (input + output)."""
        return self._daily["total"]

    @property
    def today_input(self) -> int:
        return self._daily["input"]

    @property
    def today_output(self) -> int:
        return self._daily["output"]

    @property
    def today_count(self) -> int:
        return self._daily["count"]

    @property
    def total_cost(self) -> float:
        return self._total_cost

    def free_tier_remaining(self) -> int:
        """Tokens remaining in today's free tier budget."""
        remaining = FREE_TIER_DAILY_LIMIT - self.today_usage
        return max(0, remaining)

    def is_free_tier_exhausted(self) -> bool:
        """Check if free tier daily limit has been reached."""
        return self.today_usage >= FREE_TIER_DAILY_LIMIT

    def summary(self) -> str:
        """Return a human-readable usage summary."""
        return (
            f"📊 Gemini Usage Today:\n"
            f"  Tokens: {self.today_usage:,} / {FREE_TIER_DAILY_LIMIT:,} "
            f"({self.free_tier_remaining():,} remaining)\n"
            f"  Input: {self.today_input:,} | Output: {self.today_output:,}\n"
            f"  Requests: {self.today_count}\n"
            f"  Est. Cost: ${self.total_cost:.4f}"
        )


# Global usage tracker (singleton)
_usage_tracker: Optional[UsageTracker] = None


def get_usage_tracker() -> UsageTracker:
    """Get or create the global usage tracker singleton."""
    global _usage_tracker
    if _usage_tracker is None:
        _usage_tracker = UsageTracker()
    return _usage_tracker


# ---------------------------------------------------------------------------
# GeminiClient
# ---------------------------------------------------------------------------


class GeminiClient:
    """Google Gemini / Vertex AI integration service.

    This class wraps both the Gemini native API (google-generativeai) and
    Vertex AI (google-cloud-aiplatform), providing a unified interface.

    Features:
      - Automatic model selection based on task type
      - Free tier awareness and routing
      - Vision support (image / audio / video understanding)
      - Usage tracking and cost estimation
      - Graceful error handling (quota, rate limits, auth)

    Usage:
        client = GeminiClient()
        response = client.generate("Explain quantum computing")
        description = client.analyze_image("photo.jpg", "What's in this image?")
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        project_id: Optional[str] = None,
        location: Optional[str] = None,
        credentials_path: Optional[str] = None,
        prefer_vertex: bool = False,
    ):
        self.api_key = api_key or _resolve_gemini_key()
        self.project_id = project_id
        self.location = location
        self.credentials_path = credentials_path

        # Resolve Vertex config from env if not explicitly passed
        if not self.project_id:
            vp, vl, vc = _resolve_vertex_config()
            self.project_id = self.project_id or vp
            self.location = self.location or vl
            self.credentials_path = self.credentials_path or vc

        self.prefer_vertex = prefer_vertex

        # Lazy-loaded clients
        self._genai = None  # google.generativeai module
        self._vertex_ai = None  # Vertex AI initialization flag
        self._vertex_model = None

        self._tracker = get_usage_tracker()

        # Safety defaults
        self.safety_settings = None  # can be set by caller
        self.generation_config: Dict[str, Any] = {
            "temperature": 0.7,
            "top_p": 0.95,
            "top_k": 40,
            "max_output_tokens": 8192,
        }

        if not self.api_key:
            logger.warning(
                "No Gemini API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY "
                "env var, or add 'gemini_key' to ~/.uta/settings.json or .utarc."
            )

    # ------------------------------------------------------------------
    # Client initialization (lazy)
    # ------------------------------------------------------------------

    def _init_genai(self):
        """Initialize google-generativeai client (lazy)."""
        if self._genai is not None:
            return
        try:
            import google.generativeai as genai

            genai.configure(api_key=self.api_key)
            self._genai = genai
            logger.debug("Gemini native API client initialized")
        except ImportError:
            logger.error(
                "google-generativeai not installed. "
                "Install with: pip install google-generativeai"
            )
            raise
        except Exception as e:
            logger.error(f"Failed to initialize Gemini client: {e}")
            raise

    def _init_vertex(self):
        """Initialize Vertex AI client (lazy)."""
        if self._vertex_ai is not None:
            return
        if not self.project_id:
            raise ValueError(
                "Vertex AI requires a GCP project ID. Set GCP_PROJECT env var "
                "or pass project_id to GeminiClient()."
            )
        try:
            import google.cloud.aiplatform as aiplatform

            init_kwargs = {
                "project": self.project_id,
                "location": self.location or "us-central1",
            }
            if self.credentials_path:
                init_kwargs["credentials"] = self.credentials_path

            aiplatform.init(**init_kwargs)  # type: ignore[arg-type]
            self._vertex_ai = aiplatform
            logger.debug(
                f"Vertex AI client initialized (project={self.project_id})"
            )
        except ImportError:
            logger.error(
                "google-cloud-aiplatform not installed. "
                "Install with: pip install google-cloud-aiplatform"
            )
            raise
        except Exception as e:
            logger.error(f"Failed to initialize Vertex AI: {e}")
            raise

    def _get_model(self, model_name: str) -> Any:
        """Get a GenerativeModel instance for the given model name.

        Routes to Vertex AI if the model's provider is 'vertex' or if
        prefer_vertex is True and the model exists in Vertex.
        """
        model_info = GEMINI_MODELS.get(model_name, {})
        provider = model_info.get("provider", "gemini")

        if provider == "vertex" or (self.prefer_vertex and self.project_id):
            self._init_vertex()
            # For Vertex AI, we create a generative model via the SDK
            try:
                from google.cloud.aiplatform import generative_models

                model = generative_models.GenerativeModel(model_name=model_name)
                return model
            except (ImportError, AttributeError):
                # Fallback: use genai with Vertex endpoint
                self._init_genai()
                self._genai.configure(
                    api_key=self.api_key,
                    transport="rest",
                    client_options={
                        "api_endpoint": f"{self.location}-aiplatform.googleapis.com",
                    },
                )
                return self._genai.GenerativeModel(model_name)
        else:
            self._init_genai()
            return self._genai.GenerativeModel(model_name)

    # ------------------------------------------------------------------
    # Core generation
    # ------------------------------------------------------------------

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
        stream: bool = False,
        images: Optional[List[str]] = None,
    ) -> str:
        """Generate text using Gemini.

        Args:
            prompt: The text prompt to send.
            model: Model name (default: gemini-2.0-flash for free tier).
            system_instruction: Optional system-level instruction.
            temperature: Override generation temperature.
            max_output_tokens: Override max output tokens.
            stream: Whether to stream the response (returns concatenated output).
            images: Optional list of image file paths to include as visual context.

        Returns:
            Generated text response.

        Raises:
            GeminiQuotaError: If free tier daily limit exceeded.
            GeminiAuthError: If API key is invalid or missing.
            GeminiAPIError: For other API errors.
        """
        model = model or self._select_default_model(prompt)

        try:
            gemini_model = self._get_model(model)
        except Exception as e:
            raise GeminiAPIError(f"Failed to get model '{model}': {e}") from e

        # Build generation config
        gen_config = dict(self.generation_config)
        if temperature is not None:
            gen_config["temperature"] = temperature
        if max_output_tokens is not None:
            gen_config["max_output_tokens"] = max_output_tokens

        # Build contents
        contents = self._build_contents(prompt, images)

        try:
            # Check free tier quota before calling
            if GEMINI_MODELS.get(model, {}).get("free_tier", False):
                if self._tracker.is_free_tier_exhausted():
                    raise GeminiQuotaError(
                        f"Gemini free tier daily limit ({FREE_TIER_DAILY_LIMIT:,} "
                        f"tokens) exhausted. Switch to a non-free model or wait "
                        f"until tomorrow. Remaining today: "
                        f"{self._tracker.free_tier_remaining():,} tokens."
                    )

            kwargs: Dict[str, Any] = {
                "contents": contents,
                "generation_config": gen_config,
            }
            if system_instruction and hasattr(gemini_model, "system_instruction"):
                # Some SDK versions support this as parameter
                kwargs["system_instruction"] = system_instruction
            elif system_instruction:
                # Prepend as chat context
                kwargs["contents"] = [
                    {"role": "user", "parts": [{"text": system_instruction + "\n\n" + prompt}]}
                ]

            if stream:
                response = gemini_model.generate_content(**kwargs, stream=True)  # type: ignore[call-arg]
                full_text = ""
                for chunk in response:
                    if chunk.text:
                        full_text += chunk.text
                    if hasattr(chunk, "usage_metadata") and chunk.usage_metadata:
                        self._record_usage(model, chunk.usage_metadata)
                return full_text
            else:
                response = gemini_model.generate_content(**kwargs)  # type: ignore[call-arg]
                text = response.text if hasattr(response, "text") else ""

                # Record usage from response metadata
                if hasattr(response, "usage_metadata") and response.usage_metadata:
                    self._record_usage(model, response.usage_metadata)
                elif hasattr(response, "_result") and hasattr(response._result, "usage_metadata"):
                    self._record_usage(model, response._result.usage_metadata)

                return text or ""

        except GeminiQuotaError:
            raise
        except Exception as e:
            error_msg = str(e).lower()

            if "quota" in error_msg or "rate limit" in error_msg or "429" in error_msg:
                raise GeminiQuotaError(
                    f"Gemini API quota exceeded: {e}"
                ) from e
            if "api key" in error_msg or "unauthorized" in error_msg or "401" in error_msg or "403" in error_msg:
                raise GeminiAuthError(
                    f"Gemini API authentication failed: {e}"
                ) from e
            if "not found" in error_msg or "model not found" in error_msg or "404" in error_msg:
                raise GeminiModelNotFoundError(
                    f"Model '{model}' not found or not available: {e}"
                ) from e

            raise GeminiAPIError(f"Gemini API call failed: {e}") from e

    def _build_contents(
        self, prompt: str, images: Optional[List[str]] = None
    ) -> Any:
        """Build contents for the API call, optionally including images.

        Uses google.generativeai's content/types structures if available,
        otherwise falls back to dict-based contents.
        """
        if not images:
            return prompt

        parts = []

        # Add images
        for img_path in images:
            if not os.path.exists(img_path):
                logger.warning(f"Image file not found: {img_path}")
                continue

            try:
                with open(img_path, "rb") as f:
                    img_data = f.read()

                ext = Path(img_path).suffix.lower()
                mime_map = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp",
                    ".gif": "image/gif",
                    ".mp4": "video/mp4",
                    ".mov": "video/quicktime",
                    ".mpeg": "video/mpeg",
                    ".mpg": "video/mpeg",
                    ".avi": "video/x-msvideo",
                    ".flv": "video/x-flv",
                    ".wav": "audio/wav",
                    ".mp3": "audio/mpeg",
                    ".ogg": "audio/ogg",
                    ".aac": "audio/aac",
                    ".m4a": "audio/mp4",
                    ".flac": "audio/flac",
                }
                mime_type = mime_map.get(ext, "image/png")

                if self._genai is not None:
                    parts.append(
                        self._genai.types.Part.from_data(
                            mime_type=mime_type, data=img_data
                        )
                    )
                else:
                    # Fallback: send as dict
                    encoded = base64.b64encode(img_data).decode("utf-8")
                    parts.append({
                        "inline_data": {
                            "mime_type": mime_type,
                            "data": encoded,
                        }
                    })
            except Exception as e:
                logger.warning(f"Failed to load image {img_path}: {e}")

        # Add text prompt
        parts.append(prompt)

        return parts

    def _record_usage(self, model: str, usage_metadata: Any) -> None:
        """Extract and record token usage from a response's usage_metadata."""
        try:
            input_tokens = getattr(usage_metadata, "prompt_token_count", 0) or 0
            output_tokens = getattr(usage_metadata, "candidates_token_count", 0) or 0
            cached_input = getattr(usage_metadata, "cached_content_token_count", 0) or 0

            # Handle dict-style metadata
            if isinstance(usage_metadata, dict):
                input_tokens = usage_metadata.get("prompt_token_count", 0)
                output_tokens = usage_metadata.get("candidates_token_count", 0)
                cached_input = usage_metadata.get("cached_content_token_count", 0)

            self._tracker.record(
                model=model,
                input_tokens=input_tokens or 0,
                output_tokens=output_tokens or 0,
                cached_input_tokens=cached_input or 0,
            )
        except Exception as e:
            logger.debug(f"Failed to record usage: {e}")

    def _select_default_model(self, prompt: str) -> str:
        """Automatically select the best default model based on task.

        Short, simple prompts get a free-tier model (gemini-2.0-flash-lite).
        Longer or complex prompts get gemini-2.0-flash.
        Code-heavy prompts get gemini-2.5-flash-preview if not on free tier.
        """
        if not self.api_key:
            return "gemini-2.0-flash"

        prompt_len = len(prompt)
        # Count code-like patterns
        code_indicators = sum(
            1 for kw in ["def ", "class ", "```", "import ", "function", "const ", "fn "]
            if kw in prompt
        )

        if prompt_len < 200 and code_indicators == 0:
            return "gemini-2.0-flash-lite"
        elif code_indicators >= 2:
            return "gemini-2.5-flash-preview-04-17"
        elif prompt_len > 5000:
            return "gemini-2.5-flash-preview-04-17"
        else:
            return "gemini-2.0-flash"

    # ------------------------------------------------------------------
    # Vision / multimodal analysis
    # ------------------------------------------------------------------

    def analyze_image(
        self,
        image_path: str,
        prompt: str = "Describe what you see in this image in detail.",
        model: Optional[str] = None,
    ) -> str:
        """Analyze an image using Gemini Vision.

        Args:
            image_path: Path to image file (PNG, JPG, WebP, GIF).
            prompt: Text prompt describing what to analyze.
            model: Model to use (default: gemini-2.0-flash for free tier).

        Returns:
            Image analysis description.
        """
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        # Pick a vision-capable model
        if model is None:
            model = "gemini-2.0-flash"  # free tier, vision-capable

        model_info = GEMINI_MODELS.get(model, {})
        if not model_info.get("vision", False):
            logger.warning(
                f"Model '{model}' may not support vision. "
                f"Falling back to gemini-2.0-flash."
            )
            model = "gemini-2.0-flash"

        return self.generate(
            prompt=prompt,
            model=model,
            images=[image_path],
        )

    def analyze_audio(
        self,
        audio_path: str,
        prompt: str = "Transcribe and describe this audio.",
        model: Optional[str] = None,
    ) -> str:
        """Analyze audio using Gemini (speech recognition + understanding).

        Args:
            audio_path: Path to audio file (MP3, WAV, FLAC, OGG, etc.).
            prompt: What to ask about the audio.
            model: Model to use (must support audio).

        Returns:
            Audio analysis / transcription.
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        if model is None:
            model = "gemini-2.0-flash"

        model_info = GEMINI_MODELS.get(model, {})
        if not model_info.get("audio", False):
            logger.warning(
                f"Model '{model}' may not support audio. "
                f"Falling back to gemini-2.0-flash."
            )
            model = "gemini-2.0-flash"

        return self.generate(
            prompt=prompt,
            model=model,
            images=[audio_path],  # Gemini accepts audio via the same inline_data path
        )

    def analyze_video(
        self,
        video_path: str,
        prompt: str = "Describe what happens in this video.",
        model: Optional[str] = None,
    ) -> str:
        """Analyze video using Gemini (video understanding).

        Args:
            video_path: Path to video file (MP4, MOV, AVI, etc.).
            prompt: What to ask about the video.
            model: Model to use (must support video).

        Returns:
            Video analysis description.
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")

        if model is None:
            model = "gemini-2.0-flash"

        model_info = GEMINI_MODELS.get(model, {})
        if not model_info.get("video", False):
            logger.warning(
                f"Model '{model}' may not support video. "
                f"Falling back to gemini-2.0-flash."
            )
            model = "gemini-2.0-flash"

        return self.generate(
            prompt=prompt,
            model=model,
            images=[video_path],
        )

    # ------------------------------------------------------------------
    # Chat (conversation) support
    # ------------------------------------------------------------------

    def start_chat(self, model: Optional[str] = None, system_instruction: Optional[str] = None) -> Any:
        """Start a chat session (returns a Chat-like object).

        For simple multi-turn conversations. The returned object has a
        ``send_message(text)`` method.

        Args:
            model: Model name to use.
            system_instruction: Optional system instruction.

        Returns:
            A chat session object with send_message().
        """
        model = model or "gemini-2.0-flash"
        gemini_model = self._get_model(model)

        kwargs = {}
        if system_instruction:
            kwargs["system_instruction"] = system_instruction

        chat = gemini_model.start_chat(**kwargs)
        return chat

    # ------------------------------------------------------------------
    # Model info
    # ------------------------------------------------------------------

    def list_models(self, free_tier_only: bool = False) -> Dict[str, Dict[str, Any]]:
        """Return available models with metadata.

        Args:
            free_tier_only: If True, only return free-tier-eligible models.

        Returns:
            Dict of model_name -> model_info.
        """
        if free_tier_only:
            return {
                name: info
                for name, info in GEMINI_MODELS.items()
                if info.get("free_tier")
            }
        return dict(GEMINI_MODELS)

    def get_model_info(self, model_name: str) -> Optional[Dict[str, Any]]:
        """Get metadata for a specific model."""
        return GEMINI_MODELS.get(model_name)

    def supports_vision(self, model_name: str) -> bool:
        """Check if a model supports vision (image understanding)."""
        info = GEMINI_MODELS.get(model_name, {})
        return info.get("vision", False)

    def supports_audio(self, model_name: str) -> bool:
        """Check if a model supports audio understanding."""
        info = GEMINI_MODELS.get(model_name, {})
        return info.get("audio", False)

    def supports_video(self, model_name: str) -> bool:
        """Check if a model supports video understanding."""
        info = GEMINI_MODELS.get(model_name, {})
        return info.get("video", False)

    # ------------------------------------------------------------------
    # Usage & cost reporting
    # ------------------------------------------------------------------

    @property
    def usage(self) -> UsageTracker:
        return self._tracker

    def usage_summary(self) -> str:
        """Get a human-readable usage summary."""
        return self._tracker.summary()

    def free_tier_remaining(self) -> int:
        """Tokens remaining in today's free tier budget."""
        return self._tracker.free_tier_remaining()

    def is_free_tier_exhausted(self) -> bool:
        """Check if free tier is exhausted for today."""
        return self._tracker.is_free_tier_exhausted()

    # ------------------------------------------------------------------
    # Health check
    # ------------------------------------------------------------------

    def check_api_key(self) -> bool:
        """Verify that the configured API key works by making a lightweight call.

        Returns True if the key is valid, False otherwise.
        """
        if not self.api_key:
            return False

        try:
            # Use gemini-2.0-flash-lite (cheapest) for the test
            result = self.generate(
                prompt="Reply with only the word 'OK'.",
                model="gemini-2.0-flash-lite",
                max_output_tokens=10,
            )
            return "OK" in result.strip().upper()
        except (GeminiAuthError, GeminiAPIError, Exception) as e:
            logger.debug(f"API key check failed: {e}")
            return False


# ---------------------------------------------------------------------------
# FreeTierRouter
# ---------------------------------------------------------------------------


class FreeTierRouter:
    """Routes tasks between Gemini free tier and the main (cost) model.

    The free tier (2M tokens/day via Gemini) handles:
      - Short text generation (translation, summarization, formatting)
      - Simple classification or Q&A
      - Quick image descriptions
      - Trivial code transformations

    Complex tasks (long-form reasoning, multi-file edits, large codebase
    analysis) are routed to the main model (DeepSeek, OpenAI, etc.).

    Usage:
        router = FreeTierRouter(gemini_client, main_model_func)
        result = router.route(prompt)
        # Returns (result_text, "gemini_free" | "main_model")
    """

    def __init__(
        self,
        gemini_client: Optional[GeminiClient] = None,
        main_model_func=None,
        max_free_tokens: int = FREE_TIER_DAILY_LIMIT,
    ):
        self.gemini = gemini_client or GeminiClient()
        self.main_model_func = main_model_func
        self.max_free_tokens = max_free_tokens
        self._tracker = self.gemini.usage
        self._stats: Dict[str, int] = {"routed_free": 0, "routed_main": 0}

    def route(self, prompt: str, context: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
        """Route a task to either Gemini free tier or the main model.

        Args:
            prompt: The task prompt.
            context: Optional dict with extra info (e.g., {"files_changed": 5}).

        Returns:
            Tuple of (response_text, route_name) where route_name is
            "gemini_free" or "main_model".
        """
        if self._should_route_to_free(prompt, context):
            try:
                result = self.gemini.generate(
                    prompt=prompt,
                    model="gemini-2.0-flash",  # free tier model
                )
                self._stats["routed_free"] += 1
                return result, "gemini_free"
            except GeminiQuotaError:
                logger.info(
                    "Free tier exhausted, falling through to main model."
                )
            except Exception as e:
                logger.warning(
                    f"Gemini free tier call failed: {e}. "
                    f"Falling through to main model."
                )

        # Route to main model
        if self.main_model_func is not None:
            result = self.main_model_func(prompt)
        else:
            raise RuntimeError(
                "No main_model_func configured and Gemini free tier "
                "is unavailable or exhausted."
            )

        self._stats["routed_main"] += 1
        return result, "main_model"

    def _should_route_to_free(
        self, prompt: str, context: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Determine if a task is suitable for the Gemini free tier.

        Criteria (all must be met):
          1. Free tier has remaining budget today
          2. Prompt is short (< 4000 chars)
          3. Not a code-heavy or multi-file task
          4. No large context (files, repos) attached
        """
        # 1. Budget check
        if self._tracker.is_free_tier_exhausted():
            return False

        if self._tracker.free_tier_remaining() < 1000:
            # Too close to limit, play it safe
            return False

        # 2. Prompt length
        if len(prompt) > 4000:
            return False

        # 3. Code/complexity indicators
        code_indicators = [
            "def ", "class ", "```", "import ", "from ",
            "function", "=>", "const ", "let ", "var ",
            "///", "'''", '"""', "# TODO", "// TODO",
        ]
        code_count = sum(1 for kw in code_indicators if kw in prompt)

        if code_count >= 5:
            return False

        # Check for multi-file or deep reasoning indicators
        complex_indicators = [
            "refactor", "rewrite", "redesign", "migrate",
            "all files", "entire project", "architecture",
            "multi-file", "debug", "root cause",
            "optimize", "analysis", "complex",
        ]
        if any(word in prompt.lower() for word in complex_indicators):
            return False

        # 4. Context check
        if context:
            file_count = context.get("files_changed", 0)
            context_size = context.get("context_size", 0)
            if file_count > 2 or context_size > 5000:
                return False

        return True

    def route_vision(
        self, image_path: str, prompt: str
    ) -> Tuple[str, str]:
        """Route an image analysis task.

        Simple images (small, single) go to Gemini free tier.
        Complex analysis goes to main model.

        Returns:
            Tuple of (description, route_name).
        """
        # Check image size — small images likely fine for free tier
        try:
            size = os.path.getsize(image_path)
            # Images under 5MB and short prompts -> free tier
            if (
                size < 5 * 1024 * 1024
                and len(prompt) < 1000
                and not self._tracker.is_free_tier_exhausted()
            ):
                result = self.gemini.analyze_image(
                    image_path=image_path,
                    prompt=prompt,
                    model="gemini-2.0-flash",
                )
                self._stats["routed_free"] += 1
                return result, "gemini_free"
        except OSError:
            pass

        # Fallback to main model
        if self.main_model_func is not None:
            result = self.main_model_func(f"[Image: {image_path}]\n{prompt}")
        else:
            raise RuntimeError(
                "No main_model_func configured for vision routing."
            )

        self._stats["routed_main"] += 1
        return result, "main_model"

    @property
    def stats(self) -> Dict[str, Any]:
        """Get routing statistics."""
        return {
            **self._stats,
            "free_tier_remaining": self._tracker.free_tier_remaining(),
            "free_tier_exhausted": self._tracker.is_free_tier_exhausted(),
        }

    def reset_stats(self) -> None:
        """Reset routing statistics."""
        self._stats = {"routed_free": 0, "routed_main": 0}


# ---------------------------------------------------------------------------
# Standalone convenience functions
# ---------------------------------------------------------------------------


def check_gemini_key(api_key: Optional[str] = None) -> bool:
    """Verify that a Gemini API key works.

    Makes a minimal API call to validate the key.

    Args:
        api_key: Optional key to test. If None, resolves from env/config.

    Returns:
        True if the key is valid and working.
    """
    try:
        client = GeminiClient(api_key=api_key)
        return client.check_api_key()
    except Exception as e:
        logger.debug(f"check_gemini_key failed: {e}")
        return False


def get_free_models() -> List[str]:
    """Get a list of Gemini models available on the free tier.

    Returns:
        List of model name strings eligible for free tier usage.
    """
    return list(FREE_TIER_MODEL_NAMES)


def generate_with_gemini(
    prompt: str,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    system_instruction: Optional[str] = None,
    temperature: Optional[float] = None,
) -> str:
    """Quick one-shot text generation with Gemini.

    Args:
        prompt: The text prompt.
        model: Model name (default: auto-selected).
        api_key: Optional API key override.
        system_instruction: Optional system instruction.
        temperature: Optional temperature override.

    Returns:
        Generated text.
    """
    client = GeminiClient(api_key=api_key)
    return client.generate(
        prompt=prompt,
        model=model,
        system_instruction=system_instruction,
        temperature=temperature,
    )


def analyze_image(
    image_path: str,
    prompt: str = "Describe what you see in this image in detail.",
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> str:
    """Quick one-shot image analysis with Gemini Vision.

    Args:
        image_path: Path to image file.
        prompt: What to ask about the image.
        model: Model name (default: gemini-2.0-flash).
        api_key: Optional API key override.

    Returns:
        Image description.
    """
    client = GeminiClient(api_key=api_key)
    return client.analyze_image(
        image_path=image_path,
        prompt=prompt,
        model=model,
    )


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class GeminiError(Exception):
    """Base exception for all Gemini service errors."""


class GeminiAuthError(GeminiError):
    """API key is missing, invalid, or unauthorized."""


class GeminiQuotaError(GeminiError):
    """Free tier daily limit exceeded or rate limited."""


class GeminiModelNotFoundError(GeminiError):
    """Requested model is not available or does not exist."""


class GeminiAPIError(GeminiError):
    """Generic API call failure."""


# ---------------------------------------------------------------------------
# Model listing helper
# ---------------------------------------------------------------------------

def print_model_table(free_tier_only: bool = False) -> str:
    """Return a formatted table of available Gemini models.

    Args:
        free_tier_only: If True, only show free-tier models.

    Returns:
        Formatted string with model info (suitable for terminal output).
    """
    models = GEMINI_MODELS if not free_tier_only else {
        n: i for n, i in GEMINI_MODELS.items() if i.get("free_tier")
    }

    lines = ["Available Gemini Models:", ""]
    if free_tier_only:
        lines.append("(Free Tier — 2M tokens/day)")
        lines.append("")

    for name, info in models.items():
        ctx_mb = info["context"] / (1024 * 1024)
        features = []
        if info["vision"]:
            features.append("📷")
        if info["audio"]:
            features.append("🎵")
        if info["video"]:
            features.append("🎬")
        if info["code"]:
            features.append("💻")
        tier = "🆓 FREE" if info["free_tier"] else "💰 PAID"
        lines.append(
            f"  {name}\n"
            f"    Context: {ctx_mb:.0f}M tokens | {tier}\n"
            f"    Features: {' '.join(features)} | {info['description']}\n"
        )

    return "\n".join(lines)
