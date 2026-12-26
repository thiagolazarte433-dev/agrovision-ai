import os, re, json, base64, io, requests
from datetime import datetime, timedelta, timezone
from flask import Flask, request, render_template_string
from PIL import Image, ImageOps
from markupsafe import escape
from expertos import prompt_foto, prompt_lote, armar_parte_lote
from riesgo import alerta_tizon

app = Flask(__name__)

ZONAS = {
    "mdp": ("Mar del Plata / Cinturon Horticola", -38.00, -57.55),
    "balcarce": ("Balcarce (Zona Papera / Mixta)", -37.84, -58.25),
    "tandil": ("Tandil (Agricola / Ganadera)", -37.32, -59.13),
    "pergamino": ("Pergamino (Zona Nucleo)", -33.89, -60.57)
}

def obtener_clave():
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.startswith("GROQ_API_KEY="):
                    return line.strip().split("=", 1)[1].strip('"')
    return os.environ.get("GROQ_API_KEY", "").strip().strip(chr(34)).strip(chr(39))

def leer_env(nombre):
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.startswith(nombre + "="):
                    return line.strip().split("=", 1)[1].strip().strip(chr(34)).strip(chr(39))
    return os.environ.get(nombre, "").strip()

def consultar_clima_y_alertas(lat, lon):
    s, p = chr(47), chr(46)
    url = f"https:{s}{s}api{p}open-meteo{p}com{s}v1{s}forecast"
    params = {
        "latitude": round(lat, 2), "longitude": round(lon, 2),
        "current_weather": "true",
        "current": "relative_humidity_2m,precipitation",
        "daily": "temperature_2m_max,precipitation_probability_max,windspeed_10m_max",
        "forecast_days": 3, "timezone": "auto"
    }
    try:
        r = requests.get(url, params=params, timeout=10).json()
        cw = r["current_weather"]
        t, v = cw["temperature"], cw["windspeed"]
        h, ll = r["current"]["relative_humidity_2m"], r["current"]["precipitation"]
        alertas = []
        if t >= 26:
            alertas.append("🕷️ Temperatura elevada: vigilar acaros/aranuela roja.")
        elif 14 <= t <= 25:
            alertas.append("🌱 Temperatura optima para desarrollo y hongos foliares.")
        if v > 20:
            alertas.append(f"💨 Viento fuerte ({v} km/h): NO apto para pulverizar.")
        else:
            alertas.append(f"✅ Viento calmo ({v} km/h): Ventana apta para aplicaciones.")
        d = r["daily"]
        pron = [f"{d['time'][i][5:]}: Max {d['temperature_2m_max'][i]}°C | Lluvia {d['precipitation_probability_max'][i]}% | Viento {d['windspeed_10m_max'][i]}km/h" for i in range(3)]
        return t, h, ll, v, alertas, pron
    except Exception:
        try:
            w = requests.get(f"https:{s}{s}wttr{p}in{s}{round(lat,2)},{round(lon,2)}?format=j1", timeout=8).json()
            cc = w["current_condition"][0]
            t, h, ll, v = float(cc["temp_C"]), int(cc["humidity"]), float(cc["precipMM"]), float(cc["windspeedKmph"])
            pron = [f"{d['date'][5:]}: Max {d['maxtempC']}°C | Min {d['mintempC']}°C" for d in w["weather"][:3]]
            al = [f"💨 Viento ({v} km/h): {'NO apto para pulverizar' if v > 20 else 'Ventana apta para aplicaciones'}"]
            return t, h, ll, v, al, pron
        except Exception:
            return None, None, None, None, ["⚠️ No se pudo consultar el clima. No decidas aplicaciones con este parte."], []
def formatear_html(texto):
    texto = str(escape(texto))
    texto = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', texto)
    texto = re.sub(r'\*(.*?)\*', r'<i>\1</i>', texto)
    return texto

def guardar_historial(zona, clima, resumen, lat, lon, sano):
    try:
        datos = json.load(open("historial.json")) if os.path.exists("historial.json") else []
        datos.insert(0, {
            "fecha": datetime.now(timezone(timedelta(hours=-3))).strftime("%d/%m %H:%M"),
            "zona": zona, "clima": clima,
            "resumen": resumen[:115] + "...",
            "lat": lat, "lon": lon, "sano": sano
        })
        json.dump(datos[:12], open("historial.json", "w"))
    except Exception:
        pass

def obtener_localidad_real(lat, lon):
    try:
        url = "https://apis.datos.gob.ar/georef/api/ubicacion"
        u = requests.get(url, params={"lat": lat, "lon": lon}, timeout=6).json()["ubicacion"]
        depto, prov = u["departamento"]["nombre"], u["provincia"]["nombre"]
        if not depto or not prov:
            return ""
        tipo = "Partido de" if prov == "Buenos Aires" else "Departamento"
        return f"{tipo} {depto}, {prov}"
    except Exception:
        return ""

def _ia_lote(zona_nombre, lat, lon, hectareas, temp, hum, lluvia, viento, pronostico):
    clave = obtener_clave()
    if not clave:
        return "Error: Falta configurar GROQ_API_KEY."
    s, p = chr(47), chr(46)
    url = f"https:{s}{s}api{p}groq{p}com{s}openai{s}v1{s}chat{s}completions"
    loc_real = obtener_localidad_real(lat, lon)
    ubic_txt = loc_real if loc_real else "NO DETERMINADA (no nombres partido, ciudad ni provincia)"
    sup_txt = f"{hectareas} hectareas delimitadas" if float(hectareas or 0) > 0 else "punto satelital en lote"
    prompt = (
        f"Actua como sistema de monitoreo satelital agricola (estilo Satellites on Fire). "
        f"UBICACION EXACTA VERIFICADA: {ubic_txt} (Coordenadas: {lat}, {lon}). Superficie: {sup_txt}. "
        f"Clima actual: {temp}C, {hum}% HR, {lluvia}mm lluvia, viento {viento} km/h. Pronostico: {pronostico}. "
        "PROHIBIDO inventar otra provincia o ciudad distinta a la UBICACION EXACTA VERIFICADA. "
        "No recibis imagenes satelitales: no afirmes haber observado el lote; son estimaciones por zona y clima. "
        "PROHIBIDO saludar. Maximo 160 palabras en total para que no se corte. Responde directo en 4 secciones breves:\n"
        "1. ZONA Y CULTIVOS PROBABLES: Usa la ubicacion verificada y los cultivos reales de esa zona.\n"
        "2. RIESGO CLIMATICO ESTIMADO: Nivel (BAJO / MEDIO / ALTO) segun el clima. El cultivo es desconocido: no digas que temperatura o humedad son optimas.\n"
        "3. SECTORES A INSPECCIONAR: Plagas o enfermedades prioritarias a revisar.\n"
        "4. VENTANA OPERATIVA: Segun el viento actual y el pronostico diario. NO des horarios ni horas del dia: no tenes datos horarios. No recomiendas productos."
    )
    prompt = prompt_lote(request.form.get("cultivo"), ubic_txt, lat, lon, sup_txt, temp, hum, lluvia, viento, pronostico)
    payload = {"model": "qwen/qwen3.8-27b", "max_tokens": 650, "temperature": 0.1, "messages": [{"role": "user", "content": prompt}]}
    resp = requests.post(url, headers={"Authorization": f"Bearer {clave}"}, json=payload, timeout=40)
    return resp.json()["choices"][0]["message"]["content"] if resp.status_code == 200 else f"Error IA ({resp.status_code}): {resp.text}"

def analizar_lote_satelital(zona_nombre, lat, lon, hectareas, temp, hum, lluvia, viento, pronostico):
    ia = _ia_lote(zona_nombre, lat, lon, hectareas, temp, hum, lluvia, viento, pronostico)
    return armar_parte_lote(request.form.get("cultivo"), obtener_localidad_real(lat, lon), hectareas, lat, lon, viento, lluvia, ia)

def analizar_cultivo(imagen_file, zona_nombre, temp, hum, lluvia, viento):
    clave = obtener_clave()
    if not clave:
        return "Error: Falta configurar GROQ_API_KEY."
    s, p = chr(47), chr(46)
    url = f"https:{s}{s}api{p}groq{p}com{s}openai{s}v1{s}chat{s}completions"
    img = ImageOps.exif_transpose(Image.open(imagen_file)).convert("RGB")
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
    prompt = (
        f"Actua como fitopatologo especializado en papa en Argentina ({zona_nombre}). "
        f"Clima actual: {temp}C, {hum}% HR, {lluvia}mm lluvia, viento {viento} km/h. "
        "Tu prioridad es detectar tizon tardio (Phytophthora infestans), sin descartar tizon temprano, otras plagas o carencias. "
        "Si no es papa o la foto no alcanza, decilo y no fuerces un diagnostico. "
        "El clima solo no confirma una enfermedad. Escribi PLANTA SANA unicamente si es papa, se ve bien y no hay danos; si no, no uses esa frase. "
        "Responde breve, sin saludar: 1. Cultivo. 2. Diagnostico probable y alternativa. "
        "3. Sintomas visibles. 4. Que revisar en el lote y cuando consultar a un agronomo."
    )
    prompt = prompt_foto(request.form.get("cultivo"), zona_nombre, temp, hum, lluvia, viento)
    payload = {
        "model": "qwen/qwen3.8-27b", "max_tokens": 750, "temperature": 0.1,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
        ]}]
    }
    resp = requests.post(url, headers={"Authorization": f"Bearer {clave}"}, json=payload, timeout=45)
    return resp.json()["choices"][0]["message"]["content"] if resp.status_code == 200 else f"Error IA ({resp.status_code}): {resp.text}"
HTML = """
<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AgroVision AI</title>
<link rel="stylesheet" href="{{url_leaf_css}}"/>
<script src="{{url_leaf_js}}"></script>
<style>
  body { font-family: system-ui, sans-serif; background: #0f172a; color: #f8fafc; margin: 0; padding: 16px; }
  .card { max-width: 480px; margin: auto; background: #1e293b; padding: 20px; border-radius: 16px; box-shadow: 0 4px 20px rgba(0,0,0,0.4); }
  h1 { color: #4ade80; margin: 0 0 4px 0; font-size: 24px; }
  p.sub { color: #94a3b8; font-size: 14px; margin-top: 0; }
  label { display: block; margin-top: 14px; font-weight: 600; font-size: 14px; color: #cbd5e1; }
  select, input[type=file], input[type=text] { width: 100%; padding: 11px; margin-top: 6px; border-radius: 10px; border: 1px solid #334155; background: #0f172a; color: #fff; box-sizing: border-box; font-size: 13px; }
  .btn-gps { width: 100%; padding: 10px; margin-top: 8px; background: #1e3a8a; color: #93c5fd; border: 1px solid #3b82f6; border-radius: 10px; font-weight: 600; }
  .btn-main { width: 100%; padding: 14px; margin-top: 16px; background: #22c55e; color: #052e16; font-weight: 700; font-size: 15px; border: none; border-radius: 10px; }
  .btn-sat { width: 100%; padding: 13px; margin-top: 10px; background: #0284c7; color: #fff; font-weight: 700; font-size: 14px; border: none; border-radius: 10px; }
  .btn-wa { display: block; text-align: center; padding: 12px; margin-top: 14px; background: #16a34a; color: #fff; text-decoration: none; font-weight: 700; border-radius: 10px; }
  .clima { background: #0f172a; padding: 12px; border-radius: 10px; margin-top: 16px; border-left: 4px solid #38bdf8; font-size: 14px; }
  .alerta { background: #172554; padding: 10px; border-radius: 8px; margin-top: 8px; border-left: 4px solid #f59e0b; font-size: 13px; }
  .res { background: #0f172a; padding: 14px; border-radius: 10px; margin-top: 12px; border-left: 4px solid #4ade80; line-height: 1.5; white-space: pre-line; font-size: 14px; }
  .res b { color: #86efac; }
  .sec-title { font-size: 15px; color: #94a3b8; margin: 22px 0 10px 0; border-top: 1px solid #334155; padding-top: 14px; }
  #mapa { height: 250px; width: 100%; border-radius: 12px; border: 1px solid #334155; z-index: 1; margin-top: 8px; }
  .item { background: #0f172a; padding: 10px; border-radius: 8px; margin-bottom: 8px; font-size: 12px; color: #cbd5e1; }
.leaflet-control-layers label{color:#0f172a;margin:0}div:has(> #fechaHls){display:none}</style></head><body><div class="card">
  <h1>🌱 AgroVision AI</h1><p class="sub">Monitoreo de cultivos: foto, clima y mapa</p>
  <form method="POST" enctype="multipart/form-data">
    <label>📍 Zona del cultivo:</label>
    <select name="zona" id="zona">{% for k, v in zonas.items() %}<option value="{{k}}" {% if k == zona_sel %}selected{% endif %}>{{v[0]}}</option>{% endfor %}</select>
    <input type="hidden" name="lat" id="lat" value="{{lat_actual}}"><input type="hidden" name="lon" id="lon" value="{{lon_actual}}">
    <button type="button" class="btn-gps" id="btnGps" onclick="usarGPS()">🛰️ Usar mi ubicacion GPS exacta</button>
    <div style="display:flex; gap:6px; margin-top:6px;">
      <input type="text" id="coordManual" placeholder="O escribi lat, lon (ej: -38.0150, -57.7450)" style="margin-top:0;">
      <button type="button" onclick="aplicarManual('coordManual')" style="padding:0 14px; background:#334155; color:#93c5fd; border:1px solid #3b82f6; border-radius:10px; font-weight:600; font-size:12px;">📍 Fijar</button>
    </div>
    <label>📸 Foto de la hoja o planta (no hace falta para estimar riesgo):</label>
    <input type="file" name="foto" accept="image/*" required>
<label>Cultivo:</label><select name="cultivo">{% for k in ["papa","maiz","trigo"] %}<option value="{{k}}" {% if request.form.get("cultivo")==k %}selected{% endif %}>{{k|capitalize}}</option>{% endfor %}</select>
    <button type="submit" class="btn-main">🔍 Analizar foto</button>
  </form>
  {% if clima %}
  <div class="clima">
    <b>⛅ Clima en {{zona_nombre}}:</b><br>{{clima}}
    {% if pronostico %}<div style="margin-top:6px; color:#94a3b8; font-size:12px;"><b>📅 Pronostico 3 dias:</b><br>{{ pronostico | join('<br>') | safe }}</div>{% endif %}
  </div>
  {% for a in alertas %}<div class="alerta">{{a}}</div>{% endfor %}
  <div class="res">{{resultado|safe}}</div>
  <a class="btn-wa" href="{{link_wa}}" target="_blank">📲 Compartir parte + ubicacion por WhatsApp</a>
  {% endif %}
  <h3 class="sec-title">🛰️ Mapa de lotes (imagen satelital)</h3>
  <div style="display:flex; gap:6px;">
    <input type="text" id="busqCoord" placeholder="Ir a coordenadas: -38.0150, -57.7450" style="margin-top:0;">
    <button type="button" onclick="aplicarManual('busqCoord')" style="padding:0 14px; background:#3b82f6; color:#fff; border:none; border-radius:10px; font-weight:600; font-size:12px;">🔎 Ir</button>
  </div>
  <div id="mapa"></div>
  <div style="font-size:12px; color:#94a3b8; margin-top:6px;">🌍 Fecha Sentinel-2: <input type="date" id="fechaHls" style="width:auto; padding:6px; margin-top:0;"> (elegi la capa con el boton de capas del mapa)</div>
  <button type="button" id="btnCirc" onclick="toggleCirculo()" style="width:100%; padding:10px; margin-top:8px; background:#0e7490; color:#cffafe; border:1px solid #22d3ee; border-radius:8px; font-weight:600; font-size:12px;">⭕ Pivote (círculo)</button>
<div style="display:flex; gap:8px; margin-top:8px;">
    <button type="button" id="btnLote" onclick="toggleLote()" style="flex:1; padding:9px; background:#065f46; color:#6ee7b7; border:1px solid #10b981; border-radius:8px; font-weight:600; font-size:12px;">✏️ Delimitar Lote (Hectareas)</button>
    <button type="button" onclick="limpiarLote()" style="padding:9px 12px; background:#334155; color:#cbd5e1; border:none; border-radius:8px; font-size:12px;">🗑️ Borrar</button>
  </div>
  <div id="infoLote" style="font-size:12px; color:#4ade80; font-weight:600; margin-top:6px;"></div>
  <form method="POST">
    <input type="hidden" name="modo_sat" value="1">
    <input type="hidden" name="zona" value="{{zona_sel}}">
    <input type="hidden" name="lat" id="latSat" value="{{lat_actual}}">
    <input type="hidden" name="lon" id="lonSat" value="{{lon_actual}}">
    <input type="hidden" name="hectareas" id="haSat" value="0">
<label>Cultivo:</label><select name="cultivo">{% for k in ["papa","maiz","trigo"] %}<option value="{{k}}" {% if request.form.get("cultivo")==k %}selected{% endif %}>{{k|capitalize}}</option>{% endfor %}</select>
    <button type="submit" class="btn-sat">🛰️ Estimar riesgo por zona y clima</button>
  </form>
  {% if historial %}<h3 class="sec-title">📋 Ultimos registros</h3>{% for h in historial[:5] %}<div class="item"><b>{{h.fecha}} - {{h.zona}}</b><br>{{h.resumen}}</div>{% endfor %}{% endif %}
</div>
<script>
const latIni = {{lat_actual}}, lonIni = {{lon_actual}};
const map = L.map('mapa').setView([latIni, lonIni], 12);

const capaAltaRes = L.tileLayer('{{url_sat}}', { attribution: 'Esri Alta Def' }).addTo(map);
const capaNasaVivo = L.tileLayer('{{url_nasa_vivo}}', { attribution: 'NASA VIIRS HOY', maxNativeZoom: 9, maxZoom: 18 });
const capaNdvi = L.tileLayer('{{url_nasa_ndvi}}', { attribution: 'NASA NDVI Vigor', maxNativeZoom: 9, maxZoom: 18, opacity: 0.45 });

const urlHls = '{{url_hls}}';
function fechaAtras(d){ return new Date(Date.now() - d * 864e5).toISOString().slice(0, 10); }
const capaHls = L.tileLayer(urlHls.replace('{fecha}', fechaAtras(4)), { attribution: 'NASA GIBS - HLS Sentinel-2 (30 m)', maxNativeZoom: 12, maxZoom: 18 });
const inFecha = document.getElementById('fechaHls');
inFecha.value = fechaAtras(4); inFecha.max = fechaAtras(0);
inFecha.addEventListener('change', () => { if(inFecha.value){ capaHls.setUrl(urlHls.replace('{fecha}', inFecha.value)); } });
const ctlCapas = L.control.layers({
  "🛰️ Satelite Alta Def": capaAltaRes,
}, {
  "🌿 Vigor Vegetal (NDVI)": capaNdvi
}, {collapsed: true}).addTo(map);
const shId = '{{sh_id}}';
if(shId){
  const shUrl = 'https://sh.dataspace.copernicus.eu/ogc/wms/' + shId;
  const shTime = fechaAtras(30) + '/' + fechaAtras(0);
  const crearSh = (capa) => L.tileLayer.wms(shUrl, { layers: capa, format: 'image/png', maxcc: 30, time: shTime, priority: 'mostRecent', maxZoom: 18, attribution: 'Copernicus Sentinel-2 (CDSE)' });
  const capaSh = crearSh('{{sh_layer}}');
  ctlCapas.addBaseLayer(capaSh, '🛰️ Sentinel-2 10 m (ultimos 30 dias)');
  const shNdvi = '{{sh_ndvi}}';
  if(shNdvi){ ctlCapas.addBaseLayer(crearSh(shNdvi), '🌿 Vigor 10 m (NDVI Sentinel-2)'); }
  map.removeLayer(capaAltaRes); capaSh.addTo(map);
}

let pinActual = L.marker([latIni, lonIni], {draggable: true}).addTo(map);
const puntos = {{ historial | tojson }};
puntos.forEach(p => {
  if(p.lat && p.lon){
    const color = p.sano ? '#22c55e' : '#ef4444';
    L.circleMarker([p.lat, p.lon], {radius: 8, fillColor: color, color: '#fff', weight: 2, fillOpacity: 0.9}).addTo(map).bindPopup('<b>' + p.fecha + '</b><br>' + p.resumen);
  }
});

function fijarPunto(lt, ln, texto){
  lt = parseFloat(lt).toFixed(6); ln = parseFloat(ln).toFixed(6);
  document.getElementById('lat').value = lt; document.getElementById('lon').value = ln;
  document.getElementById('latSat').value = lt; document.getElementById('lonSat').value = ln;
  document.getElementById('coordManual').value = lt + ', ' + ln; document.getElementById('busqCoord').value = lt + ', ' + ln;
  pinActual.setLatLng([lt, ln]); map.setView([lt, ln], 13);
  document.getElementById('btnGps').innerText = texto || ('📍 Punto fijado ('+parseFloat(lt).toFixed(4)+', '+parseFloat(ln).toFixed(4)+')');
}
pinActual.on('dragend', () => { const c = pinActual.getLatLng(); fijarPunto(c.lat, c.lng); });

function aplicarManual(idInput){
  const val = document.getElementById(idInput).value.split(',');
  if(val.length === 2){ const lt = parseFloat(val[0].trim()), ln = parseFloat(val[1].trim()); if(!isNaN(lt) && !isNaN(ln)) fijarPunto(lt, ln, '📍 Coordenada manual fijada'); }
}

function usarGPS(){
  const b = document.getElementById('btnGps');
  if(!navigator.geolocation){ b.innerText='GPS no disponible'; return; }
  b.innerText='⏳ Calibrando satelites GPS...';
  navigator.geolocation.getCurrentPosition(p=>{ fijarPunto(p.coords.latitude, p.coords.longitude, '✅ GPS exacto (±'+Math.round(p.coords.accuracy)+'m)'); }, ()=>{ b.innerText='⚠️ Activa Ubicacion o escribi las coordenadas'; }, {enableHighAccuracy: true, timeout: 15000, maximumAge: 0});
}

let modoLote = false, vertices = [], poligono = null;
function calcHectareas(pts){
  if(pts.length < 3) return 0; let area = 0, R = 6378137;
  for(let i = 0; i < pts.length; i++){ let p1 = pts[i], p2 = pts[(i + 1) % pts.length]; area += (p2.lng - p1.lng) * Math.PI / 180 * (2 + Math.sin(p1.lat * Math.PI / 180) + Math.sin(p2.lat * Math.PI / 180)); }
  return Math.abs(area * R * R / 2) / 10000;
}
function abrirSentinel(){ const c = pinActual.getLatLng(); window.open('https://browser.dataspace.copernicus.eu/?zoom=14&lat=' + c.lat.toFixed(5) + '&lng=' + c.lng.toFixed(5) + '&datasetId=S2_L2A_CDAS&layerId=1_TRUE_COLOR&date=latest', '_blank'); }
function toggleLote(){ modoLote = !modoLote; if(modoLote && modoCirc) toggleCirculo(); const b = document.getElementById('btnLote'); b.innerText = modoLote ? '✅ Finalizar Lote (toca vertices)' : '✏️ Delimitar Lote (Hectareas)'; b.style.background = modoLote ? '#b45309' : '#065f46'; }
function limpiarLote(){ if(circ){ map.removeLayer(circ); circ = null; } centroC = null; vertices = []; if(poligono){ map.removeLayer(poligono); poligono = null; } document.getElementById('infoLote').innerText = ''; document.getElementById('haSat').value = '0'; }
let modoCirc = false, centroC = null, circ = null;
function toggleCirculo(){
  modoCirc = !modoCirc; centroC = null;
  if(modoCirc){ modoLote = false; const bl = document.getElementById('btnLote'); bl.innerText = '✏️ Delimitar Lote (Hectareas)'; bl.style.background = '#065f46'; }
  const b = document.getElementById('btnCirc');
  b.innerText = modoCirc ? '✅ Toca el centro y despues el borde' : '⭕ Pivote (círculo)';
  b.style.background = modoCirc ? '#b45309' : '#0e7490';
}
map.on('click', e => {
if(modoCirc){
  if(!centroC){
    centroC = e.latlng; if(circ){ map.removeLayer(circ); circ = null; }
    document.getElementById('infoLote').innerText = '📍 Centro marcado: toca el borde del pivote';
  } else {
    const r = centroC.distanceTo(e.latlng);
    if(circ) map.removeLayer(circ);
    circ = L.circle(centroC, {radius: r, color: '#4ade80', fillColor: '#22c55e', fillOpacity: 0.25, weight: 2}).addTo(map);
    const ha = Math.PI * r * r / 10000;
    document.getElementById('haSat').value = ha.toFixed(2);
    document.getElementById('infoLote').innerText = '⭕ Pivote: ' + ha.toFixed(2) + ' ha (radio ' + Math.round(r) + ' m)';
    centroC = null;
  }
  return;
}
  if(modoLote){
    vertices.push(e.latlng); if(poligono) map.removeLayer(poligono);
    poligono = L.polygon(vertices, {color: '#4ade80', fillColor: '#22c55e', fillOpacity: 0.25, weight: 2}).addTo(map);
    const ha = calcHectareas(vertices); document.getElementById('haSat').value = ha.toFixed(2);
    document.getElementById('infoLote').innerText = vertices.length >= 3 ? ('📐 Superficie: ' + ha.toFixed(2) + ' ha (' + vertices.length + ' vertices)') : ('📍 Vertice ' + vertices.length + ' marcado');
  } else { fijarPunto(e.latlng.lat, e.latlng.lng); }
});
const zonas = {{ zonas | tojson }};
document.getElementById('zona').addEventListener('change', e => {
  const z = zonas[e.target.value];
  fijarPunto(z[1], z[2], '📍 ' + z[0]);
  document.querySelector('input[type=hidden][name=zona]').value = e.target.value;
});
document.querySelectorAll('select[name=cultivo]').forEach(s => s.addEventListener('change', () => {
  document.querySelectorAll('select[name=cultivo]').forEach(o => o.value = s.value);
}));
</script></body></html>
"""

@app.route("/", methods=["GET", "POST"])
def home():
    zona_sel = request.form.get("zona", "mdp")
    if zona_sel not in ZONAS:
        zona_sel = "mdp"
    clima = resultado = zona_nombre = link_wa = None
    alertas, pronostico = [], []
    lat_actual, lon_actual = ZONAS[zona_sel][1], ZONAS[zona_sel][2]
    s, p = chr(47), chr(46)
    ayer = (datetime.utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
    url_hls = f"https:{chr(47)}{chr(47)}gibs{chr(46)}earthdata{chr(46)}nasa{chr(46)}gov{chr(47)}wmts{chr(47)}epsg3857{chr(47)}best{chr(47)}HLS_S30_Nadir_BRDF_Adjusted_Reflectance{chr(47)}default{chr(47)}" + "{fecha}" + f"{chr(47)}GoogleMapsCompatible_Level12{chr(47)}" + "{z}/{y}/{x}.png"
    url_leaf_css = f"https:{s}{s}unpkg{p}com{s}leaflet@1{p}9{p}4{s}dist{s}leaflet{p}css"
    url_leaf_js = f"https:{s}{s}unpkg{p}com{s}leaflet@1{p}9{p}4{s}dist{s}leaflet{p}js"
    url_sat = f"https:{s}{s}server{p}arcgisonline{p}com{s}ArcGIS{s}rest{s}services{s}World_Imagery{s}MapServer{s}tile{s}" + "{z}/{y}/{x}"
    url_nasa_vivo = f"https:{s}{s}gibs{p}earthdata{p}nasa{p}gov{s}wmts{s}epsg3857{s}best{s}VIIRS_NOAA20_CorrectedReflectance_TrueColor{s}default{s}{ayer}{s}GoogleMapsCompatible_Level9{s}" + "{z}/{y}/{x}.jpg"
    url_nasa_ndvi = f"https:{s}{s}gibs{p}earthdata{p}nasa{p}gov{s}wmts{s}epsg3857{s}best{s}MODIS_Terra_NDVI_8Day{s}default{s}default{s}GoogleMapsCompatible_Level9{s}" + "{z}/{y}/{x}.png"
    try:
        if request.method == "POST":
            lat_gps, lon_gps = request.form.get("lat"), request.form.get("lon")
            if lat_gps and lon_gps:
                zona_nombre, lat, lon = f"Lote GPS ({lat_gps}, {lon_gps})", float(lat_gps), float(lon_gps)
            else:
                zona_nombre, lat, lon = ZONAS[zona_sel]
            lat_actual, lon_actual = lat, lon
            t, h, ll, v, alertas, pronostico = consultar_clima_y_alertas(lat, lon)
            alertas = alertas + ([alerta_tizon(lat, lon)] if request.form.get("cultivo", "papa") == "papa" else [])
            clima = f"🌡️ {t}°C | 💧 {h}% | 🌧️ {ll}mm | 💨 {v} km/h" if t is not None else "Clima no disponible"
            if t is None:
                t = h = ll = v = "sin dato"
            modo_sat = request.form.get("modo_sat") == "1"
            hectareas = request.form.get("hectareas", "0")
            if modo_sat:
                crudo = analizar_lote_satelital(zona_nombre, lat, lon, hectareas, t, h, ll, v, pronostico)
            elif "foto" in request.files and request.files["foto"].filename:
                crudo = analizar_cultivo(request.files["foto"], zona_nombre, t, h, ll, v)
            else:
                crudo = "Selecciona una foto o usa el boton azul de Escaneo Satelital."
            limpio = crudo.replace("*", "")
            es_sana = ("PLANTA SANA" in limpio.upper()) or (modo_sat and re.search(r"NIVEL\W*(DE RIESGO\W*)?BAJO", limpio.upper()) is not None)
            guardar_historial(zona_nombre, clima, limpio, lat, lon, es_sana)
            resultado = formatear_html(crudo)
            if not es_sana and not modo_sat and re.search(r"tard[ií]o|phytophthora", limpio, re.I):
                resultado = "<b>⚠️ Posible tizon tardio: revisa el lote hoy y consulta a un agronomo. Avanza rapido con humedad.</b>\n\n" + resultado
            url_gmaps = f"https:{s}{s}maps{p}google{p}com{s}?q={lat},{lon}"
            texto_wa = requests.utils.quote(f"🌱 *Parte AgroVision AI*\n📍 {zona_nombre}\n🗺️ Mapa: {url_gmaps}\n{clima}\n\n{limpio}")
            link_wa = f"https:{s}{s}wa.me{s}?text={texto_wa}"
    except Exception as e:
        clima = "Aviso del sistema"
        resultado = f"Ocurrio un detalle al procesar: {str(e)}"
    historial = []
    if os.environ.get("MOSTRAR_HISTORIAL") == "1" and os.path.exists("historial.json"):
        historial = json.load(open("historial.json"))
    return render_template_string(HTML, zonas=ZONAS, zona_sel=zona_sel, lat_actual=lat_actual, lon_actual=lon_actual, clima=clima, pronostico=pronostico, alertas=alertas, zona_nombre=zona_nombre, resultado=resultado, link_wa=link_wa, historial=historial, url_leaf_css=url_leaf_css, url_leaf_js=url_leaf_js, url_sat=url_sat, url_nasa_vivo=url_nasa_vivo, url_nasa_ndvi=url_nasa_ndvi, url_hls=url_hls, sh_id=leer_env("SENTINEL_INSTANCE_ID"), sh_layer=leer_env("SENTINEL_LAYER") or "TRUE_COLOR", sh_ndvi=leer_env("SENTINEL_NDVI"))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
