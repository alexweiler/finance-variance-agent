"""Chat screen for the Weiler Foods finance agent.

Usage (from the project folder):
    streamlit run python/app.py
"""

import os
from pathlib import Path

import anthropic
import streamlit as st
from dotenv import load_dotenv

import agent

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

st.set_page_config(page_title="Weiler Foods Finance Agent", page_icon="📊")

SAMPLE_QUESTIONS = [
    "Why did we miss budget in October 2026?",
    "How much of Monterrey's October miss came from exchange rates?",
    "Which location had the largest miss in October 2026?",
    "What is the full-year 2026 outlook versus budget?",
    "What will our profit be in 2027?",
]


@st.cache_resource
def get_client():
    return anthropic.Anthropic()


@st.cache_resource
def get_connection():
    return agent.connect()


if not os.getenv("ANTHROPIC_API_KEY"):
    st.error("ANTHROPIC_API_KEY is missing. Add it to the .env file.")
    st.stop()

if "chat" not in st.session_state:
    st.session_state.chat = []      # what's shown on screen
    st.session_state.history = []   # what's sent to Claude

with st.sidebar:
    st.header("Weiler Foods")
    st.caption("Fictional company. All data is invented.")
    st.subheader("Try asking")
    clicked = None
    for sample in SAMPLE_QUESTIONS:
        if st.button(sample, use_container_width=True):
            clicked = sample
    st.divider()
    if st.button("Start over", use_container_width=True):
        st.session_state.chat = []
        st.session_state.history = []
        st.rerun()
    st.caption("Every number comes from a read-only SQL query, shown under each answer.")

st.title("Finance Agent")
st.caption("Ask about Weiler Foods' results, budget and forecast.")


def show_queries(queries):
    if queries:
        with st.expander(f"SQL behind this answer ({len(queries)} "
                         f"{'query' if len(queries) == 1 else 'queries'})"):
            for query in queries:
                st.code(query.strip(), language="sql")


for message in st.session_state.chat:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        show_queries(message.get("queries"))

question = st.chat_input("Ask a question") or clicked
if question:
    st.session_state.chat.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Querying the data..."):
            try:
                answer, queries = agent.ask(get_client(), get_connection(), question,
                                            st.session_state.history)
            except Exception as exc:
                answer, queries = f"Something went wrong: {exc}", []
        # Dollar signs would otherwise be read as math formatting
        answer = answer.replace("$", r"\$")
        st.markdown(answer)
        show_queries(queries)
    st.session_state.chat.append({"role": "assistant", "content": answer,
                                  "queries": queries})
