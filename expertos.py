CULTIVOS = {
 "papa": "tizon tardio (Phytophthora infestans), tizon temprano, pulgones y carencias",
 "maiz": "chicharrita (Dalbulus maidis) y achaparramiento, cogollero, roya y tizon foliar",
 "trigo": "roya amarilla, roya de la hoja, mancha amarilla, fusariosis y pulgones",
}
REGLAS = ("No inventes datos. Viento: apto para pulverizar hasta 20 km/h. No des horarios ni productos. "
          "No uses la palabra optimo. No llames alta ni baja a la humedad si esta entre 40 y 70%. ")

DIFERENCIAS = {"papa": ("Diferencia clave entre tizones: el TARDIO (Phytophthora infestans) da manchas oscuras, acuosas e irregulares "
 "de bordes difusos, avanza rapido, a veces con pelusa blanca en el reves y lesiones en tallos y nervaduras. "
 "El TEMPRANO (Alternaria) da manchas con anillos concentricos tipo blanco de tiro y halo amarillo, en hojas mas viejas. "
 "Sin anillos concentricos claros no descartes el tardio, que es el urgente. "
 "Si no podes distinguirlos, escribi 'tizon, no se distingue cual' y menciona ambos. ")}

def elegir(c):
    return c if c in CULTIVOS else "papa"

def prompt_foto(c, zona, t, h, ll, v):
    c = elegir(c)
    return (f"Sos fitopatologo especialista en {c} en Argentina ({zona}). Revisa: {CULTIVOS[c]}. "
            f"Clima: {t}C, {h}% HR, {ll}mm, viento {v} km/h. " + REGLAS + DIFERENCIAS.get(c, "") +
            f"Si la planta no es {c} o la foto no alcanza, decilo sin diagnosticar. El clima solo no confirma nada. "
            f"Escribi PLANTA SANA unicamente si es {c} y no hay danos. Responde breve: 1. Cultivo. "
            "2. Diagnostico probable y alternativa. 3. Sintomas visibles. 4. Que revisar y cuando llamar a un agronomo.")

def prompt_lote(c, ubic, lat, lon, sup, t, h, ll, v, pron):
    c = elegir(c)
    return (f"Sos agronomo especialista en {c}. Escribi SOLO 3 o 4 viñetas cortas de que inspeccionar en el lote "
            f"({CULTIVOS[c]}), diciendo donde mirar y que sintoma buscar. NO hables de riesgo, clima, humedad, "
            "temperatura, aplicaciones, productos ni horarios. No saludes. Maximo 70 palabras. " + REGLAS)

def armar_parte_lote(c, ubic, hectareas, lat, lon, viento, lluvia, ia):
    c = elegir(c)
    try:
        sup = f"{float(hectareas):.2f} ha" if float(hectareas or 0) > 0 else "punto en el lote"
    except Exception:
        sup = "punto en el lote"
    if c == "papa":
        from riesgo import alerta_tizon
        a = alerta_tizon(lat, lon)
        if a.startswith("🔴"):
            nivel, why = "ALTO", "el pronostico cumple el criterio de Hutton para tizon tardio"
        elif a.startswith("🟢"):
            nivel, why = "BAJO", "el pronostico de 7 dias no cumple el criterio de Hutton para tizon tardio (no descarta la enfermedad)"
        else:
            nivel, why = "SIN DATO", "no se pudo calcular el pronostico"
    else:
        nivel, why = "SIN DATO", f"todavia no hay regla de riesgo validada para {c}; revisa el lote igual"
    try:
        vv = float(viento)
        if vv > 20:
            vent = f"Viento {vv:g} km/h: NO apto para pulverizar (limite 20)."
        else:
            vent = f"Viento {vv:g} km/h: permite pulverizar (limite 20)."
    except Exception:
        vent = "Sin dato de viento: no decidas aplicaciones con este parte."
    try:
        if float(lluvia) > 0:
            vent += " Esta lloviendo ahora."
    except Exception:
        pass
    vent += " Es solo el viento actual: no hay datos por hora."
    return (f"**1. ZONA Y CULTIVO:** {ubic or 'ubicacion no determinada'}. Cultivo elegido: {c}. Superficie: {sup}.\n\n"
            f"**2. RIESGO CLIMATICO ESTIMADO:** Nivel: {nivel}. Motivo: {why}.\n\n"
            f"**3. QUE INSPECCIONAR:**\n{ia}\n\n**4. VENTANA OPERATIVA:** {vent}")
