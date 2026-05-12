import json
import pandas as pd
import streamlit as st
from datetime import datetime, timedelta, timezone
from storage.s3_client import S3Client
from config.settings import settings
from config.coins import COINS

s3 = S3Client()

@st.cache_data(ttl=60)
def load_scored_posts(hours_back: int = 24) -> pd.DataFrame:
    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=hours_back)
    records = []
    for coin in COINS:
        # Build date prefixes to limit S3 list
        for day_offset in range(hours_back // 24 + 1):
            dt = datetime.now(tz=timezone.utc) - timedelta(days=day_offset)
            prefix = f"posts/scored/coin={coin}/year={dt.year}/month={dt.month:02d}/day={dt.day:02d}/"
            for key in s3.list_keys(settings.s3_scored_bucket, prefix):
                try:
                    data = s3.get_json(settings.s3_scored_bucket, key)
                    records.append(data)
                except Exception:
                    continue
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    df["created_utc"] = pd.to_datetime(df["created_utc"], utc=True)
    df = df[df["created_utc"] >= cutoff]
    return df.sort_values("created_utc", ascending=False)

@st.cache_data(ttl=60)
def load_prices(hours_back: int = 24) -> pd.DataFrame:
    records = []
    for coin in COINS:
        for day_offset in range(hours_back // 24 + 1):
            dt = datetime.now(tz=timezone.utc) - timedelta(days=day_offset)
            prefix = f"prices/coin={coin}/year={dt.year}/month={dt.month:02d}/day={dt.day:02d}/"
            for key in s3.list_keys(settings.s3_raw_bucket, prefix):
                try:
                    data = s3.get_json(settings.s3_raw_bucket, key)
                    records.append(data)
                except Exception:
                    continue
    if not records:
        return pd.DataFrame()
    df = pd.DataFrame(records)
    df["fetched_at"] = pd.to_datetime(df["fetched_at"], utc=True)
    return df.sort_values("fetched_at")
