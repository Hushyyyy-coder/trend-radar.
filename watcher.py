"""
=====================================================================
 TREND RADAR v2  —  Vigilante (watcher) con alertas a Telegram
=====================================================================
 Corre en la nube (GitHub Actions). Avisa cuando CAMBIA algo relevante:
   - cambio de régimen/tendencia (p.ej. Alcista → Bajista)
   - entra en zona de soporte (T1/T2/T3) en tendencia alcista
   - rompe invalidación
   - señal de salida por agotamiento (perdió EMA55 + ADX cae)

 Guarda el último estado en estado.json y solo avisa ante cambios.
 Secretos en GitHub: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
=====================================================================
"""
import os, json, time, requests
from config import ACTIVOS
import data
import engine

ESTADO_FILE = "estado.json"
TG_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def cargar_estado():
    try:
        with open(ESTADO_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def guardar_estado(e):
    with open(ESTADO_FILE, "w") as f:
        json.dump(e, f, indent=2, ensure_ascii=False)


def telegram(msg):
    if not TG_TOKEN or not TG_CHAT:
        print("! Faltan TELEGRAM_TOKEN / TELEGRAM_CHAT_ID")
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
            data={"chat_id": TG_CHAT, "text": msg, "parse_mode": "Markdown"},
            timeout=20,
        )
    except Exception as ex:
        print("error telegram:", ex)


def main():
    if os.environ.get("TEST") == "1":
        telegram("✅ *Prueba de Trend Radar v2*\n\nSi ves este mensaje, el bot está "
                 "bien conectado. Te avisaré de cambios de tendencia, zonas de compra "
                 "y señales de salida por agotamiento.")
        print("Mensaje de prueba enviado.")
        return

    estado = cargar_estado()
    cambios = []
    fallos = 0

    for ticker, nombre, cat in ACTIVOS:
        v = engine.evaluate(data.fetch_snapshot(ticker))
        if not v:
            fallos += 1
            time.sleep(2)
            continue

        clave = f"{v['regimen_nombre']}|{v['senal']}|{v['salida']['estado']}"
        prev = estado.get(nombre)

        if clave != prev:
            reg_prev = (prev or "||").split("|")[0]
            sal_prev = (prev or "||").split("|")[-1]

            # 1. cambio de régimen
            if v["regimen_nombre"] != reg_prev and reg_prev:
                cambios.append(
                    f"{v['emoji']} *{nombre}* cambió: _{reg_prev}_ → *{v['regimen_nombre']}* "
                    f"(ADX {v['adx']}). Precio ${v['price']:.6g}. Sesgo ↑{v['sesgo_alcista']}/↓{v['sesgo_bajista']}."
                )
            # 2. zona de compra
            elif any(x in v["senal"] for x in ("T1", "T2", "T3")):
                cambios.append(
                    f"🟢 *{nombre}* en zona de compra: *{v['senal']}*. "
                    f"Precio ${v['price']:.6g} ({v['regimen_nombre']}, ADX {v['adx']})."
                )
            # 3. rotura de invalidación
            elif "STOP" in v["senal"]:
                cambios.append(
                    f"🛑 *{nombre}* rompió invalidación (${v['inval']:.6g}). "
                    f"Precio ${v['price']:.6g}. La tendencia se ha roto."
                )
            # 4. señal de salida (solo si empeora)
            elif v["salida"]["estado"] == "vender" and sal_prev != "vender":
                cambios.append(
                    f"🔴 *{nombre}* — señal de SALIDA: {v['salida']['txt']} "
                    f"Precio ${v['price']:.6g}."
                )
        estado[nombre] = clave
        time.sleep(2)

    if fallos:
        print(f"Aviso: {fallos} activos sin datos este ciclo.")
    if cambios:
        telegram("📡 *Trend Radar v2 — alertas*\n\n" + "\n\n".join(cambios))
        print("Enviadas", len(cambios), "alertas.")
    else:
        print("Sin cambios relevantes.")

    guardar_estado(estado)


if __name__ == "__main__":
    main()
