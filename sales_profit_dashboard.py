# ==============================================================
# sales_profit_dashboard.py — Clean, simple, professional dashboard
# Features:
# - Single file_uploader (no duplicate key)
# - Theme color selector + Units (currency symbol & decimals)
# - Filters (date, category/city/segment if available)
# - KPIs with units + MoM deltas (safe divide)
# - Charts: Sales by Month (animated toggle), Top products bar, Pie (cat/product)
# - Advanced visuals (toggle on Sidebar):
#     Rolling 3M trend, Weekday×Month heatmap, Category×City stacked,
#     Pareto 80/20, Sales vs Profit bubble, Treemap, Boxplot variability,
#     Profit Waterfall
# - Tables: filtered transactions + Monthly Summary (with units)
# - Downloads: filtered CSV + monthly summary CSV
# ==============================================================

from __future__ import annotations
from typing import List, Optional

import numpy as np
import pandas as pd
import streamlit as st

try:
    import plotly.express as px
except Exception:
    px = None

# -------------------------------
# Helpers
# -------------------------------

def humanize_money(x: float | int | None, symbol: str = "฿", decimals: int = 0) -> str:
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return "—"
        return f"{symbol}{x:,.{decimals}f}"
    except Exception:
        return "—"

def humanize_num(x: float | int | None, decimals: int = 0) -> str:
    try:
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return "—"
        return f"{x:,.{decimals}f}"
    except Exception:
        return "—"

def first_match(cols: List[str], candidates: List[str]) -> Optional[str]:
    lower = {c.lower(): c for c in cols}
    for name in candidates:
        if name in lower:
            return lower[name]
    return None

def coerce_numeric(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")

def safe_pct(curr: float, prev: float) -> float:
    denom = prev if prev not in (0, None, np.nan) else 1e-9
    return ((curr - prev) / denom) * 100.0

# -------------------------------
# Page + Theme
# -------------------------------

st.set_page_config(page_title="📊 Sales & Profit Dashboard", page_icon="💹", layout="wide")

PALETTES = {
    "Blue":   {"brand": "#2E86C1", "px_continuous": "Blues"},
    "Teal":   {"brand": "#14b8a6", "px_continuous": "Tealgrn"},
    "Purple": {"brand": "#7c3aed", "px_continuous": "Purples"},
    "Orange": {"brand": "#f97316", "px_continuous": "Oranges"},
    "Green":  {"brand": "#16a34a", "px_continuous": "Greens"},
    "Pink":   {"brand": "#ec4899", "px_continuous": "Pinkyl"},
}

with st.sidebar:
    st.header("Appearance")
    theme_choice = st.selectbox("Color theme", list(PALETTES.keys()), index=0, key="theme_choice")
    animate = st.toggle("Animate charts", value=True, key="animate_charts")

    st.subheader("Units")
    currency_symbol = st.selectbox("Currency symbol", ["฿", "$", "€", "¥"], index=0, key="currency_symbol")
    money_decimals = st.selectbox("Money decimals", [0, 1, 2], index=0, key="money_decimals")

brand = PALETTES[theme_choice]["brand"]
px_cont = PALETTES[theme_choice]["px_continuous"]

# CSS polish
st.markdown(
    f"""
    <style>
      :root {{ --brand:{brand}; --muted:#6c757d; }}
      .app-header {{font-size: 30px; font-weight: 800; color: var(--brand); margin: 0 0 .25rem 0;}}
      .app-subtle {{color: var(--muted); margin: 0 0 1rem 0;}}
      .kpi .stMetric {{background:#fff;border:1px solid #e9ecef;border-radius:16px;padding:16px;box-shadow:0 1px 3px rgba(0,0,0,.04)}}
      .block-container {{padding-top: 1.0rem}}
    </style>
    """,
    unsafe_allow_html=True,
)
st.markdown("<div class='app-header'>💹 Sales & Profit Dashboard</div>", unsafe_allow_html=True)
st.markdown("<div class='app-subtle'>Clean • Simple • Executive-friendly overview of performance</div>", unsafe_allow_html=True)

# -------------------------------
# Data Source
# -------------------------------

with st.sidebar:
    st.header("Data Source")
    up = st.file_uploader("Upload cleaned CSV", type=["csv"], key="uploader_sidebar_main")
    use_demo = st.toggle("Use demo data", value=False, key="toggle_demo")

def make_demo() -> pd.DataFrame:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2023-07-01", "2025-07-01", freq="D")
    products = ["Shirt", "Jacket", "Sunglasses", "Shoes", "Belt"]
    rows = []
    for d in dates:
        for p in products:
            if rng.random() < 0.25:
                continue
            qty = int(rng.integers(1, 40))
            price = float(rng.integers(200, 2000))
            sales = qty * price
            profit = sales * float(rng.uniform(0.12, 0.35))
            cat = rng.choice(["Apparel", "Accessories"])
            city = rng.choice(["Bangkok", "Chiang Mai", "Khon Kaen", "Phuket"])
            seg = rng.choice(["B2C", "B2B"])
            rows.append([d, p, qty, price, sales, profit, cat, city, seg])
    return pd.DataFrame(rows, columns=[
        "date", "product", "qty", "unit_price", "sales", "profit", "category", "city", "segment"
    ])

if up is not None:
    data = pd.read_csv(up, encoding="utf-8-sig")
elif use_demo:
    data = make_demo()
else:
    st.info("อัปโหลดไฟล์ CSV หรือเปิด **Use demo data** เพื่อเริ่มใช้งาน")
    st.stop()

# -------------------------------
# Schema mapping (flex)
# -------------------------------

cols = list(data.columns)
c_date = first_match(cols, ["date", "order_date", "sales_date"])
c_prod = first_match(cols, ["product", "product_id", "sku", "item_id"])
c_qty  = first_match(cols, ["qty", "quantity", "units"])
c_sales = first_match(cols, ["sales_amount", "sales", "revenue"])
c_profit = first_match(cols, ["profit", "gross_profit"])
c_cat = first_match(cols, ["category", "cat"])
c_city = first_match(cols, ["city", "store", "location"])
c_seg  = first_match(cols, ["segment", "channel"])

required_missing = [n for n in [c_date, c_prod, c_qty, c_sales] if n is None]
if required_missing:
    st.error("คอลัมน์จำเป็นไม่ครบ (ต้องมี `date`, `product`, `qty`, `sales`). โปรดตรวจชื่อคอลัมน์")
    st.stop()

df = data.copy()
df[c_date] = pd.to_datetime(df[c_date], errors="coerce")
df[c_qty] = coerce_numeric(df[c_qty])
df[c_sales] = coerce_numeric(df[c_sales])
if c_profit:
    df[c_profit] = coerce_numeric(df[c_profit])

df = df.dropna(subset=[c_date, c_prod, c_qty, c_sales])
df = df[(df[c_qty] >= 0) & (df[c_sales] >= 0)]
df["__month"] = df[c_date].dt.to_period("M").dt.to_timestamp()

# -------------------------------
# Filters
# -------------------------------

min_d, max_d = df[c_date].min(), df[c_date].max()
fc1, fc2, fc3, fc4 = st.columns([0.40, 0.20, 0.20, 0.20])
with fc1:
    d_from, d_to = st.slider(
        "Date range",
        min_value=min_d.to_pydatetime(),
        max_value=max_d.to_pydatetime(),
        value=(min_d.to_pydatetime(), max_d.to_pydatetime()),
    )
with fc2:
    cats = sorted(df[c_cat].dropna().unique()) if c_cat else []
    sel_cats = st.multiselect("Category", cats, default=cats[:3] if cats else [])
with fc3:
    cities = sorted(df[c_city].dropna().unique()) if c_city else []
    sel_cities = st.multiselect("City", cities, default=cities[:3] if cities else [])
with fc4:
    segs = sorted(df[c_seg].dropna().unique()) if c_seg else []
    sel_segs = st.multiselect("Segment", segs, default=segs[:2] if segs else [])

mask = (df[c_date] >= pd.to_datetime(d_from)) & (df[c_date] <= pd.to_datetime(d_to))
if sel_cats and c_cat:   mask &= df[c_cat].isin(sel_cats)
if sel_cities and c_city: mask &= df[c_city].isin(sel_cities)
if sel_segs and c_seg:   mask &= df[c_seg].isin(sel_segs)

f = df.loc[mask].copy()
if f.empty:
    st.warning("No data for selected filters.")
    st.stop()

# -------------------------------
# Aggregations
# -------------------------------

by_month = (
    f.groupby("__month")[ [c_qty, c_sales] + ([c_profit] if c_profit else []) ]
     .sum().reset_index()
     .rename(columns={c_qty:"units", c_sales:"sales", (c_profit or "profit"):"profit"})
)
by_prod = (
    f.groupby(c_prod)[ [c_sales] + ([c_profit] if c_profit else []) ]
     .sum().reset_index()
     .rename(columns={c_sales:"sales", (c_profit or "profit"):"profit"})
)

# -------------------------------
# KPIs
# -------------------------------

st.markdown("### KPIs")
with st.container():
    k1, k2, k3, k4 = st.columns(4, gap="large")
    total_units = float(by_month["units"].sum())
    total_sales = float(by_month["sales"].sum())
    total_profit = float(by_month["profit"].sum()) if "profit" in by_month else np.nan
    margin_pct = (total_profit / total_sales * 100.0) if (not np.isnan(total_profit) and total_sales > 0) else np.nan

    if len(by_month) >= 2:
        units_delta  = safe_pct(by_month["units"].iloc[-1],  by_month["units"].iloc[-2])
        sales_delta  = safe_pct(by_month["sales"].iloc[-1],  by_month["sales"].iloc[-2])
        profit_delta = safe_pct(by_month["profit"].iloc[-1], by_month["profit"].iloc[-2]) if "profit" in by_month else np.nan
    else:
        units_delta = sales_delta = profit_delta = np.nan

    with k1:
        st.metric("Total Sales", humanize_money(total_sales, currency_symbol, money_decimals),
                  None if np.isnan(sales_delta) else f"{sales_delta:+.1f}% MoM")
    with k2:
        st.metric("Total Units", humanize_num(total_units),
                  None if np.isnan(units_delta) else f"{units_delta:+.1f}% MoM")
    with k3:
        st.metric("Total Profit",
                  "—" if np.isnan(total_profit) else humanize_money(total_profit, currency_symbol, money_decimals),
                  None if np.isnan(profit_delta) else f"{profit_delta:+.1f}% MoM")
    with k4:
        st.metric("Profit Margin", "—" if np.isnan(margin_pct) else f"{margin_pct:.1f}%")

ci1, ci2 = st.columns(2)
with ci1:
    top_row = by_prod.sort_values("sales", ascending=False).head(1)
    if not top_row.empty:
        st.caption(f"🔹 Top product by sales: **{top_row.iloc[0][c_prod]}** — {humanize_money(top_row.iloc[0]['sales'], currency_symbol, money_decimals)}")
with ci2:
    low_row = by_prod.sort_values("sales", ascending=True).head(1)
    if not low_row.empty:
        st.caption(f"🔸 Lowest sales product: **{low_row.iloc[0][c_prod]}** — {humanize_money(low_row.iloc[0]['sales'], currency_symbol, money_decimals)}")

st.divider()

# -------------------------------
# Sidebar: Advanced visuals options
# -------------------------------

ADV_ALL = [
    "Rolling 3-month trend",
    "Weekday × Month heatmap",
    "Category × City stacked bar",
    "Pareto (80/20) by product",
    "Sales vs Profit bubble (by product)",
    "Treemap Category→Product",
    "Boxplot: product monthly variability",
    "Waterfall: profit by category",
]
with st.sidebar:
    adv = st.multiselect("Advanced visuals", ADV_ALL, default=[
        "Rolling 3-month trend",
        "Pareto (80/20) by product",
        "Treemap Category→Product",
    ])
    TOP_N_PRODUCTS = st.number_input("Top-N products (some charts)", 5, 50, 12, step=1)

# -------------------------------
# Tabs
# -------------------------------

chart_tab, table_tab, dl_tab = st.tabs(["📊 Charts", "📋 Tables", "⬇ Downloads"])

# ===== Charts =====
with chart_tab:
    if px is None:
        st.error("Plotly is not installed. Please run: `pip install plotly`")
    else:
        # Sales by Month: animated or static
        if animate:
            # Build cumulative frames for animation
            frames = []
            for i, m in enumerate(by_month["__month"].tolist()):
                tmp = by_month.iloc[: i + 1].copy()
                tmp["frame"] = m
                frames.append(tmp)
            anim_line = pd.concat(frames, ignore_index=True)

            fig1 = px.line(
                anim_line, x="__month", y="sales",
                animation_frame="frame", markers=True,
                title="Sales by Month (animated)", template="plotly_white"
            )
            fig1.update_layout(yaxis_title=f"Sales ({currency_symbol})", xaxis_title="")
            fig1.update_yaxes(range=[0, by_month["sales"].max() * 1.15])
        else:
            fig1 = px.line(
                by_month, x="__month", y="sales",
                markers=True, title="Sales by Month", template="plotly_white"
            )
            fig1.update_layout(yaxis_title=f"Sales ({currency_symbol})", xaxis_title="")
        st.plotly_chart(fig1, use_container_width=True)

        # Top 12 Products bar
        top12 = by_prod.sort_values("sales", ascending=False).head(12)
        fig2 = px.bar(
            top12, x=c_prod, y="sales",
            title="Top 12 Products by Sales",
            color="sales", color_continuous_scale=px_cont, template="plotly_white"
        )
        fig2.update_layout(yaxis_title=f"Sales ({currency_symbol})")
        st.plotly_chart(fig2, use_container_width=True)

        # Pie (Category or Product)
        st.markdown("**Category Share**" if c_cat else "**Product Share**")
        if c_cat:
            share_df = f.groupby(c_cat, as_index=False)[c_sales].sum().rename(columns={c_sales:"sales"})
            names_col = c_cat
        else:
            share_df = f.groupby(c_prod, as_index=False)[c_sales].sum().rename(columns={c_sales:"sales"})
            names_col = c_prod
        fig3 = px.pie(
            share_df, names=names_col, values="sales", hole=0.35,
            color_discrete_sequence=px.colors.qualitative.Set3, template="plotly_white"
        )
        fig3.update_traces(textposition="inside", textinfo="percent+label")
        st.plotly_chart(fig3, use_container_width=True)

        # ---------------- Advanced visuals (optional) ----------------
        weekday_order = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]

        # Common aggregates
        prod_sum = (
            f.groupby(c_prod, as_index=False)[[c_sales] + ([c_profit] if c_profit else []) + ([c_qty] if c_qty else [])]
             .sum().rename(columns={c_sales:"sales", (c_profit or "profit"):"profit", (c_qty or "qty"):"units"})
        )
        prod_top = prod_sum.sort_values("sales", ascending=False).head(int(TOP_N_PRODUCTS))

        # 1) Rolling 3-month trend
        if "Rolling 3-month trend" in adv:
            bm = by_month.copy()
            bm["rolling_3m"] = bm["sales"].rolling(3, min_periods=1).mean()
            fig_r = px.line(
                bm, x="__month", y=["sales","rolling_3m"],
                labels={"value": f"Sales ({currency_symbol})", "__month": "Month", "variable": ""},
                title="Rolling 3-month Sales Trend", template="plotly_white"
            )
            st.plotly_chart(fig_r, use_container_width=True)

        # 2) Heatmap: Weekday × Month
        if "Weekday × Month heatmap" in adv:
            tmp = f.copy()
            tmp["weekday"] = tmp[c_date].dt.day_name()
            tmp["month"]   = tmp[c_date].dt.to_period("M").astype(str)
            pvt = (tmp.groupby(["month","weekday"])[c_sales].sum()
                    .unstack("weekday").reindex(columns=weekday_order))
            fig_hm = px.imshow(pvt.fillna(0), aspect="auto", color_continuous_scale="Blues",
                               title="Sales Heatmap — Month × Weekday")
            st.plotly_chart(fig_hm, use_container_width=True)

        # 3) Category × City stacked bar
        if "Category × City stacked bar" in adv and c_cat and c_city:
            cat_city = f.groupby([c_city, c_cat], as_index=False)[c_sales].sum()
            fig_cc = px.bar(cat_city, x=c_city, y=c_sales, color=c_cat, barmode="stack",
                            title="Sales by City (stacked by Category)", template="plotly_white")
            fig_cc.update_layout(yaxis_title=f"Sales ({currency_symbol})", xaxis_title="City")
            st.plotly_chart(fig_cc, use_container_width=True)

        # 4) Pareto (80/20)
        if "Pareto (80/20) by product" in adv:
            from plotly import graph_objects as go
            pareto = prod_sum.sort_values("sales", ascending=False).reset_index(drop=True)
            pareto["cum_pct"] = pareto["sales"].cumsum() / pareto["sales"].sum() * 100
            fig_p = go.Figure()
            fig_p.add_bar(x=pareto[c_prod], y=pareto["sales"], name="Sales", marker_color=brand)
            fig_p.add_scatter(x=pareto[c_prod], y=pareto["cum_pct"], mode="lines+markers",
                              name="Cumulative %", yaxis="y2", line=dict(color="#6b7280"))
            fig_p.update_layout(
                title="Pareto (80/20) — Sales by Product",
                yaxis=dict(title=f"Sales ({currency_symbol})"),
                yaxis2=dict(title="Cumulative %", overlaying="y", side="right", range=[0,100]),
                template="plotly_white"
            )
            st.plotly_chart(fig_p, use_container_width=True)

        # 5) Bubble: Sales vs Profit (size = units)
        if "Sales vs Profit bubble (by product)" in adv:
            if "profit" in prod_sum.columns:
                fig_b = px.scatter(
                    prod_top, x="sales", y="profit",
                    size="units" if "units" in prod_top else None,
                    hover_name=c_prod, title="Sales vs Profit (bubble by units)",
                    color="sales", color_continuous_scale=px_cont, template="plotly_white"
                )
                fig_b.update_layout(xaxis_title=f"Sales ({currency_symbol})", yaxis_title=f"Profit ({currency_symbol})")
                st.plotly_chart(fig_b, use_container_width=True)
            else:
                st.info("No profit column: skip Sales vs Profit bubble.")

        # 6) Treemap: Category→Product (หรือ Product)
        if "Treemap Category→Product" in adv:
            if c_cat:
                tre = f.groupby([c_cat, c_prod], as_index=False)[c_sales].sum().rename(columns={c_sales:"sales"})
                fig_t = px.treemap(tre, path=[c_cat, c_prod], values="sales", title="Treemap — Category → Product")
            else:
                tre = f.groupby(c_prod, as_index=False)[c_sales].sum().rename(columns={c_sales:"sales"})
                fig_t = px.treemap(tre, path=[c_prod], values="sales", title="Treemap — Product")
            st.plotly_chart(fig_t, use_container_width=True)

        # 7) Boxplot: product monthly variability (Top-N)
        if "Boxplot: product monthly variability" in adv:
            pm = (f.groupby([c_prod, f[c_date].dt.to_period("M")])[c_sales]
                   .sum().reset_index().rename(columns={c_date:"month", c_sales:"sales"}))
            pm["month"] = pm["month"].astype(str)
            keep = set(prod_top[c_prod].tolist())
            pm = pm[pm[c_prod].isin(keep)]
            fig_box = px.box(pm, x=c_prod, y="sales", points="all",
                             title="Monthly Sales Variability (Top-N products)", template="plotly_white")
            fig_box.update_layout(yaxis_title=f"Sales ({currency_symbol})", xaxis_title="Product")
            st.plotly_chart(fig_box, use_container_width=True)

        # 8) Waterfall: profit by category
        if "Waterfall: profit by category" in adv and c_profit and c_cat:
            from plotly import graph_objects as go
            wf = (f.groupby(c_cat, as_index=False)[c_profit].sum()
                    .sort_values(c_profit, ascending=False))
            measures = ["relative"]*len(wf) + ["total"]
            x_vals   = wf[c_cat].tolist() + ["Total"]
            y_vals   = wf[c_profit].tolist() + [wf[c_profit].sum()]
            fig_w = go.Figure(go.Waterfall(
                name="Profit", orientation="v", measure=measures, x=x_vals, y=y_vals,
                connector={"line": {"color": "#6b7280"}}, increasing={"marker":{"color":brand}}
            ))
            fig_w.update_layout(title="Profit Waterfall by Category", template="plotly_white",
                                yaxis_title=f"Profit ({currency_symbol})")
            st.plotly_chart(fig_w, use_container_width=True)

# ===== Tables =====
with table_tab:
    st.markdown("**Filtered Transactions (first 500)**")
    base_cols = [c_date, c_prod, c_qty, c_sales]
    opt_cols: List[str] = []
    if c_profit: opt_cols.append(c_profit)
    if c_cat: opt_cols.append(c_cat)
    if c_city: opt_cols.append(c_city)
    if c_seg: opt_cols.append(c_seg)
    show_cols = [c for c in base_cols + opt_cols if c in f]

    fmt_map = {}
    if c_sales in f:  fmt_map[c_sales]  = lambda v: humanize_money(v, currency_symbol, money_decimals)
    if c_profit and c_profit in f: fmt_map[c_profit] = lambda v: humanize_money(v, currency_symbol, money_decimals)
    if c_qty in f:    fmt_map[c_qty]    = lambda v: humanize_num(v)

    try:
        styled = f[show_cols].head(500).style.format(fmt_map)
        st.dataframe(styled, use_container_width=True)
    except Exception:
        st.dataframe(f[show_cols].head(500), use_container_width=True)

    st.markdown("**Monthly Summary**")
    monthly_summary = (
        f.groupby(f[c_date].dt.to_period("M"))
         [[c_sales, c_qty] + ([c_profit] if c_profit else [])]
         .sum().reset_index()
    )
    monthly_summary[c_date] = monthly_summary[c_date].astype(str)

    fmt_map_ms = {
        c_sales: lambda v: humanize_money(v, currency_symbol, money_decimals),
        c_qty: humanize_num,
    }
    if c_profit and c_profit in monthly_summary:
        fmt_map_ms[c_profit] = lambda v: humanize_money(v, currency_symbol, money_decimals)

    try:
        st.dataframe(monthly_summary.style.format(fmt_map_ms), use_container_width=True)
    except Exception:
        st.dataframe(monthly_summary, use_container_width=True)

# ===== Downloads =====
with dl_tab:
    st.markdown("**Export**")
    out_csv = f.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "Download filtered CSV",
        out_csv,
        file_name="sales_profit_filtered.csv",
        mime="text/csv",
    )
    ms_csv = monthly_summary.to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "Download monthly summary CSV",
        ms_csv,
        file_name="monthly_summary.csv",
        mime="text/csv",
    )
