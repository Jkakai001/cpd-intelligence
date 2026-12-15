"""Interactive dashboard: `streamlit run app/streamlit_app.py` (needs the [dashboard] extra)."""

from __future__ import annotations

import html
from dataclasses import replace

import streamlit as st

from cpd_intel.container import build_pipeline
from cpd_intel.domain import FindingSource
from cpd_intel.rag import BM25Retriever, answer_question, build_chunks
from cpd_intel.scoring import SOURCE_PRIORITY, country_scores
from cpd_intel.viz import commitment_map, outcome_bar, region_level_bar, support_bar
from cpd_intel.viz.dashboard import headline, level_summary
from cpd_intel.viz.theme import (
    LEVEL_COLORS,
    LEVEL_ORDER,
    UN_MAP_DISCLAIMER,
    logo_data_uri,
    logo_path,
)

st.set_page_config(page_title="CPD thematic mapping", page_icon=logo_path(), layout="wide")
st.logo(logo_path(), size="large")

# Same visual language as the HTML dashboard: compact header, uppercase tile labels, cards.
st.html(
    """<style>
    .block-container{padding-top:1.4rem;max-width:1500px}
    .cpd-brand{display:flex;align-items:center;gap:14px;margin-bottom:4px}
    .cpd-brand img{height:44px}
    .cpd-brand h1{font-size:20px;margin:0;padding:0;font-weight:650;letter-spacing:-.01em}
    .cpd-brand .sub{color:#69717b;font-size:13px}
    .cpd-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-bottom:12px}
    .cpd-tile{background:#fff;border:1px solid #e2e5e9;border-radius:10px;padding:10px 12px}
    .cpd-k{font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:#69717b;font-weight:600}
    .cpd-v{font-size:24px;font-weight:650;font-variant-numeric:tabular-nums}
    .cpd-s{font-size:12px;color:#69717b}
    .cpd-lv{display:grid;grid-template-columns:1fr auto;gap:2px 10px;padding:6px 0;border-bottom:1px solid #e2e5e9;font-size:13px}
    .cpd-lv .n{font-weight:600;font-variant-numeric:tabular-nums}
    .cpd-lv .n small{color:#69717b;font-weight:500;margin-left:4px}
    .cpd-bar{grid-column:1/-1;height:6px;border-radius:3px;background:#eef1f4;overflow:hidden}
    .cpd-bar i{display:block;height:100%}
    .cpd-dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px;border:1px solid #e2e5e9}
    .cpd-disc{font-size:11px;color:#69717b}
    </style>"""
)


@st.cache_resource
def pipeline():
    return build_pipeline()


p = pipeline()
themes = {t.label: t.id for t in p.codebook.themes}

with st.sidebar:
    st.header("Filters")
    theme_label = st.selectbox("Theme", list(themes))
    theme_id = themes[theme_label]
    source_opt = st.selectbox("Evidence source", ["best available", "llm", "rule", "manual"])
    sources = SOURCE_PRIORITY if source_opt == "best available" else (FindingSource(source_opt),)
    all_scores = country_scores(p.repo, theme_id, sources)
    regions = st.multiselect("Regions", sorted(all_scores["region"].unique()))
    st.caption(f"Codebook v{p.codebook.version} · LLM configured: {p.settings.llm_enabled}")

scores = all_scores[all_scores["region"].isin(regions)] if regions else all_scores
theme = p.codebook.theme(theme_id)
outcome_labels = {o.id: o.label for o in theme.outcomes}
support_labels = {s.id: s.label for s in p.codebook.support_types}
short = theme.label.split("(")[-1].rstrip(")") if "(" in theme.label else theme.label

st.html(
    f"""<div class="cpd-brand"><img src="{logo_data_uri()}" alt="UNFPA logo"><div>
    <h1>{html.escape(short)} in UNFPA country programmes</h1>
    <div class="sub">{html.escape(theme.label)}: thematic mapping of current Country Programme
    Documents{" · " + html.escape(", ".join(regions)) if regions else ""}</div></div></div>"""
)

tab_map, tab_charts, tab_data, tab_ask = st.tabs(
    ["Map", "Regions & support", "Data table", "Ask the CPDs"]
)

with tab_map:
    left, right = st.columns([3, 1.1], gap="medium")
    with left, st.container(border=True):
        st.markdown(f"**{short} commitment in current CPDs**")
        fig = commitment_map(scores, None, outcome_labels, height=520)
        fig.update_layout(showlegend=False)
        st.plotly_chart(fig, width="stretch", theme=None)
        st.html(
            '<div class="cpd-disc">'
            + " &nbsp; ".join(
                f'<span class="cpd-dot" style="background:{LEVEL_COLORS[lv]}"></span>{lv}'
                for lv in LEVEL_ORDER
                if lv in set(scores["level_label"])
            )
            + f"<br><br>{UN_MAP_DISCLAIMER}</div>"
        )
    with right:
        st.html(
            '<div class="cpd-tiles">'
            + "".join(
                f'<div class="cpd-tile"><div class="cpd-k">{k["label"]}</div>'
                f'<div class="cpd-v">{k["value"]}</div><div class="cpd-s">{k["sub"]}</div></div>'
                for k in headline(scores)
            )
            + "</div>"
        )
        with st.container(border=True):
            st.markdown("**Countries by commitment level**")
            st.html(
                "".join(
                    f'<div class="cpd-lv"><span><span class="cpd-dot" '
                    f'style="background:{LEVEL_COLORS[lv["label"]]}"></span>{lv["label"]}</span>'
                    f'<span class="n">{lv["count"]}<small>{lv["share"]}%</small></span>'
                    f'<div class="cpd-bar"><i style="width:{lv["share"]}%;'
                    f'background:{LEVEL_COLORS[lv["label"]]}"></i></div></div>'
                    for lv in level_summary(scores)
                )
            )

with tab_charts:
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        st.markdown("**Commitment by region**")
        st.plotly_chart(region_level_bar(scores, None), width="stretch", theme=None)
    with c2, st.container(border=True):
        st.markdown("**How countries are supported** (CPDs with a commitment)")
        st.plotly_chart(support_bar(scores, support_labels, None), width="stretch", theme=None)
    if scores["outcomes"].explode().dropna().nunique() > 1:
        with st.container(border=True):
            st.markdown(f"**{short} outcomes referenced**")
            st.plotly_chart(outcome_bar(scores, outcome_labels, None), width="stretch", theme=None)

with tab_data:
    table = scores[["name", "region", "symbol", "period", "level_label", "source", "quote", "url"]]
    st.dataframe(
        table,
        width="stretch",
        hide_index=True,
        column_config={
            "name": "Country",
            "region": "Region",
            "symbol": "CPD",
            "period": "Period",
            "level_label": "Commitment",
            "source": "Evidence",
            "quote": st.column_config.TextColumn("Supporting passage", width="large"),
            "url": st.column_config.LinkColumn("Link", display_text="Open CPD"),
        },
    )
    st.download_button(
        "Download CSV",
        table.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{theme_id}_cpd_mapping.csv",
        mime="text/csv",
    )

with tab_ask:

    @st.cache_resource
    def retriever():
        paragraphs = p.repo.get_paragraphs()
        if not paragraphs:
            return None
        meta = {
            d.doc_id: {
                "symbol": d.symbol,
                "period": d.period,
                "iso3": d.countries,
                "countries": ", ".join(
                    c.name for c in p.countries.values() if c.iso3 in d.countries
                ),
            }
            for d in p.repo.list_documents()
        }
        return BM25Retriever(build_chunks(paragraphs, meta))

    index = retriever()
    if index is None:
        st.info("No documents extracted yet: run `cpd fetch` and `cpd extract`.")
    else:
        covered = {iso3 for chunk in index.chunks for iso3 in chunk.iso3}
        names = {c.name: c.iso3 for c in p.countries.values() if c.iso3 in covered}
        q1, q2 = st.columns([3, 1])
        ask_countries = q1.multiselect(
            "Limit to countries (optional)",
            sorted(names),
            help=f"{len(names)} countries and territories have a current CPD in the index.",
        )
        k = q2.slider(
            "Paragraphs to read", 5, 60, 25, help="More paragraphs: fuller lists, slower."
        )
        if "chat" not in st.session_state:
            st.session_state.chat = []
        for turn in st.session_state.chat:
            with st.chat_message(turn["role"]):
                st.markdown(turn["text"])
        question = st.chat_input("e.g. Which CPDs commit to digitising civil registration?")
        if question:
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("Searching the CPDs..."):
                    ans = answer_question(
                        question,
                        index,
                        p.llm_client,
                        k=k,
                        iso3=[names[n] for n in ask_countries] or None,
                    )
                if not ans.passages:
                    ans = replace(
                        ans,
                        text=(
                            f"Nothing found in the CPDs of: {', '.join(ask_countries)}. "
                            "Clear the country filter to search all CPDs."
                            if ask_countries
                            else "Nothing found. The country may have no current CPD in the index "
                            "(check the Countries table above), or try other wording."
                        ),
                    )
                st.markdown(ans.text)
                with st.expander(f"Source paragraphs ({len(ans.passages)})"):
                    for sc in ans.passages:
                        st.markdown(
                            f"**{sc.chunk.citation()}** {sc.chunk.countries}  \n{sc.chunk.text}"
                        )
            st.session_state.chat += [
                {"role": "user", "text": question},
                {"role": "assistant", "text": ans.text},
            ]
        if st.session_state.chat and st.button("Clear conversation"):
            st.session_state.chat = []
            st.rerun()
