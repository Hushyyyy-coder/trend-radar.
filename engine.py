"""
=====================================================================
 TREND RADAR v2  —  Motor de decisión
=====================================================================
 Combina el método Cava (ADX como fuerza de tendencia, EMA55 como
 línea de fondo, soportes reales, señal de salida) con el score de
 sesgo bidireccional de trend-radar, ahora PONDERADO por el ADX.

 Diferencia clave con Cava: la tendencia de fondo NO se pone a mano,
 se DERIVA automáticamente de la estructura (precio vs EMA55/EMA200
 y fuerza ADX).

 ⚠️ Nada de esto es asesoramiento ni orden de operar. El score mide la
 fuerza de la tendencia ACTUAL, no predice el futuro. Las decisiones,
 y muy especialmente cualquier posición corta, son enteramente tuyas.
=====================================================================
"""
from __future__ import annotations
from config import ADX_FUERTE, ADX_LATERAL


# ---------------------------------------------------------------
#  RÉGIMEN (ADX) — fuerza de la tendencia
# ---------------------------------------------------------------
def market_regime(adx: float, adx_slope: str) -> tuple[str, str]:
    if adx > ADX_FUERTE and adx_slope == "up":
        return "strong", f"Tendencia fuerte (ADX {adx} > {ADX_FUERTE}, subiendo)"
    if adx < ADX_LATERAL or adx_slope == "down":
        return "range", f"Lateral / sin fuerza (ADX {adx} bajo o cayendo)"
    return "mixed", f"Transición (ADX {adx} entre {ADX_LATERAL}-{ADX_FUERTE})"


# ---------------------------------------------------------------
#  TENDENCIA DE FONDO (derivada automáticamente)
# ---------------------------------------------------------------
def derive_trend(price, ema55, ema200) -> tuple[str, str]:
    """
    Tendencia de fondo a partir de la estructura, sin intervención manual.
      up   : precio sobre EMA55 y EMA55 sobre EMA200 (estructura alcista)
      down : precio bajo EMA55 y EMA55 bajo EMA200 (estructura bajista)
      side : el resto (transición / sin estructura clara)
    """
    if ema200 is None:
        # Sin EMA200 (histórico corto): decidir solo con EMA55
        return ("up", "Alcista (precio sobre EMA55)") if price > ema55 \
            else ("down", "Bajista (precio bajo EMA55)")
    if price > ema55 and ema55 > ema200:
        return "up", "Alcista de fondo (precio > EMA55 > EMA200)"
    if price < ema55 and ema55 < ema200:
        return "down", "Bajista de fondo (precio < EMA55 < EMA200)"
    return "side", "Lateral / transición (estructura no alineada)"


# ---------------------------------------------------------------
#  NIVELES DE ENTRADA desde soportes reales
# ---------------------------------------------------------------
def entry_levels(supports: list, trend: str) -> tuple[list, float | None]:
    """
    En tendencia alcista, los tramos son los soportes reales detectados
    (hasta 3), de más cercano a más profundo. La invalidación es el stop
    del soporte más profundo. En no-alcista: sin tramos.
    """
    if trend != "up" or not supports:
        return [], None
    tramos = supports[:3]
    inval = tramos[-1]["stop"] if tramos else None
    return tramos, inval


def entry_signal(price, tramos, inval) -> str:
    if not tramos:
        return "Esperar (fuera de tendencia alcista)"
    if inval is not None and price < inval:
        return "STOP (bajo invalidación)"
    # Tramos ordenados de más cercano (arriba) a más profundo (abajo)
    niveles = [t["nivel"] for t in tramos]
    if price <= niveles[-1]:
        return "T3 activo (zona profunda)"
    if len(niveles) >= 2 and price <= niveles[-2]:
        return "T2 activo"
    if price <= niveles[0]:
        return "T1 activo"
    return "Esperar (sobre el primer soporte)"


# ---------------------------------------------------------------
#  SCORE DE SESGO ponderado por ADX
# ---------------------------------------------------------------
def bias_score(price, ema20, ema55, ema200, adx, adx_slope, rsi) -> tuple[int, int, str]:
    """
    Termómetro de la fuerza de la tendencia AHORA (no predicción).
    El ADX actúa de multiplicador: una estructura alcista CON fuerza (ADX
    alto) puntúa más alto que la misma estructura sin fuerza.
    """
    alcista, bajista = 0.0, 0.0

    # Estructura: posición frente a cada EMA
    for e in (ema20, ema55, ema200):
        if e is None:
            continue
        if price > e:
            alcista += 1
        else:
            bajista += 1

    # Orden de las EMAs (alineación de la tendencia)
    if ema200 is not None:
        if ema20 >= ema55 >= ema200:
            alcista += 1.5
        elif ema20 <= ema55 <= ema200:
            bajista += 1.5

    # RSI / momentum
    if rsi is not None:
        if 50 <= rsi < 70:
            alcista += 1
        elif rsi < 50:
            bajista += 1

    # Ponderación por fuerza de tendencia (ADX): amplifica el lado dominante
    if adx is not None:
        factor = 1.0 + min(max((adx - 20) / 40, 0), 1.0)  # 1.0 a 2.0 según ADX 20→60
        if adx_slope == "up":
            if alcista >= bajista:
                alcista *= factor
            else:
                bajista *= factor

    # Sobreextensión (riesgo de corrección a la baja)
    sobre = "⚪ Normal"
    d20 = (price / ema20 - 1) * 100 if ema20 else None
    puntos = 0
    if rsi is not None and rsi >= 70: puntos += 1
    if rsi is not None and rsi >= 80: puntos += 1
    if d20 is not None and d20 >= 20: puntos += 1
    if d20 is not None and d20 >= 40: puntos += 1
    if puntos >= 3:
        sobre = "🔴 Muy estirado (mayor riesgo de corrección)"
        bajista += 1
    elif puntos >= 1:
        sobre = "🟡 Algo estirado"

    total = alcista + bajista
    if total == 0:
        return 50, 50, sobre
    a = round(alcista / total * 100)
    return a, 100 - a, sobre


# ---------------------------------------------------------------
#  SEÑAL DE SALIDA (agotamiento) — fiel a Cava
# ---------------------------------------------------------------
def exit_signal(price, ema55, adx, adx_slope, buy_price=None) -> dict:
    pierde_ema = price < ema55
    adx_cae = (adx_slope == "down")
    n = int(pierde_ema) + int(adx_cae)
    if n == 0:
        estado, cls = "mantener", "ok"
        txt = "La tendencia aguanta: precio sobre EMA55 y la fuerza no se agota."
    elif n == 1:
        estado, cls = "vigilar", "warn"
        motivo = "el precio perdió la EMA55" if pierde_ema else "el ADX está cayendo"
        txt = f"Aviso: {motivo}. Aún no es prueba evidente de conclusión, vigila de cerca."
    else:
        estado, cls = "vender", "exit"
        txt = ("Señal de salida: precio bajo EMA55 y ADX cayendo. "
               "Prueba evidente de agotamiento. Valora vender.")
    pnl = round((price / buy_price - 1) * 100, 2) if buy_price else None
    return {"estado": estado, "cls": cls, "txt": txt,
            "pierde_ema": pierde_ema, "adx_cae": adx_cae, "pnl_pct": pnl}


# ---------------------------------------------------------------
#  PLAN DE OPERACIÓN: entrada, stop, objetivos, riesgo/recompensa
# ---------------------------------------------------------------
def trade_plan(price, trend, tramos, inval, supports, resistances):
    """
    Construye un plan accionable SOLO en tendencia alcista.
    - entrada: el primer soporte por debajo (mejor zona de compra), o el precio
      actual si ya está en zona.
    - stop: la invalidación (donde la tesis se rompe).
    - objetivos: las dos primeras resistencias por encima.
    - rr: ratio riesgo/recompensa al primer objetivo.
    Devuelve None si no hay tendencia alcista o faltan datos.
    """
    if trend != "up" or not tramos or inval is None:
        return None

    # Entrada: primer soporte por debajo del precio; si no hay, el precio actual
    entrada = price
    for t in tramos:
        if t["nivel"] < price:
            entrada = t["nivel"]
            break

    stop = inval
    riesgo = entrada - stop
    if riesgo <= 0:
        return None  # stop por encima de la entrada: plan inválido

    # Objetivos: primeras resistencias por encima de la entrada
    objetivos = [r["nivel"] for r in resistances if r["nivel"] > entrada][:2]
    if not objetivos:
        # Sin resistencias detectadas: objetivo por R/R 2:1 como referencia
        objetivos = [round(entrada + riesgo * 2, 6)]

    recompensa = objetivos[0] - entrada
    rr = round(recompensa / riesgo, 2) if riesgo > 0 else None

    # Veredicto del R/R
    if rr is None:
        verdict, vcls = "—", "warn"
    elif rr >= 2:
        verdict, vcls = "🟢 Buena relación: el objetivo compensa el riesgo", "ok"
    elif rr >= 1:
        verdict, vcls = "🟡 Aceptable, pero ajustada", "warn"
    else:
        verdict, vcls = "🔴 Mala relación: arriesgas más de lo que puedes ganar; espera mejor precio", "bad"

    en_zona = price <= entrada * 1.01  # ya está en zona de entrada (margen 1%)

    return {
        "entrada": round(entrada, 6),
        "stop": round(stop, 6),
        "objetivos": [round(o, 6) for o in objetivos],
        "riesgo_pct": round(riesgo / entrada * 100, 1),
        "recompensa_pct": round(recompensa / entrada * 100, 1),
        "rr": rr,
        "verdict": verdict, "vcls": vcls,
        "en_zona": en_zona,
    }


def plan_salida(price, resistances, ema55, salida):
    """
    Para quien YA tiene el activo: dónde tomar beneficios / vigilar la salida.
    - tomar_beneficios: primeras resistencias por encima (objetivos de venta).
    - proteger: la EMA55 como stop dinámico de la posición.
    - urgencia: hereda la señal de agotamiento (mantener/vigilar/vender).
    """
    tps = [r["nivel"] for r in resistances if r["nivel"] > price][:2]
    return {
        "tomar_beneficios": [round(t, 6) for t in tps],
        "proteger_bajo": round(ema55, 6) if ema55 else None,
        "estado": salida["estado"],
        "cls": salida["cls"],
        "txt": salida["txt"],
    }


# ---------------------------------------------------------------
#  EVALUACIÓN COMPLETA
# ---------------------------------------------------------------
def evaluate(snap: dict) -> dict | None:
    if not snap:
        return None
    price = snap["price"]
    ema20, ema55, ema200 = snap["ema20"], snap["ema55"], snap["ema200"]
    adx_v, adx_slope, rsi_v = snap["adx"], snap["adx_slope"], snap["rsi"]

    regime, regime_txt = market_regime(adx_v, adx_slope)
    trend, trend_txt = derive_trend(price, ema55, ema200)
    tramos, inval = entry_levels(snap["supports"], trend)
    senal = entry_signal(price, tramos, inval)
    al, ba, sobre = bias_score(price, ema20, ema55, ema200, adx_v, adx_slope, rsi_v)
    salida = exit_signal(price, ema55, adx_v, adx_slope)
    plan = trade_plan(price, trend, tramos, inval, snap["supports"], snap.get("resistances", []))
    salida_pos = plan_salida(price, snap.get("resistances", []), ema55, salida)

    # Emoji de régimen combinando fuerza + dirección
    if trend == "up":
        emoji = "🟢" if regime == "strong" else "🟡"
        regimen_nombre = "Alcista fuerte" if regime == "strong" else "Alcista"
    elif trend == "down":
        emoji = "🔴" if regime == "strong" else "🟠"
        regimen_nombre = "Bajista fuerte" if regime == "strong" else "Bajista"
    else:
        emoji = "⚪"
        regimen_nombre = "Lateral / transición"

    return {
        "price": price, "ema20": ema20, "ema55": ema55, "ema200": ema200,
        "adx": adx_v, "adx_slope": adx_slope, "rsi": rsi_v,
        "regime": regime, "regime_txt": regime_txt,
        "trend": trend, "trend_txt": trend_txt,
        "emoji": emoji, "regimen_nombre": regimen_nombre,
        "tramos": tramos, "inval": inval, "senal": senal,
        "sesgo_alcista": al, "sesgo_bajista": ba, "sobreextension": sobre,
        "salida": salida, "supports": snap["supports"],
        "plan": plan, "salida_pos": salida_pos,
        "resistances": snap.get("resistances", []),
        "range_30": snap.get("range_30"), "range_90": snap.get("range_90"),
        "bars": snap["bars"], "asof": snap["asof"],
    }
