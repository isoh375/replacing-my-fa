import streamlit as st

from fa import constants as c
from fa import news
from views.common import md, plan, sgd

pl = plan()

st.title("Schemes and news")
st.markdown(
    "Schemes that apply to you, picked by rules run against your fact-find, with the "
    "reason in your own numbers. Each is a screen, not an eligibility ruling: follow the "
    "official link before acting."
)


@st.cache_data(ttl=3600, show_spinner=False)
def headlines(topic: str, query: str):
    return news.fetch(topic, query)


categories = list(dict.fromkeys(s.category for s, _ in pl.matches))
for category in categories:
    st.subheader(category)
    for scheme, match in (sm for sm in pl.matches if sm[0].category == category):
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.markdown(f"**{scheme.name}**")
            left.markdown(md(scheme.summary))
            left.markdown(md(f"*Why it applies to you:* {match.why}"))
            if match.value:
                right.metric(match.value_label[0].upper() + match.value_label[1:], sgd(match.value))
            left.markdown(f"[Official page]({scheme.url})")

st.subheader("Recent news on your schemes")
if st.toggle("Load headlines", value=False,
             help="Fetches the past 30 days from Google News. Only the scheme names are sent."):
    found = False
    with st.spinner("Fetching headlines"):
        for scheme, _ in pl.matches:
            items = headlines(scheme.name, scheme.news_query)
            if not items:
                continue
            found = True
            st.markdown(f"**{scheme.name}**")
            for h in items:
                st.markdown(f"- [{md(h.title)}]({h.link})  \n"
                            f"  {h.source} · {h.published:%d %b %Y}")
    if not found:
        st.info("No headlines could be loaded. Check your internet connection and try again.")

st.caption(f"Scheme rules and amounts from HDB, CPF Board, IRAS and MAS. Checked {c.AS_OF}.")
