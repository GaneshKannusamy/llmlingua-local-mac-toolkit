# LLMLingua Local Toolkit

Compress your Claude/OpenAI prompts **before** they reach the API. Reduce input token spend by 30–50% without changing your application code.

**Real numbers from testing:** A 5,000-token marketing report compressed to 2,150 tokens (57% reduction) while preserving analytical quality. Full-stack (extract + compress): ~94% savings from the original PDF.

## What this actually does

You call the Anthropic API from your Python code. This toolkit intercepts the message, runs it through [Microsoft's LLMLingua-2](https://github.com/microsoft/LLMLingua), returns a compressed version, and sends that to Claude instead. The LLM still understands it — you just pay 30–50% less.

It does **not** work inside Claude Desktop chats (tokens get billed before any code can touch them). It works for:

- Python scripts that call the Anthropic API
- Agent systems and RAG pipelines
- Production applications that make repeated API calls
- Any workflow where you control the code sending messages to Claude

## Quick start (5 minutes)

**Requirements:** macOS (Apple Silicon or Intel), Python 3.9+, ~1.5GB disk space.

```bash
# Clone or download this repo
cd llmlingua-local-toolkit

# Run the one-time setup
bash setup.sh

# That's it. Test it:
source llmlingua-env/bin/activate
python verify.py
```

You should see:

```
✓ torch imported
✓ Apple Silicon MPS available (or CPU mode)
✓ Model loaded in 0.5s
✓ Compressed text quality checks passed
```

If setup fails, see [Troubleshooting](#troubleshooting) below.

## Use it in your code (one import swap)

**Before:**

```python
from anthropic import Anthropic
client = Anthropic()

response = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": long_prompt}],
)
```

**After:**

```python
from claude_wrapper import AutoCompressingAnthropic

client = AutoCompressingAnthropic(
    threshold_tokens=2000,    # don't compress prompts smaller than this
    rate=0.5,                 # keep ~50% of tokens
    log_savings=True,         # print "compressed N → M tokens" per call
)

# Everything else is identical
response = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=1024,
    messages=[{"role": "user", "content": long_prompt}],
)
```

Messages above the threshold get compressed automatically. Short prompts skip compression (no point paying the latency). Output tokens are unaffected.

## What happened in the test

We validated this on a real-world document: a 20-page AEO (Answer Engine Optimization) report with technical recommendations, implementation code, and competitive analysis.

| Metric | Value |
|---|---|
| Original report | 5,000 tokens |
| Compressed at rate=0.5 | 2,150 tokens |
| Reduction | 57% |
| Quality verdict | Passed (same five competitors identified, same gap analysis, same roadmap) |
| $ saved per 1k calls (Sonnet) | $8.55 |
| $ saved per 10k calls | $85.50 |

The A/B test: compressed text → Claude Desktop → same analysis question → scored against uncompressed baseline. Compression held.

**Full-stack math** (if you also optimize extraction):

| Stage | Tokens | Savings |
|---|---|---|
| Original PDF to Claude | 36,000 | — |
| Extract to text first | 5,000 | 86% |
| Extract + compress (rate=0.5) | 2,150 | 94% |

Extraction does most of the work; compression multiplies on top.

## CLI tools (compress without code)

Compress a document before pasting it into Claude Desktop, or for standalone analysis:

```bash
source llmlingua-env/bin/activate

# Compress a text file
python compress.py --input prompt.txt --rate 0.5 --mode fast

# Compress a PDF or DOCX
python extract.py report.pdf | python compress.py --input - --rate 0.5

# Get just the compressed text (for copy-paste)
python compress.py --input report.txt --rate 0.5 --mode fast --text-only | pbcopy

# JSON output for scripts
python compress.py --input prompt.txt --rate 0.5 --mode fast --json
```

## Choosing the right rate

`rate` is the fraction of tokens to **keep**. Lower = more aggressive compression.

| Content type | Recommended rate | Why |
|---|---|---|
| RAG retrieved chunks | 0.4–0.6 | Lots of redundancy; AI engines can reconstruct |
| Long emails, transcripts | 0.3–0.5 | Verbose by nature; compression is safe |
| Document Q&A (single doc) | 0.5–0.7 | Mid-density; preserve detail |
| Few-shot examples | 0.6–0.8 | Format matters; don't over-compress |
| System prompts | 0.7–0.85 | Instructions are dense; risky to compress |
| Code, JSON, SQL | 0.85+ or skip | Compression breaks syntax |

**How to find your rate:**

```bash
# Test three rates on your document
python compress.py --input myfile.txt --rate 0.7 --mode fast
python compress.py --input myfile.txt --rate 0.5 --mode fast
python compress.py --input myfile.txt --rate 0.3 --mode fast
```

Paste the outputs into Claude, run your actual task, score them. Pick the most aggressive rate that still passes your quality bar. Don't assume the 0.5 from our test applies to your workload — it's workload-specific.

## How compression actually works

LLMLingua-2 uses a small language model (BERT-class encoder) to score every token in your prompt by importance. Unimportant tokens (filler words, redundant phrasing, verbose conjunctions) are dropped. The core meaning stays intact because the LLM can reconstruct from context.

This is different from summarization — it preserves the original structure and facts, just removes verbosity. A 2000-token system prompt becomes 1400 tokens; a 5000-token document context becomes 2150 tokens.

**What it doesn't compress:**

- Numbers, IDs, codes (atomic)
- Negations ("do not", "not including") — a single-token drop changes meaning
- Citations and exact quotes
- Code blocks
- Structured data (JSON, XML)

If your content is mostly numbers or code, compression won't help (you'd see <5% savings). The math works on prose and conversational context.

## Where this wins and where it doesn't

### This wins:

- You make the same API call many times (agents, loops) — compression cost amortizes
- Your prompt is 2000+ tokens and mostly prose
- You control the code that calls the API
- You're optimizing for dollars, not latency (compression adds ~0.5–2s per call)
- You have time to A/B test your specific workload before deploying

### This doesn't win:

- One-off Claude Desktop chats (tokens billed before code can touch them)
- Very short prompts (<500 tokens — compression latency > savings)
- Code/JSON-heavy prompts (almost nothing to compress)
- You need sub-100ms latency per call
- Your organization forbids third-party models running locally

## Requirements

**Python:** 3.9 or later. Check:

```bash
python3 --version
```

**Disk:** ~1.5GB for torch + model weights. Allocated under `./llmlingua-env/` and `~/.cache/huggingface/`.

**Network:** First run downloads the model (~700MB) from HuggingFace. Subsequent runs use cache. If `huggingface.co` is blocked by your firewall, you'll need to either whitelist it or download the model on a personal network and copy `~/.cache/huggingface/` to your work machine.

**Performance:** Apple Silicon Macs (M1+) get MPS-accelerated compression (~2–4s per typical 5K-token prompt). Intel Macs run on CPU (~5–10s). Both are acceptable for API-call workloads where the LLM latency dominates.

## Troubleshooting

**"torch not compiled with CUDA enabled"**

You hit the `device_map="cuda"` bug. Make sure you're running the latest version of `compress.py` and `claude_wrapper.py` from this repo. They should include `device_map="cpu"` as default. If not, manually update both files to pass `device_map="cpu"` to `PromptCompressor()`.

Alternatively:
```bash
export LLMLINGUA_DEVICE=cpu
python compress.py --input prompt.txt --rate 0.5
```

**"Model failed to load: Cannot access gated repo"**

The repository you're trying to download requires a HuggingFace token (usually phi-2 or Llama-2). This kit defaults to bert-base-multilingual (ungated), so you shouldn't hit this. If you do, either:

1. Set `--mode fast` (default, uses bert-base)
2. Get a HuggingFace token and run `huggingface-cli login`

**"No module named 'torch'"**

Setup didn't complete. Run:

```bash
source llmlingua-env/bin/activate
pip install torch --quiet
pip install llmlingua anthropic --quiet
```

**"Verify.py says 'fresh download' took 5+ minutes"**

Normal on first run. The model (~700MB) is downloading from HuggingFace. Subsequent runs cache it locally and run in <5s. If it's truly stuck (no progress for 10+ minutes), kill it and check your network — HuggingFace might be slow or unreachable.

**"MPS model load failed: NotImplementedError"**

Some BERT operations aren't implemented in Apple's MPS GPU. Fallback to CPU:

```bash
export LLMLINGUA_DEVICE=cpu
python verify.py
```

CPU is plenty fast for bert-base anyway — you'll get sub-second compression.

**"Anthropic API key not found"**

Make sure `ANTHROPIC_API_KEY` is set:

```bash
echo $ANTHROPIC_API_KEY
# If empty, set it:
export ANTHROPIC_API_KEY="sk-ant-..."
```

If you use `claude_wrapper.py` in your code, it reads this env var automatically.

## Files in this toolkit

| File | What it does |
|---|---|
| `setup.sh` | One-time installer (venv + torch + llmlingua + model prefetch) |
| `verify.py` | Smoke test confirming compression works |
| `compress.py` | CLI compressor (real LLMLingua-2, runs locally) |
| `extract.py` | PDF/DOCX text extractor (feeds into compress.py) |
| `claude_wrapper.py` | Drop-in Anthropic SDK replacement (one import swap) |
| `requirements.txt` | Pinned dependencies (reproducible installs) |
| `README.md` | This file |

## How to contribute / report issues

- **Bug:** Create a GitHub issue with your Python version, macOS version, and error trace.
- **Feature request:** Open an issue describing the use case.
- **Better A/B results on your workload:** Share your before/after numbers, compression rate, and whether quality held. This helps everyone calibrate expectations.

## Cost & legal

This toolkit is **free to use**. It runs the Microsoft LLMLingua-2 model locally on your machine.

**What costs you money:** Your Anthropic API calls (which this toolkit reduces). Setup and use of this toolkit itself is free.

**Legal:** The LLMLingua model is open-source (Apache 2.0). The wrapper code here is MIT. Use at will.

## Real examples

### Claims processing (high-volume RAG)

A claims org processes 1,000 claim documents per day. Each document is:
- Retrieved context (3-5 prior similar claims): ~1500 tokens
- Current claim narrative: ~800 tokens
- Questions for Claude: ~200 tokens
- Total: ~2,500 tokens per call

Compressing at rate=0.4 (aggressive for context, gentle on the claim itself):

```python
client = AutoCompressingAnthropic(threshold_tokens=1000, rate=0.4)
```

Expected savings: ~40% of the context portion (~600 tokens saved per call).

At 1,000 calls/day × 30 days × $0.003/1K compressed tokens = ~$18/month saved. Not huge per-message, but compounded across a team and over a year, it's real infrastructure savings.

### Translation with multilingual context

A translation script processes Siddhar Tamil verses with accompanying Sanskrit commentary and English glossaries. Each prompt is:
- System prompt (instruction to translate like a Tamil Pandit): ~400 tokens
- Prior translation examples (few-shot): ~800 tokens
- English contextual notes: ~600 tokens
- The Tamil verse itself (never compress): ~300 tokens
- Total: ~2,100 tokens

Compressing at rate=0.6 (gentle — preserve meaning of commentary):

```python
client = AutoCompressingAnthropic(threshold_tokens=2000, rate=0.6)
```

Expected savings: ~30% of the context (~200 tokens saved per translation).

At 5 translations per day × 365 days × $0.0015/1K compressed tokens = ~$2.74/year. Marginal per-call, but meaningful if you're translating at scale.

### One-off document analysis (Claude Desktop-only use case)

You paste a report into Claude Desktop and ask a question. Compression doesn't help here because tokens are billed before extraction.

**Instead:** Use the CLI to compress the report first, then paste the compressed text + a fresh Claude Desktop window.

```bash
python extract.py research_paper.pdf | python compress.py --input - --rate 0.5 --text-only | pbcopy
# Now paste into Claude Desktop
```

This works, but it's manual. If you do this repeatedly, the `AutoCompressingAnthropic` wrapper in your own Python scripts is where the real value lives.

## Next steps

1. **Run `setup.sh` and `verify.py`** to confirm it works on your machine.
2. **Pick a real workload from your code** — claims analysis, translation, retrieval-augmented generation, whatever is most token-heavy.
3. **A/B test three rates** on a representative sample. Measure quality on the downstream task, not on similarity to the original.
4. **Wire `AutoCompressingAnthropic` into that workflow** (one import swap) and run for a week with `log_savings=True`.
5. **Check the numbers.** Is the token savings meaningful? Does latency matter? Are there quality regressions?

If yes to all three, you have a new permanent optimization in your pipeline. If no, you've learned something valuable about your workload and you can turn it off (set `threshold_tokens=999999` to disable without removing the wrapper).

## Questions?

- **How do I know if this will work for my use case?** Run `verify.py`, then test on a real example. A/B is the only ground truth.
- **Why local instead of a cloud API?** Because you control the code. No dependency on a third-party compression service. Faster (no network round trip). No cost per compression.
- **Can I deploy this to production?** Yes. `AutoCompressingAnthropic` works the same whether your code runs locally or on a server. For Fargate/Lambda, the model (~700MB) downloads on first cold start; subsequent calls use cache.
- **What if my organization forbids running LLMLingua locally?** Use the CLI to compress manually, or ask your org to allow the model. LLMLingua-2 is open-source and widely deployed.

---

Built by a Principal AI Architect who got tired of watching token spend on verbose prompts. Tested on real documents. Shared because A/B validation beats vendor benchmarks.
