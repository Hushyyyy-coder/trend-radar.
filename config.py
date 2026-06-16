"""
=====================================================================
 TREND RADAR v2  —  Configuración compartida (única fuente de verdad)
=====================================================================
 app.py y watcher.py importan de aquí. Cambia un activo solo aquí.

 v2: motor inspirado en el método Cava — usa ADX (fuerza de la
 tendencia), EMAs, detección automática de soportes y señal de salida.
 Datos vía Yahoo Finance (yfinance), que da High/Low/Close e histórico
 largo, necesarios para el ADX.
=====================================================================
"""

# Activos: (ticker_yahoo, nombre_legible, categoria, coingecko_id)
# Yahoo da el histórico (tendencia); CoinGecko da el precio EN VIVO de hoy.
ACTIVOS = [
    ("BTC-USD",   "BTC",    "Nucleo",     "bitcoin"),
    ("ETH-USD",   "ETH",    "Nucleo",     "ethereum"),
    ("SOL-USD",   "SOL",    "Nucleo",     "solana"),
    ("HYPE32196-USD", "HYPE",   "Lider_vivo", "hyperliquid"),
    ("TAO22974-USD", "TAO",    "Lider_vivo", "bittensor"),
    ("LINK-USD",  "LINK",   "Lider_vivo", "chainlink"),
    ("ONDO-USD",  "ONDO",   "Lider_vivo", "ondo-finance"),
    ("QNT-USD",   "QNT",    "Lider_vivo", "quant-network"),
    ("RENDER-USD","RENDER", "Beta_debil", "render-token"),
    ("NEAR-USD",  "NEAR",   "Beta_debil", "near"),
    ("AVAX-USD",  "AVAX",   "Beta_debil", "avalanche-2"),
    ("ADA-USD",   "ADA",    "Beta_debil", "cardano"),
    ("DOGE-USD",  "DOGE",   "Meme_ciclo", "dogecoin"),
]

# Umbral para marcar "movimiento fuerte hoy" (% en 24h)
UMBRAL_MOVIMIENTO_FUERTE = 6.0

# Parámetros del motor (criterios Cava)
EMA_CORTA = 20      # swing / retroceso suave
EMA_MEDIA = 55      # define la tendencia de fondo (Fibonacci, como Cava)
EMA_LARGA = 200     # tendencia estructural / invalidación última
ADX_PERIOD = 14
RSI_PERIOD = 14

# Umbrales de régimen (ADX)
ADX_FUERTE = 30     # ADX>30 subiendo = tendencia fuerte
ADX_LATERAL = 25    # ADX<25 o cayendo = lateral

PERIODO_DESCARGA = "2y"   # 2 años: suficiente para EMA200 y soportes
