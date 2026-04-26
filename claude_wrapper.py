"""
claude_wrapper.py — Drop-in Anthropic SDK wrapper with auto-compression.

Replaces the standard Anthropic client. Any message above
`threshold_tokens` gets compressed via LLMLingua-2 before being sent.
Below the threshold, messages pass through untouched (no point paying
the compression latency on small prompts).

Run this on YOUR MACHINE — it imports `llmlingua` which needs torch
and a downloaded model. See setup.sh.

Usage:
    from claude_wrapper import AutoCompressingAnthropic

    client = AutoCompressingAnthropic(
        api_key="sk-ant-...",      # or read ANTHROPIC_API_KEY env var
        threshold_tokens=2000,      # don't compress below this
        rate=0.5,                   # keep ~50% of tokens
        mode="fast",                # fast | balanced | rag
        log_savings=True,           # print compression stats per call
    )

    # Use exactly like the normal Anthropic client:
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1024,
        messages=[{"role": "user", "content": long_prompt}],
    )

The wrapper preserves the original messages on the response object
under `response._uncompressed_messages` for debugging/audit.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional


# Same model registry as compress.py — keep in sync if you edit one.
MODELS = {
    "fast":     "microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank",
    "balanced": "microsoft/llmlingua-2-xlm-roberta-large-meetingbank",
    "rag":      None,
}


class AutoCompressingAnthropic:
    """Wraps anthropic.Anthropic with transparent prompt compression.

    Only user messages are compressed. System prompts and assistant
    history pass through unchanged because:
      - System prompts are typically small and stable; compressing them
        risks breaking instructions for marginal token savings.
      - Assistant messages are model output — compressing them
        rewrites your conversation history, which is rarely what you
        want.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        threshold_tokens: int = 2000,
        rate: float = 0.5,
        mode: str = "fast",
        log_savings: bool = False,
        **anthropic_kwargs: Any,
    ):
        try:
            import anthropic
        except ImportError as e:
            raise ImportError(
                "anthropic SDK not installed. `pip install anthropic`"
            ) from e

        self._anthropic_module = anthropic
        self._client = anthropic.Anthropic(
            api_key=api_key or os.getenv("ANTHROPIC_API_KEY"),
            **anthropic_kwargs,
        )

        self.threshold = threshold_tokens
        self.rate = rate
        self.mode = mode
        self.log_savings = log_savings

        self._compressor = None  # lazy
        self._compressor_mode = None
        self.messages = _MessagesProxy(self)

    # --- Compression plumbing -------------------------------------------------

    def _get_compressor(self):
        """Lazy-load LLMLingua to keep import cost off the hot path."""
        if self._compressor is not None and self._compressor_mode == self.mode:
            return self._compressor
        try:
            from llmlingua import PromptCompressor
        except ImportError as e:
            raise ImportError(
                "llmlingua not installed. Run setup.sh or `pip install llmlingua`"
            ) from e

        # Default to CPU. Override via env var LLMLINGUA_DEVICE for
        # 'mps' (Apple Silicon GPU) or 'cuda' (NVIDIA).
        device = os.environ.get("LLMLINGUA_DEVICE", "cpu")

        model_name = MODELS[self.mode]
        if self.mode in ("fast", "balanced"):
            self._compressor = PromptCompressor(
                model_name=model_name, use_llmlingua2=True, device_map=device
            )
        else:  # rag
            self._compressor = PromptCompressor(device_map=device)
        self._compressor_mode = self.mode
        return self._compressor

    def _approx_tokens(self, text: str) -> int:
        """Cheap estimate to decide whether to bother compressing."""
        return max(1, len(text) // 4)

    def _compress_text(self, text: str) -> Dict[str, Any]:
        """Run compression and return the LLMLingua result dict."""
        comp = self._get_compressor()
        if self.mode in ("fast", "balanced"):
            return comp.compress_prompt(
                text, rate=self.rate, force_tokens=["\n", "?", ".", ":"]
            )
        return comp.compress_prompt(text, rate=self.rate)

    def _compress_messages(
        self, messages: List[Dict[str, Any]]
    ) -> tuple[List[Dict[str, Any]], int, int]:
        """Compress user messages above threshold. Returns (new_messages, orig_tokens, comp_tokens)."""
        new_msgs = []
        total_orig = 0
        total_comp = 0

        for msg in messages:
            if msg.get("role") != "user":
                new_msgs.append(msg)
                continue

            content = msg.get("content")
            # Anthropic API accepts string or list-of-blocks. Handle both.
            if isinstance(content, str):
                if self._approx_tokens(content) < self.threshold:
                    new_msgs.append(msg)
                    continue
                result = self._compress_text(content)
                total_orig += result.get("origin_tokens", 0)
                total_comp += result.get("compressed_tokens", 0)
                new_msgs.append(
                    {**msg, "content": result.get("compressed_prompt", content)}
                )
            elif isinstance(content, list):
                # Compress only the text blocks; leave images/tool blocks alone.
                new_blocks = []
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "text"
                        and self._approx_tokens(block.get("text", "")) >= self.threshold
                    ):
                        result = self._compress_text(block["text"])
                        total_orig += result.get("origin_tokens", 0)
                        total_comp += result.get("compressed_tokens", 0)
                        new_blocks.append(
                            {**block, "text": result.get("compressed_prompt", block["text"])}
                        )
                    else:
                        new_blocks.append(block)
                new_msgs.append({**msg, "content": new_blocks})
            else:
                new_msgs.append(msg)

        return new_msgs, total_orig, total_comp


class _MessagesProxy:
    """Mirrors `client.messages.create(...)` but compresses first."""

    def __init__(self, parent: AutoCompressingAnthropic):
        self._parent = parent

    def create(self, **kwargs: Any):
        original_messages = kwargs.get("messages", [])
        new_msgs, orig_tokens, comp_tokens = self._parent._compress_messages(
            original_messages
        )

        if self._parent.log_savings and orig_tokens > 0:
            saved = orig_tokens - comp_tokens
            pct = saved / orig_tokens * 100
            print(
                f"[LLMLingua-Skill] compressed {orig_tokens} -> {comp_tokens} "
                f"tokens ({pct:.1f}% saved)"
            )

        kwargs["messages"] = new_msgs
        response = self._parent._client.messages.create(**kwargs)

        # Stash originals on the response for audit / debugging
        try:
            object.__setattr__(response, "_uncompressed_messages", original_messages)
        except Exception:
            pass
        return response

    # Pass-through for any other methods on the underlying messages resource
    def __getattr__(self, name: str) -> Any:
        return getattr(self._parent._client.messages, name)
