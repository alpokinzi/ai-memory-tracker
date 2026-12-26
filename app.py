"""AI Memory Tracker. Run with:  python -m streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="AI Memory Tracker", page_icon="🧠", layout="wide",
                   initial_sidebar_state="expanded")

# Sidebar navigation, grouped like an app
pages = {
    "Start here": [
        st.Page("views/home.py", title="Home", icon=":material/home:", default=True),
        st.Page("views/retail.py", title="RAM Prices", icon=":material/shopping_cart:"),
    ],
    "Dashboard": [
        st.Page("views/overview.py", title="Overview", icon=":material/dashboard:"),
        st.Page("views/memory_market.py", title="Memory Market", icon=":material/memory:"),
        st.Page("views/companies.py", title="Companies", icon=":material/monitoring:"),
        st.Page("views/supply_chain.py", title="AI Supply Chain", icon=":material/account_tree:"),
        st.Page("views/cxmt.py", title="CXMT", icon=":material/factory:"),
    ],
    "Analysis": [
        st.Page("views/research_lab.py", title="Research Lab", icon=":material/science:"),
    ],
    "Project": [
        st.Page("views/about.py", title="About me & method", icon=":material/person:"),
    ],
}
st.navigation(pages).run()
