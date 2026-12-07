import streamlit as st
import sqlite3
import pandas as pd
import plotly.graph_objects as go
from pathlib import Path

DB_PATH = Path(__file__).parent / "jolts.db"

INDUSTRY_LABELS = {
    "000000": "Total nonfarm",
    "100000": "Total private",
    "110099": "Mining & logging",
    "230000": "Construction",
    "300000": "Manufacturing",
    "320000": "Durable goods",
    "340000": "Nondurable goods",
    "400000": "Trade, transport & utilities",
    "420000": "Wholesale trade",
    "440000": "Retail trade",
    "480099": "Transportation & warehousing",
    "510000": "Information",
    "510099": "Financial activities",
    "520000": "Finance & insurance",
    "530000": "Real estate",
    "540099": "Professional & business services",
    "600000": "Education & health services",
    "610000": "Private educational services",
    "620000": "Health care & social assistance",
    "700000": "Leisure & hospitality",
    "710000": "Arts & entertainment",
    "720000": "Accommodation & food services",
    "810000": "Other services",
    "900000": "Government",
    "910000": "Federal",
    "920000": "State & local",
    "923000": "State & local education",
    "929000": "State & local excl. education",
}

INDUSTRY_GROUPS = {
    "Aggregates":        ["000000", "100000"],
    "Goods-producing":   ["110099", "230000", "300000", "320000", "340000"],
    "Trade & transport": ["400000", "420000", "440000", "480099"],
    "Private services":  ["510000", "510099", "520000", "530000", "540099",
                          "600000", "610000", "620000", "700000", "710000",
                          "720000", "810000"],
    "Government":        ["900000", "910000", "920000", "923000", "929000"],
}

DEFAULT_ON = {"000000", "700000", "540099", "300000", "900000"}

INDUSTRY_COLORS = {
    "000000": "#1E293B",
    "700000": "#EF4444",
    "540099": "#2563EB",
    "300000": "#059669",
    "900000": "#D97706",
    "620000": "#DB2777",
    "440000": "#0891B2",
    "230000": "#92400E",
    "510099": "#0D9488",
    "810000": "#6366F1",
}
FALLBACK_COLORS = [
    "#374151", "#6B7280", "#9CA3AF", "#64748B",
    "#78716C", "#71717A", "#737373", "#6B7280",
]

st.set_page_config(
    page_title="Workforce Attrition Signals",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
/* hide Streamlit chrome */
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"],
header[data-testid="stHeader"] {
    display: none !important;
}

/* sidebar: always visible, no collapse */
[data-testid="stSidebar"] {
    transform: none !important;
    width: 15rem !important;
    min-width: 15rem !important;
}
/* hide collapse button */
[data-testid="stSidebarCollapseButton"] {
    display: none !important;
}

/* Page */
.stApp { background: #FFFFFF; }
.block-container { padding: 1rem 2.5rem 2rem 1.5rem !important; max-width: 100%; }

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    background: #F8FAFC !important;
    border-right: 1px solid #E2E8F0 !important;
}
[data-testid="stSidebar"] > div:first-child {
    padding: 1.5rem 1rem 1rem 1rem;
}

.sidebar-title {
    font-size: 14px;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.2px;
    margin: 0 0 2px 0;
    line-height: 1.3;
}
.sidebar-sub {
    font-size: 11px;
    color: #94A3B8;
    margin: 0;
    line-height: 1.4;
}
.sidebar-section-label {
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 1px;
    color: #94A3B8;
    margin: 14px 0 5px 0;
    display: block;
}

/* checkboxes */
.stCheckbox { margin-bottom: -6px !important; }
.stCheckbox label p {
    font-size: 13px !important;
    color: #374151 !important;
    font-weight: 400 !important;
}
.stCheckbox svg { color: #334155 !important; }

/* Year range slider label */
[data-testid="stSlider"] label {
    font-size: 10px !important;
    font-weight: 700 !important;
    text-transform: uppercase !important;
    letter-spacing: 1px !important;
    color: #94A3B8 !important;
}

/* ── KPI bar ── */
.kpi-bar {
    display: flex;
    padding: 18px 0;
    border-top: 1px solid #E2E8F0;
    border-bottom: 1px solid #E2E8F0;
    margin: 14px 0 20px 0;
    gap: 0;
}
.kpi-cell {
    flex: 1;
    padding-right: 32px;
    margin-right: 32px;
    border-right: 1px solid #E2E8F0;
}
.kpi-cell:last-child { border-right: none; padding-right: 0; margin-right: 0; }
.kpi-label {
    display: block;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.9px;
    color: #94A3B8;
    margin-bottom: 5px;
}
.kpi-value {
    display: block;
    font-size: 28px;
    font-weight: 700;
    color: #0F172A;
    line-height: 1;
    letter-spacing: -0.5px;
}
.kpi-value.small { font-size: 18px; line-height: 1.2; padding-top: 4px; }
.kpi-delta {
    display: block;
    font-size: 11px;
    color: #94A3B8;
    margin-top: 5px;
}
.kpi-delta.green { color: #16A34A; }
.kpi-delta.red   { color: #DC2626; }

/* ── Page header ── */
.page-title {
    font-size: 20px;
    font-weight: 700;
    color: #0F172A;
    letter-spacing: -0.4px;
    margin: 0 0 4px 0;
}
.page-sub {
    font-size: 12px;
    color: #94A3B8;
    margin: 0;
}

/* ── Chart title (above Plotly canvas, no overlap risk) ── */
.chart-title {
    font-size: 13px;
    font-weight: 600;
    color: #0F172A;
    margin: 0 0 4px 0;
    line-height: 1.4;
}

/* ── Tabs ── */
[data-baseweb="tab-list"] {
    background: transparent !important;
    border-bottom: 1px solid #E2E8F0 !important;
    gap: 0 !important;
}
[data-baseweb="tab"] {
    background: transparent !important;
    color: #94A3B8 !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    padding: 10px 18px !important;
    border-bottom: 2px solid transparent !important;
    margin-bottom: -1px !important;
}
[aria-selected="true"][data-baseweb="tab"] {
    color: #0F172A !important;
    border-bottom: 2px solid #0F172A !important;
    font-weight: 600 !important;
    background: transparent !important;
}
button[data-baseweb="tab"]:hover { color: #374151 !important; }
</style>
""", unsafe_allow_html=True)


# ── Helpers ───────────────────────────────────────────────────────────────────

@st.cache_data
def year_bounds():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    row = conn.execute("SELECT MIN(year), MAX(year) FROM metric_quits_rate").fetchone()
    conn.close()
    return int(row[0]), int(row[1])


@st.cache_data
def load_quits():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql(
        "SELECT industry_code, year, period, quits_rate FROM metric_quits_rate WHERE period LIKE 'M%'", conn
    )
    conn.close()
    df["date"] = pd.to_datetime(df["year"].astype(str) + "-" + df["period"].str[1:].str.zfill(2) + "-01")
    return df


@st.cache_data
def load_layoffs():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql(
        "SELECT industry_code, year, period, layoffs_rate FROM metric_layoffs_rate WHERE period LIKE 'M%'", conn
    )
    conn.close()
    df["date"] = pd.to_datetime(df["year"].astype(str) + "-" + df["period"].str[1:].str.zfill(2) + "-01")
    return df


@st.cache_data
def load_ratio():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql(
        """SELECT industry_code, year, period, ratio
           FROM metric_quits_layoffs_ratio
           WHERE period LIKE 'M%' AND ratio IS NOT NULL""", conn
    )
    conn.close()
    df["date"] = pd.to_datetime(df["year"].astype(str) + "-" + df["period"].str[1:].str.zfill(2) + "-01")
    df["industry"] = df["industry_code"].map(INDUSTRY_LABELS).fillna(df["industry_code"])
    return df


@st.cache_data
def load_vs2019():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql("SELECT * FROM metric_quits_vs_2019 WHERE avg_2019 IS NOT NULL", conn)
    conn.close()
    df["industry"] = df["industry_code"].map(INDUSTRY_LABELS).fillna(df["industry_code"])
    return df


@st.cache_data
def load_volatility():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    df = pd.read_sql("SELECT * FROM metric_volatility_rank ORDER BY rank", conn)
    conn.close()
    df["industry"] = df["industry_code"].map(INDUSTRY_LABELS).fillna(df["industry_code"])
    return df


def get_color(code, idx=0):
    return INDUSTRY_COLORS.get(code, FALLBACK_COLORS[idx % len(FALLBACK_COLORS)])


def chart_layout(height=500):
    return dict(
        height=height,
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(family="system-ui, -apple-system, sans-serif", size=12, color="#374151"),
        margin=dict(l=0, r=10, t=36, b=48),
        hovermode="x unified",
        xaxis=dict(
            showgrid=False, zeroline=False,
            tickfont=dict(size=11, color="#94A3B8"),
            linecolor="#E2E8F0", linewidth=1,
        ),
        yaxis=dict(
            showgrid=True, gridcolor="#F1F5F9", gridwidth=1,
            zeroline=False, tickfont=dict(size=11, color="#94A3B8"),
            rangemode="tozero",
        ),
        legend=dict(
            orientation="h", yanchor="top", y=-0.12, xanchor="left", x=0,
            font=dict(size=11, color="#374151"),
            bgcolor="rgba(255,255,255,0)",
            borderwidth=0,
        ),
        hoverlabel=dict(
            bgcolor="white", bordercolor="#E2E8F0",
            font_size=12, font_color="#0F172A",
        ),
    )


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown('<p class="sidebar-title">Workforce Attrition Signals</p>', unsafe_allow_html=True)
    st.markdown('<p class="sidebar-sub">BLS JOLTS · Jan 2005 to present<br>Seasonally adjusted</p>', unsafe_allow_html=True)

    st.divider()

    mn, mx = year_bounds()
    year_range = st.slider("Year range", mn, mx, (mn, mx))

    st.divider()

    selected_codes = []
    for group_name, codes in INDUSTRY_GROUPS.items():
        st.markdown(f'<span class="sidebar-section-label">{group_name}</span>', unsafe_allow_html=True)
        for code in codes:
            if st.checkbox(INDUSTRY_LABELS[code], value=(code in DEFAULT_ON), key=f"ind_{code}"):
                selected_codes.append(code)


# ── Load data ─────────────────────────────────────────────────────────────────

qdf_all  = load_quits()
ldf_all  = load_layoffs()
vs2019   = load_vs2019()
vol      = load_volatility()
ratio_df = load_ratio()

total        = vs2019[vs2019["industry_code"] == "000000"]
latest_quits = float(total["avg_latest_12"].iloc[0]) if len(total) else 0.0
diff_vs_2019 = float(total["diff_vs_2019"].iloc[0])  if len(total) else 0.0
avg_2019_val = float(total["avg_2019"].iloc[0])       if len(total) else 0.0

peak_row     = ldf_all[ldf_all["industry_code"] == "000000"].nlargest(1, "layoffs_rate")
peak_layoffs = float(peak_row["layoffs_rate"].iloc[0]) if len(peak_row) else 0.0
peak_date    = peak_row["date"].iloc[0].strftime("%b %Y") if len(peak_row) else "N/A"

most_volatile     = vol.iloc[0]["industry"]                  if len(vol) else "N/A"
most_volatile_std = float(vol.iloc[0]["std_dev_quits_rate"]) if len(vol) else 0.0


# ── Page header ───────────────────────────────────────────────────────────────

st.markdown('<p class="page-title">Workforce Attrition Signals</p>', unsafe_allow_html=True)
st.markdown(
    '<p class="page-sub">Monthly quits, layoffs, and turnover patterns across 28 industries &nbsp;·&nbsp; '
    '2005 to present &nbsp;·&nbsp; Seasonally adjusted &nbsp;·&nbsp; Source: BLS JOLTS</p>',
    unsafe_allow_html=True,
)

# ── KPI bar ───────────────────────────────────────────────────────────────────

if diff_vs_2019 < 0:
    delta_class = "green"
    delta_arrow = "↓"
else:
    delta_class = "red"
    delta_arrow = "↑"

st.markdown(f"""
<div class="kpi-bar">
  <div class="kpi-cell">
    <span class="kpi-label">Quits rate</span>
    <span class="kpi-value">{latest_quits:.2f}%</span>
    <span class="kpi-delta {delta_class}">{delta_arrow} {abs(diff_vs_2019):.2f} pp vs 2019</span>
  </div>
  <div class="kpi-cell">
    <span class="kpi-label">2019 baseline</span>
    <span class="kpi-value">{avg_2019_val:.2f}%</span>
    <span class="kpi-delta">Pre-pandemic annual avg</span>
  </div>
  <div class="kpi-cell">
    <span class="kpi-label">Peak layoffs rate</span>
    <span class="kpi-value">{peak_layoffs:.1f}%</span>
    <span class="kpi-delta">Total nonfarm &nbsp;·&nbsp; {peak_date}</span>
  </div>
  <div class="kpi-cell">
    <span class="kpi-label">Most volatile industry</span>
    <span class="kpi-value small">{most_volatile}</span>
    <span class="kpi-delta">Quits std dev &nbsp;{most_volatile_std:.2f} pp</span>
  </div>
</div>
""", unsafe_allow_html=True)


# ── Tabs ──────────────────────────────────────────────────────────────────────

tab1, tab2, tab3, tab4 = st.tabs([
    "Quits rate over time",
    "Layoffs & turnover",
    "vs 2019 baseline",
    "Volatility ranking",
])


# Tab 1 - quits rate

with tab1:
    if not selected_codes:
        st.info("Select at least one industry in the sidebar.")
    else:
        qdf = qdf_all[
            (qdf_all["industry_code"].isin(selected_codes)) &
            (qdf_all["year"] >= year_range[0]) &
            (qdf_all["year"] <= year_range[1])
        ].sort_values("date")

        fig = go.Figure()
        for i, code in enumerate(selected_codes):
            sub = qdf[qdf["industry_code"] == code]
            if sub.empty:
                continue
            name  = INDUSTRY_LABELS.get(code, code)
            color = get_color(code, i)
            lw    = 2.5 if code == "000000" else 1.6

            fig.add_trace(go.Scatter(
                x=sub["date"], y=sub["quits_rate"],
                name=name, mode="lines",
                line=dict(color=color, width=lw),
                hovertemplate=f"<b>{name}</b>: %{{y:.2f}}%<extra></extra>",
            ))

        fig.add_vrect(
            x0="2020-01-01", x1="2020-07-01",
            fillcolor="#EF4444", opacity=0.07, line_width=0,
            annotation_text="COVID-19", annotation_position="top left",
            annotation_font_size=10, annotation_font_color="#EF4444",
        )
        fig.add_vrect(
            x0="2021-01-01", x1="2023-01-01",
            fillcolor="#F59E0B", opacity=0.05, line_width=0,
            annotation_text="Great Resignation", annotation_position="top left",
            annotation_font_size=10, annotation_font_color="#D97706",
        )

        layout = chart_layout(500)
        layout["yaxis"]["title"] = dict(text="Quits rate (%)", font=dict(size=11, color="#94A3B8"))
        fig.update_layout(**layout)
        st.markdown('<p class="chart-title">Monthly Quits Rate by Industry (Seasonally Adjusted)</p>', unsafe_allow_html=True)
        st.plotly_chart(fig, width="stretch")
        st.caption("Total nonfarm shown with a thicker line. Shaded areas mark the COVID-19 shock and Great Resignation period.")


# Tab 2 - layoffs and ratio

with tab2:
    ldf = ldf_all[
        (ldf_all["industry_code"] == "000000") &
        (ldf_all["year"] >= year_range[0]) &
        (ldf_all["year"] <= year_range[1])
    ].sort_values("date")

    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(
        x=ldf["date"], y=ldf["layoffs_rate"],
        fill="tozeroy", fillcolor="rgba(239,68,68,0.10)",
        line=dict(color="#EF4444", width=2),
        name="Layoffs & discharges rate",
        hovertemplate="<b>%{x|%b %Y}</b>: %{y:.2f}%<extra>Layoffs rate</extra>",
    ))
    fig2.add_vrect(x0="2020-01-01", x1="2020-07-01",
                   fillcolor="#EF4444", opacity=0.09, line_width=0,
                   annotation_text="COVID-19", annotation_position="top left",
                   annotation_font_size=10, annotation_font_color="#EF4444")
    fig2.add_vrect(x0="2007-12-01", x1="2009-07-01",
                   fillcolor="#6B7280", opacity=0.07, line_width=0,
                   annotation_text="2008-09 recession", annotation_position="top left",
                   annotation_font_size=10, annotation_font_color="#6B7280")

    layout2 = chart_layout(430)
    layout2["yaxis"]["title"] = dict(text="Layoffs rate (%)", font=dict(size=11, color="#94A3B8"))
    layout2["showlegend"] = False
    fig2.update_layout(**layout2)
    st.markdown('<p class="chart-title">Total Nonfarm Layoffs & Discharges Rate</p>', unsafe_allow_html=True)
    st.plotly_chart(fig2, width="stretch")
    st.caption("Gray = 2008-09 recession. Red = COVID-19 shock. Peak: 8.6% in March 2020.")

    st.markdown("<br>", unsafe_allow_html=True)

    codes_ratio = selected_codes[:5] if selected_codes else ["000000"]
    rdf = ratio_df[
        (ratio_df["industry_code"].isin(codes_ratio)) &
        (ratio_df["year"] >= year_range[0]) &
        (ratio_df["year"] <= year_range[1])
    ].sort_values("date")

    fig3 = go.Figure()
    for i, code in enumerate(codes_ratio):
        sub = rdf[rdf["industry_code"] == code]
        if sub.empty:
            continue
        name  = INDUSTRY_LABELS.get(code, code)
        color = get_color(code, i)
        fig3.add_trace(go.Scatter(
            x=sub["date"], y=sub["ratio"],
            name=name, mode="lines",
            line=dict(color=color, width=1.6),
            hovertemplate=f"<b>{name}</b>: %{{y:.2f}}<extra></extra>",
        ))

    fig3.add_hline(
        y=1.0, line_dash="dot", line_color="#CBD5E1", line_width=1.5,
        annotation_text="quits = layoffs",
        annotation_position="bottom right",
        annotation_font_size=10, annotation_font_color="#94A3B8",
    )

    layout3 = chart_layout(430)
    layout3["yaxis"]["title"] = dict(text="Quits rate ÷ layoffs rate", font=dict(size=11, color="#94A3B8"))
    fig3.update_layout(**layout3)
    st.markdown('<p class="chart-title">Quits-to-Layoffs Ratio (voluntary vs involuntary turnover)</p>', unsafe_allow_html=True)
    st.plotly_chart(fig3, width="stretch")
    st.caption("Above 1.0: voluntary quits outnumber layoffs. During 2021-2022 this exceeded 2.0 in several industries. Shows first 5 selected industries.")


# Tab 3 - vs 2019 baseline

with tab3:
    vs = vs2019.dropna(subset=["diff_vs_2019"]).sort_values("diff_vs_2019")
    bar_colors = ["#2563EB" if x < 0 else "#EF4444" for x in vs["diff_vs_2019"]]

    fig4 = go.Figure(go.Bar(
        x=vs["diff_vs_2019"],
        y=vs["industry"],
        orientation="h",
        marker_color=bar_colors,
        marker_line_width=0,
        text=vs["diff_vs_2019"].apply(lambda x: f"{x:+.2f}"),
        textposition="outside",
        textfont=dict(size=11, color="#64748B"),
        hovertemplate="<b>%{y}</b>: %{x:+.2f} pp vs 2019<extra></extra>",
    ))
    fig4.add_vline(x=0, line_color="#CBD5E1", line_width=1.5)

    layout4 = chart_layout(650)
    layout4["xaxis"]["title"] = dict(text="pp change vs 2019 annual average", font=dict(size=11, color="#94A3B8"))
    layout4["xaxis"]["showgrid"] = True
    layout4["xaxis"]["gridcolor"] = "#F1F5F9"
    layout4["yaxis"]["showgrid"] = False
    layout4["margin"]["r"] = 60
    layout4["showlegend"] = False
    fig4.update_layout(**layout4)
    st.markdown('<p class="chart-title">Latest 12-Month Quits Rate vs 2019 Baseline (percentage points)</p>', unsafe_allow_html=True)
    st.plotly_chart(fig4, width="stretch")
    st.caption("Blue = below 2019 (cooled off). Red = still above 2019. 2019 is used as the pre-pandemic reference year.")


# Tab 4 - volatility ranking

with tab4:
    n = len(vol)
    alpha_step = 0.6 / max(n - 1, 1)
    bar_colors = [f"rgba(30,41,59,{max(0.25, 1.0 - i * alpha_step):.2f})" for i in range(n)]

    fig5 = go.Figure(go.Bar(
        x=vol["std_dev_quits_rate"],
        y=vol["industry"],
        orientation="h",
        marker_color=bar_colors,
        marker_line_width=0,
        text=vol["std_dev_quits_rate"].apply(lambda x: f"{x:.2f}"),
        textposition="outside",
        textfont=dict(size=11, color="#64748B"),
        hovertemplate="<b>%{y}</b>  std dev %{x:.3f} pp<extra></extra>",
    ))

    layout5 = chart_layout(650)
    layout5["xaxis"]["title"] = dict(text="Population std dev of monthly quits rate (pp)", font=dict(size=11, color="#94A3B8"))
    layout5["xaxis"]["showgrid"] = True
    layout5["xaxis"]["gridcolor"] = "#F1F5F9"
    layout5["yaxis"]["showgrid"] = False
    layout5["yaxis"]["autorange"] = "reversed"
    layout5["margin"]["r"] = 60
    layout5["showlegend"] = False
    fig5.update_layout(**layout5)
    st.markdown('<p class="chart-title">Quits Rate Volatility by Industry (full history, 2005 to present)</p>', unsafe_allow_html=True)
    st.plotly_chart(fig5, width="stretch")
    st.caption("Rank 1 is the most volatile. Higher std dev means the industry's quit rate swings harder when economic conditions shift.")
