import altair as alt
import pandas as pd

def sentiment_timeline(df: pd.DataFrame, coin: str) -> alt.Chart:
    """Hourly rolling avg sentiment score for one coin."""
    sub = df[df["coin_symbol"] == coin].copy()
    if sub.empty:
        return alt.Chart(pd.DataFrame({"hour": [], "avg_score": []})).mark_line()
    sub["hour"] = sub["created_utc"].dt.floor("h")
    hourly = sub.groupby("hour")["sentiment_score"].mean().reset_index()
    hourly.columns = ["hour", "avg_score"]
    return (
        alt.Chart(hourly)
        .mark_line(point=True, strokeWidth=2)
        .encode(
            x=alt.X("hour:T", title="Time"),
            y=alt.Y("avg_score:Q", title="Avg Sentiment Score",
                    scale=alt.Scale(domain=[-1, 1])),
            tooltip=["hour:T", alt.Tooltip("avg_score:Q", format=".2f")],
            color=alt.condition(
                alt.datum.avg_score > 0,
                alt.value("#22c55e"),   # green for bullish
                alt.value("#ef4444"),   # red for bearish
            ),
        )
        .properties(title=f"{coin} Sentiment Over Time")
    )

def sentiment_distribution(df: pd.DataFrame, coin: str) -> alt.Chart:
    sub = df[df["coin_symbol"] == coin]
    if sub.empty:
        return alt.Chart(pd.DataFrame({"sentiment": [], "count": []})).mark_arc()
    counts = sub["sentiment"].value_counts().reset_index()
    counts.columns = ["sentiment", "count"]
    color_map = {"bullish": "#22c55e", "bearish": "#ef4444", "neutral": "#94a3b8"}
    return (
        alt.Chart(counts)
        .mark_arc(innerRadius=50)
        .encode(
            theta=alt.Theta("count:Q"),
            color=alt.Color("sentiment:N",
                            scale=alt.Scale(domain=list(color_map.keys()),
                                            range=list(color_map.values()))),
            tooltip=["sentiment:N", "count:Q"],
        )
        .properties(title=f"{coin} Sentiment Distribution")
    )

def volume_heatmap(df: pd.DataFrame) -> alt.Chart:
    if df.empty:
        return alt.Chart(pd.DataFrame({"coin_symbol": [], "hour": [], "count": []})).mark_rect()
    df = df.copy()
    df["hour"] = df["created_utc"].dt.hour
    heat = df.groupby(["coin_symbol", "hour"]).size().reset_index(name="count")
    return (
        alt.Chart(heat)
        .mark_rect()
        .encode(
            x=alt.X("hour:O", title="Hour of Day (UTC)"),
            y=alt.Y("coin_symbol:N", title="Coin"),
            color=alt.Color("count:Q", scale=alt.Scale(scheme="blues")),
            tooltip=["coin_symbol:N", "hour:O", "count:Q"],
        )
        .properties(title="Post Volume Heatmap (by Coin & Hour)")
    )
