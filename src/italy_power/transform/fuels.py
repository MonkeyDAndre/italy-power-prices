"""Interim daily gas and carbon prices. Written to data/interim (git-ignored) because they
contain values from restricted sources; only derived costs are published (Plan 2)."""

from __future__ import annotations

from datetime import date

import pandas as pd

from italy_power import config, paths, storage


def worldbank_monthly_eur(wb: pd.DataFrame, fx: pd.DataFrame) -> pd.DataFrame:
    fx_month = (
        fx.assign(month=fx["date"].dt.to_period("M").dt.to_timestamp())
        .groupby("month")["usd_per_eur"]
        .mean()
    )
    df = wb.join(fx_month, on="month", how="inner")
    df["eur_mwh"] = df["usd_per_mmbtu"] / config.MWH_PER_MMBTU / df["usd_per_eur"]
    return df[["month", "eur_mwh"]].reset_index(drop=True)


def build_gas_daily(
    ngp: pd.DataFrame, wb_monthly_eur: pd.DataFrame, start: date, end: date
) -> pd.DataFrame:
    days = pd.DataFrame({"date": pd.date_range(start.isoformat(), end.isoformat(), freq="D")})
    days["month"] = days["date"].dt.to_period("M").dt.to_timestamp()
    out = days.merge(wb_monthly_eur, on="month", how="left")
    out["ttf_eur_mwh"] = out["eur_mwh"]
    out["gas_source"] = out["eur_mwh"].notna().map({True: "worldbank_monthly", False: "missing"})
    if not ngp.empty:  # EEX NGP takes priority over the monthly World Bank proxy
        values = out["date"].map(ngp.set_index("date")["ttf_eur_mwh"])
        has = values.notna()
        out.loc[has, "ttf_eur_mwh"] = values[has]
        out.loc[has, "gas_source"] = "eex_ngp"
    return out[["date", "ttf_eur_mwh", "gas_source"]]


def build_carbon_daily(auctions: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    per_day = auctions.groupby("date")["price_eur_t"].mean()
    days = pd.date_range(
        min(start.isoformat(), str(per_day.index.min().date())), end.isoformat(), freq="D"
    )
    s = per_day.reindex(days)
    source = s.notna().map({True: "eex_auction", False: "eex_auction_carried_forward"})
    out = pd.DataFrame(
        {"date": days, "eua_eur_t": s.ffill().to_numpy(), "carbon_source": source.to_numpy()}
    )
    return out[out["date"] >= pd.Timestamp(start.isoformat())].reset_index(drop=True)


def build_fuels(today: date) -> dict[str, int]:
    raw = paths.raw_dir()
    wb = pd.read_parquet(raw / "worldbank" / "natural_gas_europe.parquet")
    fx = pd.read_parquet(raw / "ecb" / "usd_eur.parquet")
    ngp_path = raw / "eex_ngp" / "ttf_ngp_history.parquet"
    ngp = (
        pd.read_parquet(ngp_path)
        if ngp_path.exists()
        else pd.DataFrame({"date": pd.to_datetime([]), "ttf_eur_mwh": []})
    )
    gas = build_gas_daily(ngp, worldbank_monthly_eur(wb, fx), config.START_DATE, today)
    carbon = build_carbon_daily(
        pd.read_parquet(raw / "eex_auctions" / "auctions.parquet"), config.START_DATE, today
    )
    storage.write_parquet(gas, paths.interim_dir() / "gas_daily.parquet")
    storage.write_parquet(carbon, paths.interim_dir() / "carbon_daily.parquet")
    return {"gas_daily": len(gas), "carbon_daily": len(carbon)}
