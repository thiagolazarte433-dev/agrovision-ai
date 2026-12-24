import requests

def analizar_riesgo_climatico(lat, lon, zona="Campo Piloto"):
    base = "https:" + chr(47)*2 + "api" + chr(46) + "open-meteo" + chr(46) + "com" + chr(47) + "v1" + chr(47) + "forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation"
    }
    
    print(f"\n🌱 AgroVision AI - Consultando clima en {zona}...")
    respuesta = requests.get(base, params=params).json()
    datos = respuesta["current"]
    
    temp = datos["temperature_2m"]
    hum = datos["relative_humidity_2m"]
    lluvia = datos["precipitation"]
    
    print(f"🌡️ Temperatura: {temp}°C | 💧 Humedad: {hum}% | 🌧️ Lluvia: {lluvia} mm")
    
    if hum >= 80 and 15 <= temp <= 28:
        print("⚠️ ALERTA ALTA: Condiciones ideales para hongos (ej. roya o tizón).")
    elif hum >= 65:
        print("🟡 PRECAUCIÓN: Humedad moderada, vigilar evolución del cultivo.")
    else:
        print("✅ RIESGO BAJO: Condiciones estables para el cultivo.")

if __name__ == "__main__":
    # Coordenadas de ejemplo: zona agrícola cerca de Mar del Plata
    analizar_riesgo_climatico(-38.00, -57.55, "Sudeste Bonaerense")
