# 📡 Trend Radar v2

Evolución de trend-radar que incorpora el motor de identificación de tendencia
del **método Cava**. En lugar de mirar solo *dónde* está el precio, mide
*con qué fuerza* se mueve la tendencia.

## Qué cambia respecto a la v1

| | v1 | **v2 (Cava)** |
|---|---|---|
| Datos | CoinGecko | **Yahoo Finance** (High/Low/Close, 2 años) |
| Medias | SMA simples | **EMA** exponenciales (20/55/200) |
| Fuerza de tendencia | — | **ADX(14)** — la mejora clave |
| Tendencia de fondo | — | **derivada automáticamente** |
| Tramos de entrada | medias teóricas | **soportes reales** del gráfico |
| Señal de salida | — | **agotamiento** (pierde EMA55 + ADX cae) |
| Score de sesgo | por estructura | **ponderado por ADX** |

## Cómo identifica la tendencia

1. **ADX** mide la fuerza: ADX>30 subiendo = tendencia fuerte; ADX bajo o cayendo = lateral.
2. **EMA55 y EMA200** definen la dirección de fondo (alcista/lateral/bajista), derivada sin intervención manual.
3. Combinando ambas sale el régimen: 🟢 Alcista fuerte · 🟡 Alcista · ⚪ Lateral · 🟠 Bajista · 🔴 Bajista fuerte.
4. En alcista, los **tramos de compra** son soportes reales detectados (mínimos repetidos, origen del último tramo, huecos, media 200).
5. La **señal de salida** avisa cuando la tendencia se agota.

## ⚠️ Importante

- El **score de sesgo NO es una predicción** ni probabilidad de subida/bajada.
  Mide la fuerza de la tendencia *ahora*, ponderada por el ADX.
- No es asesoramiento financiero ni orden de operar, **ni en largo ni en corto**.
  Una posición corta es mucho más arriesgada y la decisión es enteramente tuya.

## Archivos

| Archivo | Para qué |
|---|---|
| `config.py` | Activos y parámetros (única fuente de verdad). |
| `data.py` | Descarga Yahoo + indicadores (EMA, ADX, RSI, soportes). |
| `engine.py` | Régimen, tendencia auto, tramos, salida, score. |
| `app.py` | App web Streamlit. |
| `watcher.py` | Alertas a Telegram. |
| `.github/workflows/watcher.yml` | Ejecuta el watcher cada 4 h. |

## Despliegue

**App:** Streamlit Community Cloud apuntando a `app.py`.
**Alertas:** secrets `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID` en GitHub Actions.

## Local

```bash
pip install -r requirements.txt
python data.py        # autodiagnóstico: comprueba que Yahoo responde
streamlit run app.py
```

## Nota sobre tickers

Algunas cripto pequeñas pueden no tener histórico largo en Yahoo Finance
(o usar otro símbolo). Si un activo no carga, ajusta su ticker en `config.py`
o ejecuta `python data.py` para ver cuáles responden.
