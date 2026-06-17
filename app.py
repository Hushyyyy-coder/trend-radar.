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

**Precio en vivo y "% hoy"** = el precio grande es el **actual en tiempo real** (CoinGecko) y el % es su movimiento de hoy. Si algo se mueve fuerte, sale 🚀/🔻. Debajo, en pequeño, el "cierre Yahoo" es el dato con el que se calcula la tendencia (va un día por detrás, es normal). ⚠️ Que algo suba fuerte hoy **no** cambia la tendencia de fondo: un solo día no confirma nada. Tienes los dos datos para que decidas tú si es el inicio de un giro o un rebote pasajero.

**Rango (suelo–techo)** = la "caja" en la que se mueve el activo, en dos ventanas (30 y 90 días). La barrita de colores muestra dónde está el precio dentro de la caja: pegado al **🔻 suelo** (verde, posible zona de compra) o al **🔺 techo** (rojo, resistencia / posible toma de beneficios). En el detalle ves los suelos y techos concretos (niveles que el precio respetó).

**📋 Plan de entrada** (en el detalle, solo en activos alcistas) = entrada (mejor soporte), stop (invalidación) y objetivos (resistencias), con el ratio **Riesgo/Recompensa**. El R/R compara lo que puedes perder con lo que puedes ganar: con 1:3 puedes fallar más de la mitad de las veces y aun así ganar; con 1:0.5 necesitas acertar el 70-80% solo para no perder. 🟢 R/R≥2 bueno · 🟡 1-2 ajustado · 🔴 <1 malo. **Mide si la operación está bien planteada, no si saldrá bien.**

**📤 Plan de salida** = si ya tienes el activo: dónde tomar beneficios (resistencias) y por dónde proteger la posición (EMA55).

**Salida** = avisa de agotamiento: 🟢 mantener · 🟡 vigilar (perdió EMA55 *o* ADX cae) · 🔴 vender (las dos).
""")


@st.cache_data(ttl=1800, show_spinner=False)
def cargar_snapshot(ticker):
    return data.fetch_snapshot(ticker)


@st.cache_data(ttl=120, show_spinner=False)
def cargar_vivos():
    # Precios en vivo con caché corta (2 min) para que el % de hoy esté fresco.
    return data.precios_vivos()


prog = st.progress(0.0, text="Analizando tendencias (Yahoo Finance)…")
datos = {}
total = len(ACTIVOS)
for i, (ticker, nombre, cat, cg_id) in enumerate(ACTIVOS):
    prog.progress((i + 1) / total, text=f"Revisando {nombre} ({i+1}/{total})…")
    snap = cargar_snapshot(ticker)
    datos[nombre] = {"cat": cat, "ticker": ticker, "cg_id": cg_id, "v": engine.evaluate(snap)}
prog.progress(1.0, text="Trayendo precios en vivo…")
vivos_px = cargar_vivos()   # precio actual + % 24h de todos
prog.empty()

vivos = {k: v for k, v in datos.items() if v["v"]}
if not vivos:
    st.error("No se pudieron cargar datos de Yahoo Finance ahora mismo. Reintenta en 1-2 min.")
    st.stop()

orden = sorted(vivos.items(), key=lambda kv: kv[1]["v"]["sesgo_alcista"], reverse=True)

# =================================================================
#  SEGUIMIENTO DE POSICIONES + REGISTRO DE OPERACIONES
# =================================================================
import json as _json
import datetime as _dt

if "posiciones" not in st.session_state:
    st.session_state.posiciones = []      # abiertas
if "historial" not in st.session_state:
    st.session_state.historial = []       # cerradas
if "cerrando" not in st.session_state:
    st.session_state.cerrando = None      # índice de la posición que se está cerrando

def _precio_actual(activo):
    info = vivos.get(activo)
    if not info:
        return None
    px = vivos_px.get(info["cg_id"])
    return px["precio"] if px else None

with st.expander("💼 Mis posiciones y registro", expanded=bool(st.session_state.posiciones)):
    st.caption("⚠️ Calcula el P/L como compra al contado. NO conoce apalancamiento ni precio "
               "de liquidación: para futuros, tu plataforma es la fuente fiable. "
               "Descarga tu registro para conservarlo entre sesiones (abajo).")

    # ---- Cargar registro desde archivo ----
    subido = st.file_uploader("Cargar registro guardado (.json)", type=["json"], key="upload_reg")
    if subido is not None and not st.session_state.get("_cargado"):
        try:
            cont = _json.load(subido)
            st.session_state.posiciones = cont.get("posiciones", [])
            st.session_state.historial = cont.get("historial", [])
            st.session_state._cargado = True
            st.success("Registro cargado.")
            st.rerun()
        except Exception:
            st.error("No se pudo leer el archivo.")

    # ---- Añadir nueva posición ----
    st.markdown("**➕ Abrir posición**")
    c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
    nuevo_activo = c1.selectbox("Activo", [n for n, _ in orden], key="np_activo")
    nuevo_precio = c2.number_input("Precio entrada", min_value=0.0, value=0.0, format="%.6f", key="np_precio")
    nuevo_size = c3.number_input("Tamaño ($)", min_value=0.0, value=0.0, format="%.2f", key="np_size")
    c4.write(""); c4.write("")
    if c4.button("Añadir"):
        if nuevo_precio > 0 and nuevo_size > 0:
            st.session_state.posiciones.append({
                "activo": nuevo_activo, "entrada": nuevo_precio, "size": nuevo_size,
                "fecha_apertura": _dt.date.today().isoformat(),
            })
            st.rerun()
        else:
            st.warning("Indica precio de entrada y tamaño mayores que 0.")

    # ---- Posiciones abiertas ----
    if st.session_state.posiciones:
        st.markdown("**Posiciones abiertas**")
        total_pl = 0.0
        for idx, pos in enumerate(st.session_state.posiciones):
            px = _precio_actual(pos["activo"])
            cols = st.columns([2, 2, 2, 2, 1, 1])
            cols[0].markdown(f"**{pos['activo']}**")
            cols[1].markdown(f"Entrada {pos['entrada']:.6g}")
            if px is not None:
                pl_pct = (px / pos["entrada"] - 1) * 100
                pl_usd = pos["size"] * pl_pct / 100
                total_pl += pl_usd
                col = "#2e7d32" if pl_pct >= 0 else "#c62828"
                cols[2].markdown(f"Ahora {px:.6g}")
                cols[3].markdown(f"<span style='color:{col};font-weight:700;'>{pl_pct:+.1f}% ({pl_usd:+.2f}$)</span>",
                                 unsafe_allow_html=True)
            else:
                cols[2].markdown("_sin precio_")
            if cols[4].button("Cerrar", key=f"close_{idx}"):
                st.session_state.cerrando = idx
                st.rerun()
            if cols[5].button("🗑️", key=f"del_{idx}"):
                st.session_state.posiciones.pop(idx)
                st.rerun()

            # Formulario de cierre para esta posición
            if st.session_state.cerrando == idx:
                with st.container():
                    cc1, cc2 = st.columns([3, 1])
                    px_def = float(px) if px else float(pos["entrada"])
                    precio_cierre = cc1.number_input(
                        f"Precio de cierre de {pos['activo']}", min_value=0.0,
                        value=px_def, format="%.6f", key=f"pc_{idx}")
                    cc2.write(""); cc2.write("")
                    if cc2.button("Confirmar cierre", key=f"conf_{idx}"):
                        res_pct = (precio_cierre / pos["entrada"] - 1) * 100
                        res_usd = pos["size"] * res_pct / 100
                        st.session_state.historial.append({
                            "activo": pos["activo"],
                            "entrada": pos["entrada"],
                            "salida": round(precio_cierre, 8),
                            "size": pos["size"],
                            "resultado_pct": round(res_pct, 2),
                            "resultado_usd": round(res_usd, 2),
                            "fecha_apertura": pos.get("fecha_apertura", ""),
                            "fecha_cierre": _dt.date.today().isoformat(),
                        })
                        st.session_state.posiciones.pop(idx)
                        st.session_state.cerrando = None
                        st.rerun()

        col_t = "#2e7d32" if total_pl >= 0 else "#c62828"
        st.markdown(f"**Total abierto:** <span style='color:{col_t};'>{total_pl:+.2f}$</span>",
                    unsafe_allow_html=True)

    # ---- Historial de operaciones cerradas ----
    if st.session_state.historial:
        st.markdown("---")
        st.markdown("**📒 Registro de operaciones cerradas**")
        df_hist = pd.DataFrame(st.session_state.historial)
        df_hist = df_hist.rename(columns={
            "activo": "Activo", "entrada": "Entrada", "salida": "Salida",
            "resultado_pct": "Result. %", "resultado_usd": "Result. $",
            "fecha_apertura": "Abierta", "fecha_cierre": "Cerrada",
        })
        st.dataframe(df_hist[["Activo", "Entrada", "Salida", "Result. %", "Result. $", "Abierta", "Cerrada"]],
                     use_container_width=True, hide_index=True)
        total_hist = sum(h["resultado_usd"] for h in st.session_state.historial)
        ganadoras = sum(1 for h in st.session_state.historial if h["resultado_usd"] > 0)
        n = len(st.session_state.historial)
        col_h = "#2e7d32" if total_hist >= 0 else "#c62828"
        st.markdown(f"**Resultado acumulado:** <span style='color:{col_h};'>{total_hist:+.2f}$</span> "
                    f"· {ganadoras}/{n} ganadoras", unsafe_allow_html=True)

    # ---- Descargar registro ----
    if st.session_state.posiciones or st.session_state.historial:
        registro = {"posiciones": st.session_state.posiciones,
                    "historial": st.session_state.historial}
        st.download_button(
            "💾 Descargar registro (.json)",
            data=_json.dumps(registro, ensure_ascii=False, indent=2),
            file_name=f"registro_trades_{_dt.date.today().isoformat()}.json",
            mime="application/json",
        )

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


from config import UMBRAL_MOVIMIENTO_FUERTE

def live_de(info):
    """Devuelve (precio_vivo, chg24h, marca_html) para un activo, o (None, None, '')."""
    px = vivos_px.get(info["cg_id"])
    if not px:
        return None, None, ""
    chg = px["chg24h"]
    marca = ""
    if chg >= UMBRAL_MOVIMIENTO_FUERTE:
        marca = f"<span style='background:#1e7d34;padding:1px 7px;border-radius:10px;font-size:0.8em;'>🚀 +{chg}% hoy</span>"
    elif chg <= -UMBRAL_MOVIMIENTO_FUERTE:
        marca = f"<span style='background:#a83232;padding:1px 7px;border-radius:10px;font-size:0.8em;'>🔻 {chg}% hoy</span>"
    return px["precio"], chg, marca


def datos_fiables(info):
    """
    Comprueba que el histórico de Yahoo cuadra con el precio en vivo.
    Si el cierre de Yahoo difiere más de 5x del precio real, los datos
    de tendencia son basura (ticker equivocado) y no deben mostrarse.
    """
    v = info["v"]
    px = vivos_px.get(info["cg_id"])
    if not px or not v:
        return True  # sin precio en vivo no podemos comparar; asumimos OK
    cierre = v["price"]
    vivo = px["precio"]
    if cierre <= 0 or vivo <= 0:
        return False
    ratio = max(cierre, vivo) / min(cierre, vivo)
    return ratio <= 5  # más de 5x de diferencia = datos incoherentes


def caja_rango(rango, label):
    """Barrita que muestra dónde está el precio entre suelo y techo."""
    if not rango or rango["pos_pct"] is None:
        return ""
    pos = max(0, min(100, rango["pos_pct"]))
    return f"""
    <div style="margin-top:6px;font-size:0.78em;color:#ddd;">
      <div style="display:flex;justify-content:space-between;">
        <span>🔻 {rango['suelo']:.6g}</span>
        <span style="opacity:0.7;">{label} ({rango['dias']}d)</span>
        <span>🔺 {rango['techo']:.6g}</span>
      </div>
      <div style="position:relative;height:8px;background:linear-gradient(90deg,#1e7d34,#c8881a,#a83232);
                  border-radius:4px;margin-top:2px;">
        <div style="position:absolute;left:{pos}%;top:-3px;width:3px;height:14px;
                    background:#fff;border-radius:2px;transform:translateX(-50%);"></div>
      </div>
    </div>"""


if "Tabla" in vista:
    filas = []
    for nombre, info in orden:
        v = info["v"]
        sup = v["tramos"]
        px_vivo, chg, _ = live_de(info)
        r90 = v.get("range_90") or {}
        filas.append({
            "Ticker": nombre, "Categoría": info["cat"],
            "Precio vivo": px_vivo if px_vivo is not None else v["price"],
            "% hoy": chg,
            "Régimen": f'{v["emoji"]} {v["regimen_nombre"]}',
            "ADX": v["adx"], "Señal": v["senal"],
            "Suelo 90d": r90.get("suelo"), "Techo 90d": r90.get("techo"),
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
        px_vivo, chg, marca = live_de(info)
        # Línea de precio: en vivo si lo tenemos, con el % de hoy y color
        if px_vivo is not None:
            col_chg = "#7CFC9A" if chg >= 0 else "#FF9B9B"
            linea_precio = (f"💲 {px_vivo:.6g} "
                            f"<span style='color:{col_chg};font-size:0.85em;'>({chg:+.1f}% hoy)</span> "
                            f"{marca}")
            cierre_txt = f"<div style='font-size:0.72em;opacity:0.6;margin-top:1px;'>cierre Yahoo {v['price']:.6g}</div>"
        else:
            linea_precio = f"💲 {v['price']:.6g}"
            cierre_txt = ""
        with cols[i % 2]:
            if not datos_fiables(info):
                # Histórico de Yahoo incoherente con el precio real: no mostramos análisis falso
                px_show = f"{px_vivo:.6g}" if px_vivo is not None else "?"
                st.markdown(f"""
                <div style="background:#3a2b2b;border:1px solid #a83232;border-radius:12px;
                            padding:14px 16px;margin-bottom:4px;color:#fff;">
                  <div style="display:flex;justify-content:space-between;align-items:baseline;">
                    <span style="font-size:1.35em;font-weight:700;">{nombre}</span>
                    <span style="font-size:0.8em;opacity:0.8;">{info['cat']}</span>
                  </div>
                  <div style="font-size:1.0em;margin-top:2px;">💲 {px_show} (precio en vivo)</div>
                  <div style="font-size:0.9em;margin-top:8px;color:#FF9B9B;">
                    ⚠️ Datos de tendencia no disponibles: el histórico de esta fuente no
                    coincide con el precio real. Revisar el ticker en config.py.
                  </div>
                </div>""", unsafe_allow_html=True)
                continue
            st.markdown(f"""
            <div style="background:{color_bg(v['regimen_nombre'])};border-radius:12px;
                        padding:14px 16px;margin-bottom:4px;color:#fff;">
              <div style="display:flex;justify-content:space-between;align-items:baseline;">
                <span style="font-size:1.35em;font-weight:700;">{nombre}</span>
                <span style="font-size:0.8em;opacity:0.8;">{info['cat']}</span>
              </div>
              <div style="font-size:1.0em;margin-top:2px;">{linea_precio}</div>
              {cierre_txt}
              <div style="font-size:1.05em;font-weight:600;margin-top:6px;">
                {v['emoji']} {v['regimen_nombre']} · ADX {v['adx']}
              </div>
              <div style="font-size:0.95em;margin-top:4px;">{v['senal']}</div>
              {caja_rango(v.get('range_30'), 'rango corto')}
              {caja_rango(v.get('range_90'), 'rango medio')}
            </div>""", unsafe_allow_html=True)
            st.markdown(barra(v["sesgo_alcista"], v["sesgo_bajista"]), unsafe_allow_html=True)
            with st.expander(f"Detalle {nombre}"):
                # ===== PLAN DE OPERACIÓN (lo más importante, arriba) =====
                plan = v.get("plan")
                if plan:
                    vcolor = {"ok": "#1e4620", "warn": "#5a4d1e", "bad": "#5a1e1e"}[plan["vcls"]]
                    objs = " · ".join(f"{o:.6g}" for o in plan["objetivos"])
                    zona_txt = "✅ el precio YA está en zona de entrada" if plan["en_zona"] \
                        else "⏳ esperar a que el precio baje a la zona de entrada"
                    st.markdown(f"""
                    <div style="background:{vcolor};border-radius:10px;padding:12px 14px;color:#fff;">
                      <div style="font-weight:700;font-size:1.05em;margin-bottom:6px;">📋 Plan de entrada</div>
                      📥 <b>Entrada:</b> {plan['entrada']:.6g} &nbsp;·&nbsp; {zona_txt}<br>
                      🛑 <b>Stop:</b> {plan['stop']:.6g} (riesgo {plan['riesgo_pct']}%)<br>
                      🎯 <b>Objetivos:</b> {objs} (potencial +{plan['recompensa_pct']}%)<br>
                      ⚖️ <b>Riesgo/Recompensa:</b> 1 : {plan['rr']}<br>
                      <span style="font-size:0.92em;">{plan['verdict']}</span>
                    </div>
                    """, unsafe_allow_html=True)
                    st.caption("El R/R dice si la operación está bien planteada (gestión de riesgo), "
                               "no si saldrá bien. Son niveles condicionales, no una predicción.")

                # ===== PLAN DE SALIDA (si ya tienes el activo) =====
                sp = v.get("salida_pos")
                if sp:
                    icono_s = {"ok": "🟢", "warn": "🟡", "exit": "🔴"}[sp["cls"]]
                    tps = " · ".join(f"{t:.6g}" for t in sp["tomar_beneficios"]) or "sin resistencia clara cerca"
                    prot = f"{sp['proteger_bajo']:.6g}" if sp["proteger_bajo"] else "—"
                    st.markdown(f"**📤 Si ya tienes {nombre}:** tomar beneficios en {tps} · "
                                f"proteger por debajo de {prot} (EMA55) · "
                                f"estado: {icono_s} {sp['estado']}")

                st.divider()
                st.write(f"**Tendencia de fondo:** {v['trend_txt']}")
                st.write(f"**Régimen:** {v['regime_txt']}")
                # Rango: la caja en la que se mueve
                for r, etiq in ((v.get("range_30"), "últimos 30 días"),
                                (v.get("range_90"), "últimos 90 días")):
                    if r:
                        st.write(f"**Rango {etiq}:** entre **{r['suelo']:.6g}** (suelo) y "
                                 f"**{r['techo']:.6g}** (techo) · estás a {r['dist_suelo_pct']}% "
                                 f"del suelo y a {r['dist_techo_pct']}% del techo")
                # Suelos concretos
                if v["supports"]:
                    st.write("**Suelos (soportes respetados):**")
                    for s in v["supports"]:
                        st.write(f"- **{s['nivel']:.6g}** ({s['tipo']}) · a {s['dist_pct']}% por debajo")
                # Techos concretos
                if v.get("resistances"):
                    st.write("**Techos (resistencias):**")
                    for rr in v["resistances"]:
                        st.write(f"- **{rr['nivel']:.6g}** ({rr['tipo']}) · debe subir {rr['dist_pct']}%")
                if v["tramos"]:
                    st.write("**Tramos de entrada (DCA, en tendencia alcista):**")
                    for j, t in enumerate(v["tramos"], 1):
                        st.write(f"- T{j}: **{t['nivel']:.6g}** ({t['tipo']}) · "
                                 f"stop {t['stop']:.6g} · a {t['dist_pct']}% del precio")
                    st.write(f"⚠️ **Invalidación:** {v['inval']:.6g}")
                else:
                    st.write("_Sin tramos de compra: fuera de tendencia alcista._")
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
