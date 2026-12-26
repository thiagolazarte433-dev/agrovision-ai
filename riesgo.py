import requests

def evaluar(horas, temps, hums):
    dias = {}
    for h, t, rh in zip(horas, temps, hums):
        if t is None or rh is None:
            continue
        d = dias.setdefault(h[:10], [t, 0])
        d[0] = min(d[0], t)
        d[1] += rh >= 90
    previo = False
    for fecha, (tmin, humedas) in sorted(dias.items()):
        ok = tmin >= 10 and humedas >= 6
        if ok and previo:
            return fecha
        previo = ok
    return None

def alerta_tizon(lat, lon):
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": lat, "longitude": lon, "timezone": "auto",
            "hourly": "temperature_2m,relative_humidity_2m",
            "past_days": 1, "forecast_days": 7}, timeout=10)
        r.raise_for_status()
        h = r.json()["hourly"]
        fecha = evaluar(h["time"], h["temperature_2m"], h["relative_humidity_2m"])
    except Exception:
        return "⚠️ Tizon tardio: no se pudo calcular el riesgo."
    if fecha:
        return f"🔴 Tizon tardio: condiciones favorables hacia el {fecha[8:]}/{fecha[5:7]}. Revisa el lote y consulta a un agronomo."
    return "🟢 Tizon tardio: el pronostico no cumple el criterio de riesgo. No descarta la enfermedad."
