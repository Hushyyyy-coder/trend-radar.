"""
=====================================================================
 TREND RADAR v2  —  Capa de datos (Yahoo Finance vía yfinance)
=====================================================================
 Adaptado del método Cava. Descarga histórico diario largo (2 años) y
 calcula los indicadores que necesita el motor: EMA20/55/200, ADX(14)
 de Wilder, RSI(14) de Wilder, y detección automática de soportes.

 Yahoo da High/Low/Close (imprescindible para el ADX) e histórico
 largo sin clave de API. Necesita internet (corre en la nube o en tu PC).
=====================================================================
"""
from __future__ import annotations
import time
import requests
import pandas as pd
import numpy as np

from config import (EMA_CORTA, EMA_MEDIA, EMA_LARGA, ADX_PERIOD, RSI_PERIOD,
                    PERIODO_DESCARGA, ACTIVOS)

try:
    import yfinance as yf
except ImportError:
    yf = None

CG = "https://api.coingecko.com/api/v3"


# ---------------------------------------------------------------
#  PRECIO EN VIVO + % HOY (CoinGecko, tiempo real)
# ---------------------------------------------------------------
def precios_vivos() -> dict:
    """
    Precio actual y variación 24h de TODOS los activos en una sola llamada.
    Devuelve {coingecko_id: {"precio": x, "chg24h": y}}.
    Resuelve el desfase del cierre diario de Yahoo: aquí va el tick de ahora.
    """
    ids = [a[3] for a in ACTIVOS]
    out = {}
    for _ in range(3):
        try:
            r = requests.get(
                f"{CG}/simple/price",
                params={"ids": ",".join(ids), "vs_currencies": "usd",
                        "include_24hr_change": "true"},
                headers={"User-Agent": "trend-radar"}, timeout=20,
            )
            if r.status_code in (429, 403):
                time.sleep(5); continue
            r.raise_for_status()
            data = r.json()
            for cid in ids:
                d = data.get(cid, {})
                if "usd" in d:
                    out[cid] = {"precio": d["usd"],
                                "chg24h": round(d.get("usd_24h_change", 0) or 0, 1)}
            return out
        except Exception:
            time.sleep(4)
    return out


# ---------------------------------------------------------------
#  INDICADORES (reglas de Wilder, idénticas a Cava)
# ---------------------------------------------------------------
def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def rsi(series: pd.Series, period: int = RSI_PERIOD) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def adx(df: pd.DataFrame, period: int = ADX_PERIOD) -> pd.Series:
    """ADX de Wilder: mide la FUERZA de la tendencia (no su dirección)."""
    high, low, close = df["High"], df["Low"], df["Close"]
    up = high.diff()
    down = -low.diff()
    plus_dm = ((up > down) & (up > 0)) * up
    minus_dm = ((down > up) & (down > 0)) * down
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs(),
    ], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
    minus_di = 100 * minus_dm.ewm(alpha=1 / period, adjust=False).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / period, adjust=False).mean()


# ---------------------------------------------------------------
#  DESCARGA con reintentos (rate-limit de Yahoo)
# ---------------------------------------------------------------
def _download(ticker: str, period: str = PERIODO_DESCARGA, retries: int = 5):
    last_err = None
    for intento in range(retries):
        try:
            df = yf.download(ticker, period=period, interval="1d",
                             auto_adjust=False, progress=False, threads=False)
            if df is not None and not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                return df.dropna()
            last_err = "respuesta vacia"
        except Exception as e:
            last_err = e
        msg = str(last_err).lower()
        espera = 8 * (intento + 1) if ("too many" in msg or "rate" in msg or "429" in msg) \
            else 2 * (intento + 1)
        time.sleep(espera)
    raise RuntimeError(f"Yahoo no respondió para {ticker} tras {retries} intentos ({last_err})")


# ---------------------------------------------------------------
#  DETECCIÓN DE SOPORTES (método Cava: niveles reales del gráfico)
# ---------------------------------------------------------------
def detect_supports(df: pd.DataFrame, price: float, max_levels: int = 4) -> list:
    low, high, close = df["Low"], df["High"], df["Close"]
    candidatos = []

    # 1. Mínimos locales repetidos (zonas que el precio respetó varias veces)
    ventana = 10
    lows = low.values
    minimos = []
    for i in range(ventana, len(lows) - ventana):
        tramo = lows[i - ventana:i + ventana + 1]
        if lows[i] == tramo.min():
            minimos.append(float(lows[i]))
    minimos.sort()
    grupos = []
    for m in minimos:
        if grupos and abs(m - grupos[-1][-1]) / grupos[-1][-1] <= 0.02:
            grupos[-1].append(m)
        else:
            grupos.append([m])
    for g in grupos:
        nivel = sum(g) / len(g)
        tipo = "mínimo repetido" if len(g) >= 2 else "mínimo local"
        candidatos.append((nivel, tipo))

    # 2. Origen del último tramo al alza
    if len(low) >= 90:
        candidatos.append((float(low.iloc[-90:-20].min()), "origen del último tramo"))

    # 3. Hueco alcista sin cubrir
    for i in range(max(1, len(df) - 60), len(df)):
        if float(low.iloc[i]) > float(high.iloc[i - 1]):
            candidatos.append((float(high.iloc[i - 1]), "hueco por cubrir"))

    # 4. Media de 200 sesiones
    if len(close) >= 200:
        candidatos.append((float(close.iloc[-200:].mean()), "media 200 sesiones"))

    # Filtrar: solo por debajo del precio, dedup, ordenar por cercanía
    resultado, usados = [], []
    for nivel, tipo in sorted(candidatos, key=lambda x: -x[0]):
        if nivel >= price:
            continue
        if any(abs(nivel - u) / u <= 0.015 for u in usados):
            continue
        usados.append(nivel)
        resultado.append({
            "nivel": round(nivel, 6),
            "tipo": tipo,
            "stop": round(nivel * 0.985, 6),
            "dist_pct": round((price / nivel - 1) * 100, 1),
        })
        if len(resultado) >= max_levels:
            break
    return resultado


# ---------------------------------------------------------------
#  DETECCIÓN DE RESISTENCIAS (espejo de los soportes: techos)
# ---------------------------------------------------------------
def detect_resistances(df: pd.DataFrame, price: float, max_levels: int = 4) -> list:
    """Niveles POR ENCIMA del precio donde se frenó al subir (máximos repetidos)."""
    high = df["High"]
    candidatos = []

    # 1. Máximos locales repetidos
    ventana = 10
    highs = high.values
    maximos = []
    for i in range(ventana, len(highs) - ventana):
        tramo = highs[i - ventana:i + ventana + 1]
        if highs[i] == tramo.max():
            maximos.append(float(highs[i]))
    maximos.sort()
    grupos = []
    for m in maximos:
        if grupos and abs(m - grupos[-1][-1]) / grupos[-1][-1] <= 0.02:
            grupos[-1].append(m)
        else:
            grupos.append([m])
    for g in grupos:
        nivel = sum(g) / len(g)
        tipo = "máximo repetido" if len(g) >= 2 else "máximo local"
        candidatos.append((nivel, tipo))

    # 2. Máximo del último tramo (techo reciente)
    if len(high) >= 90:
        candidatos.append((float(high.iloc[-90:].max()), "techo reciente"))

    # Filtrar: solo POR ENCIMA del precio, dedup, ordenar por cercanía
    resultado, usados = [], []
    for nivel, tipo in sorted(candidatos, key=lambda x: x[0]):
        if nivel <= price:
            continue
        if any(abs(nivel - u) / u <= 0.015 for u in usados):
            continue
        usados.append(nivel)
        resultado.append({
            "nivel": round(nivel, 6),
            "tipo": tipo,
            "dist_pct": round((nivel / price - 1) * 100, 1),  # cuánto debe subir
        })
        if len(resultado) >= max_levels:
            break
    return resultado


# ---------------------------------------------------------------
#  CAJA DE RANGO (máx/mín de las últimas N sesiones)
# ---------------------------------------------------------------
def range_box(df: pd.DataFrame, price: float, dias: int) -> dict | None:
    """La 'caja' en la que se mueve: mínimo y máximo de las últimas `dias` sesiones."""
    if len(df) < dias:
        dias = len(df)
    if dias < 5:
        return None
    sub = df.iloc[-dias:]
    suelo = float(sub["Low"].min())
    techo = float(sub["High"].max())
    amplitud = techo - suelo
    pos = None
    if amplitud > 0:
        # 0% = pegado al suelo, 100% = pegado al techo
        pos = round((price - suelo) / amplitud * 100, 0)
    return {
        "dias": dias,
        "suelo": round(suelo, 6),
        "techo": round(techo, 6),
        "pos_pct": pos,  # dónde está el precio dentro de la caja
        "dist_suelo_pct": round((price / suelo - 1) * 100, 1) if suelo else None,
        "dist_techo_pct": round((techo / price - 1) * 100, 1) if price else None,
    }



# ---------------------------------------------------------------
#  SNAPSHOT COMPLETO
# ---------------------------------------------------------------
def fetch_snapshot(ticker: str) -> dict | None:
    if yf is None:
        raise RuntimeError("Falta yfinance. Instala: pip install yfinance")
    try:
        df = _download(ticker)
    except Exception:
        return None
    if df is None or len(df) < 60:
        return None

    close = df["Close"]
    ema20 = ema(close, EMA_CORTA)
    ema55 = ema(close, EMA_MEDIA)
    ema200 = ema(close, EMA_LARGA)
    adx_s = adx(df)
    rsi_s = rsi(close)

    price = float(close.iloc[-1])
    adx_now = float(adx_s.iloc[-1])
    adx_prev = float(adx_s.iloc[-2])
    e200 = float(ema200.iloc[-1]) if len(close) >= EMA_LARGA else None

    return {
        "ticker": ticker,
        "bars": int(len(df)),
        "asof": str(df.index[-1].date()),
        "price": round(price, 6),
        "ema20": round(float(ema20.iloc[-1]), 6),
        "ema55": round(float(ema55.iloc[-1]), 6),
        "ema200": round(e200, 6) if e200 else None,
        "adx": round(adx_now, 1),
        "adx_slope": "up" if adx_now >= adx_prev else "down",
        "rsi": round(float(rsi_s.iloc[-1]), 1),
        "supports": detect_supports(df, price),
        "resistances": detect_resistances(df, price),
        "range_30": range_box(df, price, 30),
        "range_90": range_box(df, price, 90),
    }


def self_check():
    print("=== trend-radar v2 data — autodiagnóstico ===")
    if yf is None:
        print("[X] yfinance no instalado.")
        return 1
    for t in ["BTC-USD", "ETH-USD", "SOL-USD"]:
        s = fetch_snapshot(t)
        if s:
            print(f"[OK] {t:10s} {s['bars']} velas | precio {s['price']} "
                  f"EMA55 {s['ema55']} ADX {s['adx']}({s['adx_slope']}) RSI {s['rsi']} "
                  f"| {len(s['supports'])} soportes")
        else:
            print(f"[X]  {t} sin datos")
    return 0


if __name__ == "__main__":
    self_check()
