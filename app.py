"""
ShopSage — E-commerce Customer Support Agent (Streamlit UI)

Run (from the repo root):
    streamlit run app.py
"""

import os
import sys
from pathlib import Path

# Make repo root importable regardless of CWD
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv

load_dotenv()

import streamlit as st

from shopsage.agent.support_agent import SupportAgent
from shopsage.rag.retriever import HybridRetriever

# ── Page config ──────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="TechMart 客服中心",
    page_icon="🛒",
    layout="centered",
)

# ── Session state ─────────────────────────────────────────────────────────────
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

if "llm_provider" not in st.session_state:
    st.session_state.llm_provider = os.getenv("DEFAULT_PROVIDER", "anthropic")

if "llm_model" not in st.session_state:
    st.session_state.llm_model = os.getenv("DEFAULT_MODEL", "claude-sonnet-4-6")


@st.cache_resource
def get_retriever() -> HybridRetriever:
    """The retriever (embedding model + ChromaDB) is heavy and read-only,
    so it is safe to share across sessions via cache_resource."""
    return HybridRetriever()


def get_agent() -> SupportAgent:
    """One agent per browser session (conversation memory must NOT be shared
    across users). Switching provider/model keeps the conversation memory."""
    cfg = (st.session_state.llm_provider, st.session_state.llm_model)
    if st.session_state.get("_agent_cfg") != cfg:
        previous = st.session_state.get("_agent")
        st.session_state._agent = SupportAgent(
            model=cfg[1],
            provider=cfg[0],
            retriever=get_retriever(),
            memory=previous.memory if previous else None,
        )
        st.session_state._agent_cfg = cfg
    return st.session_state._agent


agent = get_agent()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🛒 TechMart")
    st.markdown("### 快速測試問題")
    quick_questions = [
        "你們的退換貨政策是什麼？",
        "ORD-001 我的訂單到哪了？",
        "推薦一支預算 30000 元內的手機",
        "你們有哪些運送方式？",
        "AirPods Pro 現在多少錢？",
        "我想退貨，該怎麼做？",
    ]
    for q in quick_questions:
        if st.button(q, use_container_width=True):
            st.session_state["_quick_input"] = q

    st.divider()
    provider_options = ["anthropic", "openai", "gemini", "ollama"]
    st.selectbox(
        "LLM Provider",
        provider_options,
        key="llm_provider",
        help="gemini 有免費額度；ollama 為本地模型，完全免費",
    )
    st.text_input(
        "Model",
        key="llm_model",
        help="例如: claude-sonnet-4-6、gpt-4.1-mini、gemini-2.0-flash、qwen2.5:7b",
    )

    st.divider()
    if st.button("🗑️ 清除對話記錄", use_container_width=True):
        agent.reset()
        st.session_state.chat_history = []
        st.rerun()

    st.markdown(
        """
        <small>
        **功能特點**<br>
        ✅ Agentic RAG（知識庫檢索）<br>
        ✅ 訂單查詢（Function Calling）<br>
        ✅ 商品搜尋（工具互用）<br>
        ✅ 對話記憶（自動摘要）<br>
        ✅ Streaming 串流輸出<br>
        ✅ 真人升級判斷
        </small>
        """,
        unsafe_allow_html=True,
    )

# ── Main chat UI ──────────────────────────────────────────────────────────────
st.title("🛒 TechMart 客服中心")
st.caption(
    f"AI 智能客服 · 24/7 全天候服務 · Powered by {st.session_state.llm_provider}/{st.session_state.llm_model}"
)

# Render chat history
for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Handle quick-question button clicks
prefill = st.session_state.pop("_quick_input", None)

# Chat input
user_input = st.chat_input("請輸入您的問題...", key="chat_input")
if prefill:
    user_input = prefill

if user_input:
    # Show user message
    st.session_state.chat_history.append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    # Stream assistant response
    with st.chat_message("assistant"):
        response_text = st.write_stream(agent.chat_stream(user_input))

    st.session_state.chat_history.append(
        {"role": "assistant", "content": response_text}
    )
