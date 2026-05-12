import streamlit as st
import pandas as pd
from dashboard.data_loader import load_scored_posts, load_prices
from dashboard.charts import (sentiment_timeline, sentiment_distribution, volume_heatmap)
from config.coins import COINS
from config.settings import settings

st.set_page_config(
    page_title="SubCurrent",
    page_icon="🌊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar ──────────────────────────────────────────────────────────────────
st.sidebar.title("⚙️ Controls")
selected_coin = st.sidebar.selectbox("Coin", list(COINS.keys()), index=0)
lookback_hours = st.sidebar.slider("Lookback (hours)", 1, 72, 24)
auto_refresh = st.sidebar.toggle("Auto-refresh (60s)", value=True)

if auto_refresh:
    st.sidebar.caption("Next refresh in ~60s")

# ── Header ───────────────────────────────────────────────────────────────────
st.title("🌊 SubCurrent")
st.caption("Read the undercurrent. Predict the wave. | Powered by Ollama + AWS S3")

# ── Load Data ─────────────────────────────────────────────────────────────────
with st.spinner("Loading data from S3..."):
    posts_df = load_scored_posts(lookback_hours)
    prices_df = load_prices(lookback_hours)

if posts_df.empty:
    st.warning("No data yet. Start the Reddit producer and wait for posts to be scored.")
    st.stop()

# ── KPI Row ────────────────────────────────────────────────────────────────────
coin_posts = posts_df[posts_df["coin_symbol"] == selected_coin]
total_posts = len(coin_posts)
avg_sentiment = coin_posts["sentiment_score"].mean() if total_posts > 0 else 0
bullish_pct = (coin_posts["sentiment"] == "bullish").mean() * 100 if total_posts > 0 else 0

col1, col2, col3, col4 = st.columns(4)
col1.metric("Posts Analyzed", f"{total_posts:,}")
col2.metric("Avg Sentiment Score", f"{avg_sentiment:+.2f}", delta=None)
col3.metric("Bullish %", f"{bullish_pct:.1f}%")

# Current price
if not prices_df.empty:
    latest_price = (prices_df[prices_df["coin_symbol"] == selected_coin]
                    .sort_values("fetched_at").iloc[-1])
    col4.metric(f"{selected_coin} Price",
                f"${latest_price['price_usd']:,.2f}",
                f"{latest_price['price_change_24h_pct']:+.2f}% 24h")

# ── Charts Row ──────────────────────────────────────────────────────────────────
c1, c2 = st.columns([2, 1])
with c1:
    st.altair_chart(sentiment_timeline(coin_posts, selected_coin),
                    use_container_width=True)
with c2:
    st.altair_chart(sentiment_distribution(posts_df, selected_coin),
                    use_container_width=True)

# ── Heatmap ─────────────────────────────────────────────────────────────────────
st.altair_chart(volume_heatmap(posts_df), use_container_width=True)

# ── Top Posts Table ──────────────────────────────────────────────────────────────
st.subheader(f"Top {selected_coin} Posts")
sentiment_filter = st.radio("Filter by sentiment", ["all", "bullish", "bearish", "neutral"],
                            horizontal=True)
filtered = coin_posts if sentiment_filter == "all" else coin_posts[coin_posts["sentiment"] == sentiment_filter]
st.dataframe(
    filtered[["created_utc", "title", "score", "subreddit", "sentiment",
              "sentiment_score", "sentiment_reasoning"]]
    .sort_values("score", ascending=False)
    .head(20),
    use_container_width=True,
    hide_index=True,
)

# ── Auto-refresh ─────────────────────────────────────────────────────────────────
if auto_refresh:
    import time
    time.sleep(60)
    st.rerun()
