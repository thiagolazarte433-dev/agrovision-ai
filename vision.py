import base64, io, requests
from PIL import Image

def obtener_clave():
    with open(".env") as f:
        for line in f:
            if line.startswith("GROQ_API_KEY="):
                return line.strip().split("=", 1)[1].strip('"')
    return ""

def analizar_hoja(ruta_imagen):
    clave = obtener_clave()
    s, p = chr(47), chr(46)
    url = f"https:{s}{s}api{p}groq{p}com{s}openai{s}v1{s}chat{s}completions"
    img = Image.open(ruta_imagen).convert("RGB")
    img.thumbnail((800, 800))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    img_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
    prompt = "Actua como agronomo experto en Argentina. Observa con lupa detalles como telaranas, picaduras, manchas o polvillo. Responde breve en espanol: 1. Cultivo. 2. Diagnostico principal y segunda posibilidad (con % estimado). 3. Sintomas clave observados. 4. Nivel de urgencia y recomendacion preventiva."
    payload = {
        "model": "qwen/qwen3.8-27b",
        "max_tokens": 500, "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}}
        ]}]
    }
    print(f"\n🔍 AgroVision AI - Analizando: {ruta_imagen}...")
    resp = requests.post(url, headers={"Authorization": f"Bearer {clave}"}, json=payload)
    if resp.status_code != 200:
        print(f"❌ Error ({resp.status_code}): {resp.text}")
        return
    print("\n📋 INFORME FITOSANITARIO:\n" + resp.json()["choices"][0]["message"]["content"])

if __name__ == "__main__":
    analizar_hoja("fotos/prueba.jpg")
