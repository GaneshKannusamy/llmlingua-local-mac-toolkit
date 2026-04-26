<<<<<<< HEAD
# llmlingua-local-mac-toolkit
Compress Claude/OpenAI prompts locally. 30-50% token savings. Apple Silicon optimized
=======
# LLMLingua-2 Local Toolkit (Apple Silicon Mac)

Compress prompts and documents locally before sending to Claude. Tuned for M-series Macs with MPS-accelerated torch.

## What's in here

| File | What it does |
|---|---|
| `setup.sh` | Installs torch + llmlingua + dependencies into `./llmlingua-env`, pre-downloads the model, runs verify.py |
| `verify.py` | End-to-end smoke test — confirms install works, prints compression sample |
| `compress.py` | CLI compressor. Modes: `fast` (default), `balanced`, `rag`, `quality` |
| `extract.py` | Pulls plain text from `.pdf`, `.docx`, `.txt` files |
| `claude_wrapper.py` | Drop-in Anthropic SDK replacement with auto-compression |
| `requirements.txt` | Pinned versions for reproducible installs |

## One-time setup (~5–10 min, mostly downloads)

```bash
cd llmlingua-local-toolkit
bash setup.sh
```

That's it. The script:
1. Verifies Python 3.9+
2. Creates a venv at `./llmlingua-env`
3. Installs torch (with MPS support on M-series), llmlingua, anthropic SDK, pypdf, python-docx
4. Pre-downloads the multilingual BERT-base model (~700MB)
5. Runs `verify.py` to confirm compression actually works

If it succeeds you'll see `✓ All checks passed.`

**Disk needed:** ~1.5 GB total.
**If anything fails:** the script prints the failing step. Most common issue is `huggingface.co` blocked by corp VPN — disconnect or whitelist.

## Daily usage

Activate the venv first (this is the only command you need to remember):

```bash
source llmlingua-env/bin/activate
```

### Compress a text file

```bash
python compress.py --input prompt.txt --rate 0.5
```

`--rate` is the fraction of tokens to *keep*. Lower = more aggressive. Starting points:

| Content | Rate |
|---|---|
| RAG retrieved chunks | 0.4–0.6 |
| Long emails / transcripts / reports | 0.3–0.5 |
| System prompts | 0.7–0.85 |
| Few-shot examples | 0.6–0.8 |
| Code / JSON | 0.85+ or skip |

### Compress a PDF or DOCX

```bash
python extract.py thetawaves_report.pdf | python compress.py --input - --rate 0.5
```

Or save the extracted text first if you want to re-compress at multiple rates:

```bash
python extract.py thetawaves_report.pdf > report.txt
python compress.py --input report.txt --rate 0.4
python compress.py --input report.txt --rate 0.5
python compress.py --input report.txt --rate 0.6
```

### Compress with question-conditioning (better for RAG)

```bash
python compress.py --input chunks.txt --mode rag --rate 0.4 \
  --question "What's missing in the report compared to top competitors?"
```

LongLLMLingua reorders chunks by relevance to the question and applies dynamic per-chunk compression. Significantly better than uniform compression for retrieved-context scenarios.

### Auto-compression in the Anthropic SDK

One-line import swap, no other changes:

```python
# Before
from anthropic import Anthropic
client = Anthropic()

# After
from claude_wrapper import AutoCompressingAnthropic
client = AutoCompressingAnthropic(
    threshold_tokens=2000,   # don't compress prompts smaller than this
    rate=0.5,
    log_savings=True,        # prints "compressed N -> M tokens" per call
)

# Everything else identical
response = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": long_prompt}],
)
```

System prompts and assistant history are left alone (compressing those is risky for marginal benefit).

## CLI reference

### `compress.py`

```
--input PATH      Input file or '-' for stdin (required)
--mode MODE       fast (default) | balanced | rag | quality
--rate FLOAT      Target fraction of tokens to keep (0.05–0.95). Default 0.5
--question STR    User question (required for --mode rag, optional otherwise)
--instruction STR Instruction prefix to preserve uncompressed
--force-tokens    Comma-separated tokens to never drop. Default: \n,?,.,:
--json            Emit full JSON instead of summary
--text-only       Emit only compressed text (for piping)
```

### `extract.py`

```
PATH              Input file path (.pdf, .docx, .txt, .md)
--stats           Print char/token estimate to stderr
```

## Models

- **`fast`** (default): `microsoft/llmlingua-2-bert-base-multilingual-cased-meetingbank` (~700MB). CPU OK on M-series, sub-second per typical prompt.
- **`balanced`**: `microsoft/llmlingua-2-xlm-roberta-large-meetingbank` (~2.2GB). Better fidelity, especially on multilingual content. Re-run setup with `--large-model` to pre-fetch.
- **`rag`**: GPT-2-based default model with LongLLMLingua tuning. Smallest model, but the algorithm does the heavy lifting via question-conditioning.
- **`quality`**: `microsoft/phi-2` (~5GB). Slowest, most aggressive. For offline batch only.

## Troubleshooting

**"No module named torch" after running setup.sh** — you forgot to activate the venv. Run `source llmlingua-env/bin/activate` first.

**Verify.py says "fresh download" took 2+ minutes** — that's normal first run. Subsequent runs use the cached model and complete in <5 seconds.

**Compression seems weak (<10% reduction)** — your input is probably already token-dense (numbers, code, technical terms). LLMLingua-2 won't fabricate compression where the content is genuinely tight. Consider whether compression is even the right tool here, vs. summarization.

**"huggingface.co connection refused"** — corporate firewall. Either get the model whitelisted, or pre-download on a personal network and copy `~/.cache/huggingface/` to the work machine.

**Apple Silicon torch not using MPS** — verify with `python -c "import torch; print(torch.backends.mps.is_available())"`. Should print `True`. If `False`, your torch build is wrong — reinstall with plain `pip install torch` (no `--index-url`).

## What this won't do

- It won't compress code, JSON, or content with critical numbers/IDs without losing meaning. Don't try.
- It won't beat a good summarization model on tasks where you need structural rewriting, not token dropping.
- It won't make your tokenizer charges go to zero — at `rate=0.5` you save ~50% of input tokens, not 100%. Output tokens are unaffected.

## Next steps

After your first successful compression, the highest-leverage move is wiring `claude_wrapper.py` into one production codepath and measuring real spend reduction over a week. The numbers from a single compressed prompt are too noisy to trust; the numbers across 1000 calls aren't.
>>>>>>> b1a202d1 (Initial commit: LLMLingua-2 toolkit for Claude API cost reduction)
