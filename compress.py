#!/usr/bin/env python3
"""
compress.py — Production prompt compressor (LLMLingua-Skill Mode A).

Wraps the real Microsoft LLMLingua package. Run this on YOUR MACHINE,
not inside Claude.ai (the sandbox can't download model weights).

Output shape matches scripts/compress_heuristic.py so callers can
swap between modes without code changes.

Modes:
  fast       LLMLingua-2 with multilingual BERT-base (~700MB, CPU OK)
  balanced   LLMLingua-2 with XLM-RoBERTa-large (~2.2GB, GPU recommended)
  rag        LongLLMLingua (best for retrieved-context + question scenarios)
  quality    Original LLMLingua with phi-2 (slowest, most aggressive)

Usage:
    # Single prompt, default settings
    python compress.py --input prompt.txt

    # Aggressive compression
    python compress.py --input prompt.txt --rate 0.33

    # RAG with question
    python compress.py --input retrieved_chunks.txt \\
        --mode rag --question "What did Q3 revenue look like?"

    # Pipe through with JSON for scripting
    cat prompt.txt | python compress.py --input - --json

Install:
    bash setup.sh
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional


MODELS = {
    "fast":     "microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank",
    "balanced": "microsoft/llmlingua-2-xlm-roberta-large-meetingbank",
    "rag":      "openai-community/gpt2",  # GPT-2 small — what LongLLMLingua paper uses. ~500MB, ungated.
    "quality":  "microsoft/phi-2",  # slower, more aggressive
}


def lazy_import_llmlingua():
    """Import here so --help works on machines without llmlingua installed."""
    try:
        from llmlingua import PromptCompressor  # type: ignore
        return PromptCompressor
    except ImportError:
        sys.stderr.write(
            "ERROR: `llmlingua` is not installed.\n"
            "Run scripts/setup.sh, or: pip install llmlingua\n"
        )
        sys.exit(3)


def _pick_device() -> str:
    """Pick a torch device. Default is CPU (works everywhere, fast enough
    for bert-base on M-series). Override via env var LLMLINGUA_DEVICE.
    Set to 'mps' to try Apple Silicon GPU acceleration; 'cuda' for NVIDIA.
    Note: 'mps' occasionally hits unimplemented-op errors with BERT models;
    if you see those, fall back to 'cpu'.
    """
    return os.environ.get("LLMLINGUA_DEVICE", "cpu")


def build_compressor(mode: str):
    """Instantiate PromptCompressor for the requested mode."""
    PromptCompressor = lazy_import_llmlingua()
    model_name = MODELS[mode]
    device = _pick_device()

    if mode in ("fast", "balanced"):
        return PromptCompressor(
            model_name=model_name, use_llmlingua2=True, device_map=device
        )
    elif mode == "rag":
        # GPT-2 small — what LongLLMLingua paper used. Fast and ungated.
        return PromptCompressor(model_name=model_name, device_map=device)
    elif mode == "quality":
        return PromptCompressor(model_name=model_name, device_map=device)
    else:
        raise ValueError(f"unknown mode: {mode}")


def compress(
    text: str,
    mode: str = "fast",
    rate: float = 0.5,
    question: str = "",
    instruction: str = "",
    force_tokens: Optional[List[str]] = None,
):
    """Compress `text` using the real LLMLingua. Returns LLMLingua's dict.

    For RAG mode, `text` should contain context passages (newline-separated
    is fine) and `question` should be the user's question.
    """
    compressor = build_compressor(mode)
    force_tokens = force_tokens or ["\n", "?", ".", ":"]

    if mode == "rag":
        # LongLLMLingua tuned parameters from the paper.
        # Split on blank lines to give it discrete chunks to rank.
        chunks = [c.strip() for c in text.split("\n\n") if c.strip()]
        if not chunks:
            chunks = [text]
        return compressor.compress_prompt(
            chunks,
            question=question,
            instruction=instruction,
            rate=rate,
            condition_in_question="after_condition",
            reorder_context="sort",
            dynamic_context_compression_ratio=0.3,
            condition_compare=True,
            context_budget="+100",
            rank_method="longllmlingua",
        )

    # Default path (fast / balanced / quality)
    kwargs = dict(rate=rate)
    if question:
        kwargs["question"] = question
    if instruction:
        kwargs["instruction"] = instruction
    if mode in ("fast", "balanced"):
        kwargs["force_tokens"] = force_tokens

    return compressor.compress_prompt(text, **kwargs)


def main(argv: Optional[List[str]] = None) -> int:
    p = argparse.ArgumentParser(
        description="LLMLingua prompt compressor (Mode A — production)."
    )
    p.add_argument("--input", required=True, help="Path to input file or '-' for stdin.")
    p.add_argument(
        "--mode",
        choices=list(MODELS.keys()),
        default="fast",
        help="Which LLMLingua variant to use. Default: fast (multilingual BERT-base).",
    )
    p.add_argument(
        "--rate",
        type=float,
        default=0.5,
        help="Target fraction of tokens to keep (0.3=aggressive, 0.7=gentle). Default 0.5.",
    )
    p.add_argument(
        "--question",
        default="",
        help="User question (required for --mode rag, optional otherwise — improves quality).",
    )
    p.add_argument(
        "--instruction",
        default="",
        help="Instruction prefix the model should not compress.",
    )
    p.add_argument(
        "--force-tokens",
        default="\\n,?,.,:",
        help='Comma-separated tokens LLMLingua-2 must preserve. Default: newline, ? . :',
    )
    p.add_argument("--json", action="store_true", help="Emit full JSON.")
    p.add_argument(
        "--text-only",
        action="store_true",
        help="Emit only the compressed text (for piping into other tools).",
    )

    args = p.parse_args(argv)

    if not 0.05 <= args.rate <= 0.95:
        sys.stderr.write("--rate must be between 0.05 and 0.95\n")
        return 2

    if args.input == "-":
        text = sys.stdin.read()
    else:
        with open(args.input, "r", encoding="utf-8") as f:
            text = f.read()

    if not text.strip():
        sys.stderr.write("Input is empty.\n")
        return 1

    if args.mode == "rag" and not args.question:
        sys.stderr.write(
            "WARNING: --mode rag without --question will fall back to "
            "non-question-conditioned compression.\n"
        )

    force_tokens = [
        t.encode().decode("unicode_escape") for t in args.force_tokens.split(",")
    ]

    result = compress(
        text,
        mode=args.mode,
        rate=args.rate,
        question=args.question,
        instruction=args.instruction,
        force_tokens=force_tokens,
    )

    if args.text_only:
        print(result.get("compressed_prompt", ""))
        return 0

    if args.json:
        # Add our own metadata to the LLMLingua dict
        result["mode"] = args.mode
        result["target_rate"] = args.rate
        print(json.dumps(result, indent=2, default=str))
        return 0

    # Human-readable summary
    orig = result.get("origin_tokens", 0)
    comp = result.get("compressed_tokens", 0)
    pct = (1 - comp / max(1, orig)) * 100
    print(f"Mode:         {args.mode} ({MODELS[args.mode] or 'default'})")
    print(f"Original:     {orig:,} tokens")
    print(f"Compressed:   {comp:,} tokens")
    print(f"Reduction:    {pct:.1f}% ({result.get('ratio', '?')} compression)")
    if "saving" in result:
        print(f"LLMLingua-reported saving: {result['saving']}")
    print()
    print("--- Compressed prompt ---")
    print(result.get("compressed_prompt", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
