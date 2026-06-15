"""
=====================================================================
 TREND RADAR v2  —  App web (Streamlit)
=====================================================================
 Identifica la tendencia con el método Cava (ADX = fuerza, EMA55 =
 línea de fondo), deriva la tendencia automáticamente, coloca los
 tramos en soportes reales y avisa cuando la tendencia se agota.

 Score de sesgo ponderado por ADX: termómetro de la FUERZA de la
 tendencia actual. NO es predicción ni orden de operar (ni cortos).
=====================================================================
"""
from __future__ import annotations
import datetime as dt
import pandas as pd
import streamlit as st

from config import ACTIVOS
import data
import engine

st.set_page_config(page_title="Trend Radar v2", page_icon="📡", layout="wide")
st.title("📡 Trend Radar v2")
st.caption(
    "Identifica la **tendencia y su fuerza** (método Cava: ADX + EMA55). "
    f"Actualizado: {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC · No es asesoramiento financiero."
)

with st.expander("ℹ️ Cómo leer esta app (léelo una vez)"):
    st.markdown("""
**Tendencia + fuerza.** El color resume las dos cosas:
- 🟢 **Alcista fuerte** — estructura alcista (precio > EMA55 > EMA200) **y** ADX alto: la tendencia tiene fuerza. Es la situación más fiable para comprar retrocesos.
- 🟡 **Alcista** — estructura alcista pero sin fuerza confirmada (ADX flojo). Cautela.
- ⚪ **Lateral / transición** — sin estructura ni dirección clara. Esperar.
- 🟠 **Bajista** / 🔴 **Bajista fuerte** — estructura bajista. **No da tramos de compra.**

**ADX** = mide *cuánta fuerza* tiene la tendencia (no su dirección). Es la mejora clave: distingue una tendencia de verdad de un "está sobre las medias de chiripa".

**Tramos de entrada** = soportes **reales** detectados en el gráfico (mínimos repetidos, origen del último tramo, huecos, media 200), no niveles teóricos. La app propone; tú decides cuál vigilar.

**Score de sesgo** (ponderado por ADX) = termómetro de la fuerza de la tendencia **ahora**. ⚠️ **NO es probabilidad de que suba o baje**, ni señal para abrir cortos. El mercado puede girar y el score no lo anticipa.

**Salida** = avisa de agotamiento: 🟢 mantener · 🟡 vigilar (perdió EMA55 *o* ADX cae) · 🔴 vender (las dos).
""")


@st.cache_data(ttl=1800, show_spinner=False)
def cargar():
    out = {}
    for ticker, nombre, cat in ACTIVOS:
        snap = data.fetch_snapshot(ticker)
        out[nombre] = {"cat": cat, "ticker": ticker, "v": engine.evaluate(snap)}
    return out


prog = st.progress(0.0, text="Analizando tendencias (Yahoo Finance)…")
datos = {}
total = len(ACTIVOS)
for i, (ticker, nombre, cat) in enumerate(ACTIVOS):
    prog.progress((i + 1) / total, text=f"Revisando {nombre} ({i+1}/{total})…")
    snap = data.fetch_snapshot(ticker)
    datos[nombre] = {"cat": cat, "ticker": ticker, "v": engine.evaluate(snap)}
prog.empty()

vivos = {k: v for k, v in datos.items() if v["v"]}
if not vivos:
    st.error("No se pudieron cargar datos de Yahoo Finance ahora mismo. Reintenta en 1-2 min.")
    st.stop()

orden = sorted(vivos.items(), key=lambda kv: kv[1]["v"]["sesgo_alcista"], reverse=True)
st.subheader("Activos (de mayor a menor sesgo alcista)")
vista = st.radio("Vista:", ["📱 Tarjetas", "💻 Tabla"], horizontal=True, label_visibility="collapsed")


def barra(al, ba):
    return f"""
    <div style="display:flex;height:24px;border-radius:6px;overflow:hidden;
                font-size:0.78em;font-weight:700;color:#fff;">
      <div style="width:{al}%;background:#1e7d34;display:flex;align-items:center;justify-content:center;">{al}%</div>
      <div style="width:{ba}%;background:#a83232;display:flex;align-items:center;justify-content:center;">{ba}%</div>
    </div>"""


def color_bg(nombre_reg):
    return {"Alcista fuerte": "#1e4620", "Alcista": "#5a4d1e",
            "Lateral / transición": "#2b2b2b", "Bajista": "#5a3a1e",
            "Bajista fuerte": "#5a1e1e"}.get(nombre_reg, "#2b2b2b")


if "Tabla" in vista:
    filas = []
    for nombre, info in orden:
        v = info["v"]
        sup = v["tramos"]
        filas.append({
            "Ticker": nombre, "Categoría": info["cat"], "Precio": v["price"],
            "Régimen": f'{v["emoji"]} {v["regimen_nombre"]}',
            "ADX": v["adx"], "Señal": v["senal"],
            "Sesgo ↑": v["sesgo_alcista"], "Sesgo ↓": v["sesgo_bajista"],
            "RSI": v["rsi"], "Sobreext.": v["sobreextension"],
            "Salida": v["salida"]["estado"],
            "T1": sup[0]["nivel"] if len(sup) > 0 else None,
            "T2": sup[1]["nivel"] if len(sup) > 1 else None,
            "T3": sup[2]["nivel"] if len(sup) > 2 else None,
            "Invalid.": v["inval"],
        })
    st.dataframe(pd.DataFrame(filas), use_container_width=True, hide_index=True, height=520)
else:
    cols = st.columns(2)
    for i, (nombre, info) in enumerate(orden):
        v = info["v"]
        with cols[i % 2]:
            st.markdown(f"""
            <div style="background:{color_bg(v['regimen_nombre'])};border-radius:12px;
                        padding:14px 16px;margin-bottom:4px;color:#fff;">
              <div style="display:flex;justify-content:space-between;align-items:baseline;">
                <span style="font-size:1.35em;font-weight:700;">{nombre}</span>
                <span style="font-size:0.8em;opacity:0.8;">{info['cat']}</span>
              </div>
              <div style="font-size:1.0em;margin-top:2px;">💲 {v['price']:.6g}</div>
              <div style="font-size:1.05em;font-weight:600;margin-top:6px;">
                {v['emoji']} {v['regimen_nombre']} · ADX {v['adx']}
              </div>
              <div style="font-size:0.95em;margin-top:4px;">{v['senal']}</div>
            </div>""", unsafe_allow_html=True)
            st.markdown(barra(v["sesgo_alcista"], v["sesgo_bajista"]), unsafe_allow_html=True)
            with st.expander(f"Detalle {nombre}"):
                st.write(f"**Tendencia de fondo:** {v['trend_txt']}")
                st.write(f"**Régimen:** {v['regime_txt']}")
                if v["tramos"]:
                    st.write("**Soportes / tramos de entrada (niveles reales):**")
                    for j, t in enumerate(v["tramos"], 1):
                        st.write(f"- T{j}: **{t['nivel']:.6g}** ({t['tipo']}) · "
                                 f"stop {t['stop']:.6g} · a {t['dist_pct']}% del precio")
                    st.write(f"⚠️ **Invalidación:** {v['inval']:.6g}")
                else:
                    st.write("**Sin tramos:** fuera de tendencia alcista. Esperar confirmación.")
                st.write(f"**RSI(14):** {v['rsi']} · **Sobreextensión:** {v['sobreextension']}")
                sal = v["salida"]
                icono = {"ok": "🟢", "warn": "🟡", "exit": "🔴"}[sal["cls"]]
                st.write(f"**Salida:** {icono} {sal['estado']} — {sal['txt']}")
                ema200_txt = f"{v['ema200']:.6g}" if v["ema200"] else "—"
                st.caption(f"EMA55 {v['ema55']:.6g} · EMA200 {ema200_txt} · "
                           f"{v['bars']} velas (al {v['asof']})")
                st.caption("El sesgo mide fuerza de tendencia actual, no predice el futuro "
                           "ni es orden de operar en corto.")

st.divider()
st.caption(f"Datos: Yahoo Finance · caché 30 min · {len(vivos)}/{len(ACTIVOS)} activos. "
           "Las alertas las envía el vigilante (watcher.py), no esta pantalla.")

if st.button("🔄 Actualizar datos ahora"):
    st.cache_data.clear()
    st.rerun()
