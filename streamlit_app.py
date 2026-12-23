"""RootCause: the two pages of the app. Run with: streamlit run streamlit_app.py"""
import streamlit as st

st.set_page_config(page_title="RootCause")

page = st.navigation(
    [
        st.Page("app_pages/chat.py", title="Chat", icon=":material/chat:"),
        st.Page("app_pages/evaluation.py", title="Accuracy", icon=":material/checklist:"),
    ],
    position="top",
)
page.run()
