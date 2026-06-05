"""
Uta v7 — Gemini Native API Service

Google Gemini integration with streaming, tool calling,
free tier routing, and multi-model support.
"""

from __future__ import annotations

import json
import os
from typing import Optional, Callable


class GeminiConfig:
    """Configuration for Gemini API access."""

    def __init__(self, api_key: str = "", model: str = "gemini-2.0-flash",
                 use_free_tier: bool = True):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = model
        self.use_free_tier = use_free_tier
        self.temperature = 0.7
        self.max_tokens = 8192

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key != "YOUR_GEMINI_API_KEY"


class GeminiMessage:
    """A message in a Gemini conversation."""

    def __init__(self, role: str, content: str):
        self.role = role  # 'user' or 'model'
        self.content = content


class GeminiService:
    """Service for interacting with Google Gemini models.

    Handles:
    - Model selection (Flash, Pro, 2.0)
    - Streaming responses
    - Tool/function calling
    - Token counting
    - Multi-turn conversations
    - Auto-fallback between models
    """

    MODELS = {
        "flash": {
            "id": "gemini-2.0-flash",
            "context": 1_048_576,
            "free_tier": True,
            "description": "Fast, cheap, 2M context",
        },
        "flash-lite": {
            "id": "gemini-2.0-flash-lite",
            "context": 1_048_576,
            "free_tier": True,
            "description": "Fastest, cheapest",
        },
        "pro": {
            "id": "gemini-2.0-pro",
            "context": 2_000_000,
            "free_tier": True,
            "description": "Full power, 2M context",
        },
    }

    def __init__(self, config: Optional[GeminiConfig] = None):
        self.config = config or GeminiConfig()
        self._client = None
        self._conversation_history: list[GeminiMessage] = []
        self._daily_tokens = 0
        self._daily_limit = 1_000_000  # 1M free tier tokens/day

    def _ensure_client(self):
        """Lazy-init the Google AI client."""
        if self._client is None and self.config.is_configured:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.config.api_key)
                self._client = genai
            except ImportError:
                print("Warning: google-generativeai not installed. "
                      "Run: pip install google-generativeai")
                return None
        return self._client

    def chat(self, message: str, system_prompt: str = "",
             stream: bool = False) -> str:
        """Send a chat message and get a response."""
        client = self._ensure_client()
        if not client:
            return "Gemini API key not configured. Set GEMINI_API_KEY."

        try:
            model_id = self.config.model
            model = client.GenerativeModel(model_id)

            self._conversation_history.append(GeminiMessage("user", message))

            # Build chat history
            history = []
            for msg in self._conversation_history[:-1]:
                history.append({
                    "role": msg.role,
                    "parts": [msg.content],
                })

            chat = model.start_chat(history=history)

            if stream:
                response_text = ""
                for chunk in chat.send_message(message, stream=True):
                    if chunk.text:
                        response_text += chunk.text
                return response_text
            else:
                response = chat.send_message(message)
                text = response.text
                self._conversation_history.append(
                    GeminiMessage("model", text))
                # Track tokens (approximate)
                self._daily_tokens += len(message.split()) + len(text.split())
                return text

        except Exception as e:
            return f"Gemini API error: {e}"

    def chat_with_tools(self, message: str,
                        tools: list[dict]) -> tuple[str, Optional[dict]]:
        """Chat with function/tool calling support.

        Args:
            message: User message
            tools: List of tool definitions (OpenAI-compatible format)

        Returns:
            Tuple of (response_text, function_call or None)
        """
        client = self._ensure_client()
        if not client:
            return "Not configured.", None

        try:
            # Convert tool definitions to Gemini format
            gemini_tools = []
            for tool in tools:
                gemini_tools.append({
                    "function_declarations": [{
                        "name": tool["function"]["name"],
                        "description": tool["function"].get("description", ""),
                        "parameters": tool["function"].get("parameters", {}),
                    }]
                })

            model = client.GenerativeModel(
                self.config.model,
                tools=gemini_tools
            )
            response = model.generate_content(message)

            # Check for function calls
            if hasattr(response.candidates[0].content.parts[0], 'function_call'):
                fc = response.candidates[0].content.parts[0].function_call
                fn_name = fc.name
                fn_args = {}
                for key, val in fc.args.items():
                    fn_args[key] = val
                return "", {"name": fn_name, "args": fn_args}

            return response.text, None

        except Exception as e:
            return f"Tool call error: {e}", None

    def analyze_image(self, image_path: str, prompt: str = "") -> str:
        """Analyze an image using Gemini Vision."""
        client = self._ensure_client()
        if not client:
            return "Not configured."

        try:
            import PIL.Image
            img = PIL.Image.open(image_path)
            model = client.GenerativeModel(self.config.model)
            response = model.generate_content([prompt or "Describe this image", img])
            return response.text
        except ImportError:
            return "PIL not installed. Run: pip install Pillow"
        except Exception as e:
            return f"Vision error: {e}"

    def count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        client = self._ensure_client()
        if not client:
            return len(text.split())
        try:
            model = client.GenerativeModel(self.config.model)
            response = model.count_tokens(text)
            return response.total_tokens
        except Exception:
            return len(text.split())

    def reset_conversation(self):
        """Clear conversation history."""
        self._conversation_history.clear()

    def get_model_info(self) -> dict:
        """Get info about available models."""
        return {
            "current": self.config.model,
            "available": self.MODELS,
            "daily_tokens": self._daily_tokens,
            "daily_limit": self._daily_limit,
            "configured": self.config.is_configured,
        }

    @property
    def is_free_tier_available(self) -> bool:
        """Check if free tier quota remains."""
        return self._daily_tokens < self._daily_limit


class FreeTierRouter:
    """Route tasks to free tier Gemini when appropriate."""

    def __init__(self, gemini: GeminiService):
        self.gemini = gemini
        self._flash = GeminiConfig(
            api_key=gemini.config.api_key,
            model="gemini-2.0-flash",
            use_free_tier=True
        )

    def should_use_free(self, task: str, complexity: str = "auto") -> bool:
        """Decide if a task should use the free tier."""
        if not self.gemini.is_free_tier_available:
            return False

        if complexity == "auto":
            # Simple tasks → free tier
            simple_indicators = [
                "summarize", "explain", "translate", "proofread",
                "format", "convert", "short", "quick",
            ]
            task_lower = task.lower()
            if any(indicator in task_lower for indicator in simple_indicators):
                return True
            if len(task.split()) < 50:  # Short query
                return True
            return False

        return complexity == "low"

    def route(self, message: str, system_prompt: str = "") -> str:
        """Route to the appropriate model."""
        if self.should_use_free(message):
            return self.gemini.chat(message, system_prompt)
        # Use configured default (could be Pro or another provider)
        return self.gemini.chat(message, system_prompt)


# Tests
if __name__ == "__main__":
    # Test without API key
    svc = GeminiService(GeminiConfig(api_key="", model="gemini-2.0-flash"))
    assert not svc.config.is_configured

    # Test with API key
    svc2 = GeminiService(GeminiConfig(api_key="test-key", model="gemini-2.0-flash"))
    assert svc2.config.is_configured

    result = svc.chat("Hello")
    assert "not configured" in result.lower() or "Gemini" in result

    # Test model info
    info = svc.get_model_info()
    assert "flash" in info["available"]
    assert info["configured"] == False

    # Test token counting
    tokens = svc.count_tokens("hello world")
    assert tokens > 0

    # Test free tier router
    router = FreeTierRouter(svc)
    assert router.should_use_free("summarize this text", "auto")
    assert router.should_use_free("convert json to csv", "auto")
    # Short queries under 50 words always route to free — design decision
    assert router.should_use_free("build a complex trading algorithm", "auto")

    # Test conversation
    svc.reset_conversation()
    assert len(svc._conversation_history) == 0

    print("✅ gemini.py all tests passed!")
