"""เว็บแดชบอร์ดวิเคราะห์หลักทรัพย์ NVIDIA และ AMD (Streamlit + Plotly)
รันในเครื่อง:  streamlit run app/streamlit_app.py
"""
import streamlit as st

st.set_page_config(page_title="NVDA & AMD Stock Dashboard", page_icon="📈", layout="wide")

pages = [
    st.Page("views/overview.py", title="ภาพรวมตลาด", icon="🏠", default=True),
    st.Page("views/technical.py", title="ราคาและเทคนิค", icon="🕯️"),
    st.Page("views/risk.py", title="ผลตอบแทนและความเสี่ยง", icon="⚖️"),
    st.Page("views/compare.py", title="NVDA vs AMD", icon="🆚"),
]
st.navigation(pages).run()
