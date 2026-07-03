# 🛒 ShopSage — E-Commerce Customer Support Agent

An AI customer-support agent for a fictional Taiwanese electronics retailer (**TechMart**), demonstrating the **RAG + Tool Use + Conversation Memory** agentic pattern with a streaming Streamlit chat UI.

> Runs **100% free** with Google Gemini's free tier or a local Ollama model — no paid API required.

---

## Architecture

```
User Input
    │
    ▼
┌─────────────────────────────────────────────────────────┐
│  SupportAgent  (streaming tool-use loop)                │
│                                                         │
│  ┌─────────────┐   tool call    ┌──────────────────┐   │
│  │     LLM     │ ─────────────► │  Tool Router     │   │
│  │  (any prov.)│ ◄───────────── │                  │   │
│  └─────────────┘   tool result  │  search_kb       │   │
│         │                       │  lookup_order    │   │
│         ▼                       │  search_products │   │
│  ┌─────────────┐                │  escalate        │   │
│  │  Streaming  │                └──────┬───────────┘   │
│  │   Output    │                       │               │
│  └─────────────┘              ┌────────▼────────┐      │
│                               │  HybridRetriever │      │
│  ┌─────────────┐              │  BM25 (jieba) +  │      │
│  │ Conversation│              │  Semantic embed  │      │
│  │   Memory    │              │  RRF Fusion      │      │
│  │ (sliding w.)│              └──────────────────┘      │
│  └─────────────┘                                        │
└─────────────────────────────────────────────────────────┘
```

**Key components**

- **HybridRetriever** — BM25 keyword search (jieba Chinese tokenization) + semantic embeddings (`paraphrase-multilingual-MiniLM-L12-v2`) fused via Reciprocal Rank Fusion, with per-session LRU caching
- **Multi-provider tool use** — Anthropic (native streaming + `tool_use`), OpenAI / Gemini / Ollama / new-api (OpenAI-compatible function calling) behind one abstraction (`llm_provider.py`)
- **ConversationMemory** — sliding window with automatic LLM summarization of older turns; memory survives provider/model switches mid-conversation

---

## Setup

### Prerequisites

- Python 3.11+
- One LLM backend — free options:
  - **Gemini free tier**: get a key at https://aistudio.google.com/app/apikey
  - **Ollama (fully local, no key)**: install from https://ollama.com then `ollama pull qwen2.5:7b`

### Installation

```bash
git clone https://github.com/jory97/ShopSage.git
cd ShopSage

# Recommended: dedicated virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

pip install -r requirements.txt

# Configure environment
copy .env.example .env        # Windows (cp on macOS/Linux)
# then edit .env — the default config uses Gemini's free tier

# Build the knowledge base (first run downloads the embedding model, ~400 MB)
python -m shopsage.rag.ingest
```

### Run

```bash
streamlit run app.py
```

Opens at `http://localhost:8501`. Use the sidebar to switch LLM provider/model at runtime — the conversation is preserved across switches.

### Run tests

```bash
python -m unittest discover -s tests -v
```

---

## Configuration

All settings live in `.env` (copy from `.env.example`):

| Variable | Description | Default |
|---|---|---|
| `DEFAULT_PROVIDER` | `gemini` / `ollama` / `anthropic` / `openai` / `new-api` | `gemini` |
| `DEFAULT_MODEL` | Model name for the selected provider | `gemini-2.0-flash` |
| `SUMMARIZE_MODEL` | Optional fast model for memory summarization | falls back to `DEFAULT_MODEL` |
| `GEMINI_API_KEY` | Google Gemini API key (**free tier**) | — |
| `OLLAMA_BASE_URL` | Local Ollama endpoint (**free**, no key) | `http://localhost:11434/v1` |
| `ANTHROPIC_API_KEY` | Anthropic API key (optional, paid) | — |
| `OPENAI_API_KEY` | OpenAI API key (optional, paid) | — |
| `NEW_API_BASE_URL` / `NEW_API_KEY` | Self-hosted new-api gateway (optional) | — |

---

## Project Structure

```
ShopSage/
├── app.py                       # Streamlit UI entry point
├── llm_provider.py              # Multi-provider LLM abstraction (incl. free Gemini/Ollama)
├── requirements.txt
├── .env.example
│
├── shopsage/
│   ├── agent/
│   │   ├── support_agent.py     # Streaming + tool-use loop (all providers)
│   │   └── memory.py            # Sliding-window conversation memory
│   ├── rag/
│   │   ├── ingest.py            # Build ChromaDB from markdown documents
│   │   └── retriever.py         # Hybrid BM25 + semantic retriever (RRF)
│   ├── tools/
│   │   └── order_tool.py        # Mock order lookup & product search tools
│   └── data/                    # Source documents (FAQ, policies, products)
│
└── tests/
```

---

## Design Notes & Optimizations

| Area | Decision |
|---|---|
| Embedding model | `paraphrase-multilingual-MiniLM-L12-v2` — handles zh-TW + EN in one model |
| BM25 tokenization | jieba Chinese word segmentation (whitespace fallback if unavailable) |
| Retrieval fusion | Reciprocal Rank Fusion of BM25 + semantic rankings |
| Retriever cache | `lru_cache` — identical queries within a session are free |
| Tool execution | `ThreadPoolExecutor` — parallel when the model requests multiple tools |
| Product search | jieba tokenization + zh→category synonym map（「手機」→ `smartphones`）; no-match returns empty instead of unrelated fallback items, so the agent never invents recommendations |
| Agent lifecycle | Heavy retriever shared via `st.cache_resource`; agent + memory are per-session (`st.session_state`) so users never share conversation state |
| Grounding | System prompt forbids answering prices/stock/status without a tool result |
| Escalation | Dedicated `escalate_to_human` tool with explicit trigger criteria |

### Free-tier friendly

- Default configuration uses **Gemini free tier** (via its OpenAI-compatible endpoint for function calling)
- **Ollama** support for fully local, offline-capable inference (`qwen2.5:7b` recommended for zh-TW)
- Embeddings, BM25, and the vector store are all local and free
