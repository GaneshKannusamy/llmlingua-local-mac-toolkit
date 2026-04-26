#!/usr/bin/env bash
#
# setup.sh — Install LLMLingua-2 locally on Apple Silicon Mac.
#
# What this does:
#   1. Creates a Python venv in ./llmlingua-env
#   2. Installs torch (default build — includes MPS acceleration on M-series)
#   3. Installs llmlingua, anthropic SDK, pypdf, python-docx
#   4. Pre-downloads the LLMLingua-2 multilingual BERT-base model (~700MB)
#   5. Runs verify.py to confirm everything works
#
# Disk needed: ~1.5GB for torch + model
# Time:        5-10 minutes on first run (mostly downloads)
#
# Usage:
#   bash setup.sh                       # default — installs everything
#   bash setup.sh --skip-prefetch       # don't pre-download model
#   bash setup.sh --large-model         # use xlm-roberta-large (~2.2GB) instead
#   bash setup.sh --skip-verify         # skip the smoke test at the end

set -euo pipefail

PREFETCH=true
VERIFY=true
LARGE_MODEL=false
ENV_DIR="./llmlingua-env"

while [[ $# -gt 0 ]]; do
    case "$1" in
        --skip-prefetch) PREFETCH=false; shift ;;
        --skip-verify)   VERIFY=false; shift ;;
        --large-model)   LARGE_MODEL=true; shift ;;
        --env-dir)       ENV_DIR="$2"; shift 2 ;;
        -h|--help)
            sed -n '2,20p' "$0"
            exit 0 ;;
        *)
            echo "Unknown arg: $1"
            exit 1 ;;
    esac
done

# ------ Sanity checks -------------------------------------------------------

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "⚠️  This script is tuned for macOS. On Linux, replace the torch install line."
fi

ARCH="$(uname -m)"
echo "Architecture:  $ARCH"
if [[ "$ARCH" != "arm64" ]]; then
    echo "⚠️  Not Apple Silicon. Default torch install will still work but no MPS acceleration."
fi

# Find a usable Python (prefer python3.11+, fall back to python3)
PYTHON=""
for cand in python3.12 python3.11 python3.10 python3; do
    if command -v "$cand" >/dev/null 2>&1; then
        PY_VER=$("$cand" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
        # Need 3.9+
        if "$cand" -c 'import sys; sys.exit(0 if sys.version_info >= (3,9) else 1)'; then
            PYTHON="$cand"
            break
        fi
    fi
done

if [[ -z "$PYTHON" ]]; then
    echo "❌ No Python 3.9+ found. Install via: brew install python@3.12"
    exit 1
fi

echo "Python:        $PYTHON ($("$PYTHON" --version))"

# ------ Create venv ---------------------------------------------------------

if [[ ! -d "$ENV_DIR" ]]; then
    echo "Creating venv at $ENV_DIR..."
    "$PYTHON" -m venv "$ENV_DIR"
fi

# shellcheck disable=SC1091
source "$ENV_DIR/bin/activate"

python -m pip install --upgrade pip --quiet
echo "Pip:           $(pip --version | awk '{print $2}')"

# ------ Install dependencies -----------------------------------------------

echo
echo "Installing torch (Apple Silicon build with MPS support)..."
# Default torch wheel on macOS includes MPS — don't use the CPU-only index URL
pip install torch --quiet

echo "Installing llmlingua + anthropic + extractors..."
pip install --quiet \
    "llmlingua>=0.2.2" \
    "anthropic>=0.40.0" \
    "pypdf>=4.0.0" \
    "python-docx>=1.1.0"

# ------ Pre-download the model ---------------------------------------------

if $PREFETCH; then
    if $LARGE_MODEL; then
        MODEL="microsoft/llmlingua-2-xlm-roberta-large-meetingbank"
        echo
        echo "Pre-fetching xlm-roberta-large model (~2.2GB) — this is the slow step..."
    else
        MODEL="microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank"
        echo
        echo "Pre-fetching multilingual BERT-base model (~700MB) — this is the slow step..."
    fi

    python - <<PYEOF
from llmlingua import PromptCompressor
print("Loading $MODEL ...")
PromptCompressor(model_name="$MODEL", use_llmlingua2=True)
print("✓ Model cached.")
PYEOF
fi

# ------ Verify --------------------------------------------------------------

if $VERIFY; then
    echo
    echo "Running smoke test..."
    if python verify.py; then
        echo "✓ Verification passed."
    else
        echo "⚠️  Verification failed. Check the output above."
        exit 1
    fi
fi

echo
echo "============================================================"
echo "✓ LLMLingua-2 toolkit ready."
echo "============================================================"
echo
echo "Activate the venv whenever you want to use it:"
echo "  source $ENV_DIR/bin/activate"
echo
echo "Compress a text file:"
echo "  python compress.py --input report.txt --rate 0.5"
echo
echo "Compress a PDF (extract text first):"
echo "  python extract.py report.pdf | python compress.py --input - --rate 0.5"
echo
echo "Use auto-compression in the Anthropic SDK:"
echo "  python -c \"from claude_wrapper import AutoCompressingAnthropic; help(AutoCompressingAnthropic)\""
