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

# Activos: (ticker_yahoo, nombre_legible, categoria)
# Mismos que dca-radar, con su símbolo de Yahoo Finance.
ACTIVOS = [
    ("BTC-USD",   "BTC",    "Nucleo"),
    ("ETH-USD",   "ETH",    "Nucleo"),
    ("SOL-USD",   "SOL",    "Nucleo"),
    ("HYPE-USD",  "HYPE",   "Lider_vivo"),
    ("TAO-USD",   "TAO",    "Lider_vivo"),
    ("LINK-USD",  "LINK",   "Lider_vivo"),
    ("ONDO-USD",  "ONDO",   "Lider_vivo"),
    ("QNT-USD",   "QNT",    "Lider_vivo"),
    ("RENDER-USD","RENDER", "Beta_debil"),
    ("NEAR-USD",  "NEAR",   "Beta_debil"),
    ("AVAX-USD",  "AVAX",   "Beta_debil"),
    ("ADA-USD",   "ADA",    "Beta_debil"),
    ("DOGE-USD",  "DOGE",   "Meme_ciclo"),
]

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
