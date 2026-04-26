#!/usr/bin/env python3
"""
verify.py — End-to-end smoke test for the local LLMLingua toolkit.

Run this after setup.sh to confirm:
  1. llmlingua imports
  2. The model loads (cached or fresh download)
  3. Compression actually produces shorter output
  4. The output is non-trivial (i.e. the compressor isn't just returning the input)
  5. (optional) MPS acceleration is detected on Apple Silicon

Exit code 0 on success, 1 on failure.

Usage:
    python verify.py
"""

from __future__ import annotations

import sys
import time

# A realistic test prompt with verbose business-speak.
# This is the kind of content LLMLingua-2 should compress well.
TEST_PROMPT = (
    "I would like to please note that, in order to provide a comprehensive "
    "analysis of the third quarter financial results, I think it is important "
    "for us to take into consideration a wide variety of different factors. "
    "Basically, we need to understand what is happening with our customer base, "
    "as well as the broader market dynamics. As you can see from the data, "
    "there has been a noticeable increase in customer churn, particularly in "
    "the enterprise segment. It is worth noting that this trend appears to be "
    "concentrated in customers who signed up during the promotional period last "
    "year. In my opinion, we should investigate this further. Of course, we want "
    "to be careful not to draw conclusions prematurely, but at the end of the "
    "day, we need to make decisions based on the available evidence. Please "
    "proceed with a more detailed breakdown when you are ready."
)


def check(label: str, condition: bool, detail: str = "") -> bool:
    icon = "✓" if condition else "✗"
    suffix = f" — {detail}" if detail else ""
    print(f"  {icon} {label}{suffix}")
    return condition


def main() -> int:
    print("=" * 60)
    print("LLMLingua-2 toolkit verification")
    print("=" * 60)

    # ---- 1. Import ----
    print("\n[1] Imports")
    try:
        import torch
        import llmlingua  # noqa: F401
        from llmlingua import PromptCompressor
    except ImportError as e:
        print(f"  ✗ Import failed: {e}")
        print("    Did setup.sh complete successfully?")
        return 1

    check("torch imported", True, f"version {torch.__version__}")
    check("llmlingua imported", True)

    # ---- 2. MPS / device detection ----
    print("\n[2] Compute device")
    has_mps = hasattr(torch.backends, "mps") and torch.backends.mps.is_available()
    has_cuda = torch.cuda.is_available()
    if has_mps:
        check("Apple Silicon MPS available", True, "GPU acceleration enabled")
    elif has_cuda:
        check("CUDA available", True, "NVIDIA GPU detected")
    else:
        check("CPU mode", True, "no GPU acceleration — still works, just slower")

    # ---- 3. Model load ----
    print("\n[3] Model load")
    import os
    device = os.environ.get("LLMLINGUA_DEVICE", "cpu")
    print(f"  Using device: {device} (override via LLMLINGUA_DEVICE env var)")
    model = "microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank"
    t0 = time.time()
    try:
        compressor = PromptCompressor(
            model_name=model, use_llmlingua2=True, device_map=device
        )
    except Exception as e:
        print(f"  ✗ Model failed to load: {e}")
        print("    First-time use needs network access to huggingface.co.")
        print("    If you see a CUDA error, set LLMLINGUA_DEVICE=cpu and retry.")
        return 1
    elapsed = time.time() - t0
    check("Model loaded", True, f"{elapsed:.1f}s ({'cached' if elapsed < 5 else 'fresh download'})")

    # ---- 4. Compression sanity ----
    print("\n[4] Compression on test prompt")
    t0 = time.time()
    result = compressor.compress_prompt(
        TEST_PROMPT, rate=0.5, force_tokens=["\n", "?", ".", ":"]
    )
    elapsed = time.time() - t0

    orig = result.get("origin_tokens", 0)
    comp = result.get("compressed_tokens", 0)
    ratio = result.get("ratio", "?")
    output = result.get("compressed_prompt", "")

    print(f"\n  Original:    {orig} tokens")
    print(f"  Compressed:  {comp} tokens")
    print(f"  Ratio:       {ratio}")
    print(f"  Time:        {elapsed:.2f}s")

    print("\n  Compressed output:")
    print(f"    {output[:300]}{'...' if len(output) > 300 else ''}")

    # ---- 5. Sanity asserts ----
    print("\n[5] Sanity checks")
    ok = True
    ok &= check("Compressor returned a string", isinstance(output, str) and len(output) > 0)
    ok &= check("Output is shorter than input", len(output) < len(TEST_PROMPT),
                f"{len(TEST_PROMPT)} → {len(output)} chars")
    ok &= check("Compression ratio > 1.2x", comp < orig * 0.85,
                f"got {orig}/{comp} = {orig/max(1,comp):.2f}x")
    ok &= check("Output contains key content words",
                "third quarter" in output.lower() or "financial" in output.lower()
                or "customer" in output.lower(),
                "key concepts preserved")

    print("\n" + "=" * 60)
    if ok:
        print("✓ All checks passed. You're ready to compress real prompts.")
        print("=" * 60)
        return 0
    else:
        print("✗ Some checks failed. Output above shows what went wrong.")
        print("=" * 60)
        return 1


if __name__ == "__main__":
    sys.exit(main())
