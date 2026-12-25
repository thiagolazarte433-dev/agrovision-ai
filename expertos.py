CULTIVOS = {
 "papa": "tizon tardio (Phytophthora infestans), tizon temprano, pulgones y carencias",
 "maiz": "chicharrita (Dalbulus maidis) y achaparramiento, cogollero, roya y tizon foliar",
 "trigo": "roya amarilla, roya de la hoja, mancha amarilla, fusariosis y pulgones",
}
REGLAS = ("No inventes datos. Viento: apto para pulverizar hasta 20 km/h. No des horarios ni productos. "
          "No llames alta ni baja a la humedad si esta entre 40 y 70%. ")

def elegir(c):
    return c if c in CULTIVOS else "papa"

def prompt_foto(c, zona, t, h, ll, v):
    c = elegir(c)
    return (f"Sos fitopatologo especialista en {c} en Argentina ({zona}). Revisa: {CULTIVOS[c]}. "
            f"Clima: {t}C, {h}% HR, {ll}mm, viento {v} km/h. " + REGLAS +
            f"Si la planta no es {c} o la foto no alcanza, decilo sin diagnosticar. El clima solo no confirma nada. "
            f"Escribi PLANTA SANA unicamente si es {c} y no hay danos. Responde breve: 1. Cultivo. "
            "2. Diagnostico probable y alternativa. 3. Sintomas visibles. 4. Que revisar y cuando llamar a un agronomo.")

def prompt_lote(c, ubic, lat, lon, sup, t, h, ll, v, pron):
    c = elegir(c)
    return (f"Sos agronomo especialista en {c}. Ubicacion: {ubic} ({lat}, {lon}). Superficie: {sup}. "
            f"El usuario indico que el cultivo es {c}. Clima: {t}C, {h}% HR, {ll}mm, viento {v} km/h. Pronostico: {pron}. "
            + REGLAS + "No ves imagenes del lote. Maximo 150 palabras, sin saludar: 1. Zona y cultivo. "
            "2. Riesgo climatico estimado: Nivel BAJO, MEDIO o ALTO y por que. "
            f"3. Que inspeccionar ({CULTIVOS[c]}). 4. Ventana operativa segun viento y lluvia.")
