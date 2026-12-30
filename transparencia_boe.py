import streamlit as st
import urllib.parse
import re
import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageFont
from curl_cffi import requests as curl_requests
from bs4 import BeautifulSoup

# Diccionario de emojis para la WEB (la imagen usa texto plano por Arial)
EMOJI = {"green": "🟢", "orange": "🟡", "red": "🔴"}

# ============================================================
# 1. BÚSQUEDA MULTI-MOTOR (DuckDuckGo HTML + Bing de respaldo)
#    El BOE carga resultados con JavaScript, así que usamos
#    buscadores que devuelven HTML puro.
# ============================================================
def es_documento_boe(url):
    """Solo páginas de documentos concretos, no menús/portales."""
    patrones = [r'/diario_boe/', r'/eli/', r'act\.php', r'/buscar/act', r'/BOE-[AB]-']
    return any(re.search(p, url) for p in patrones)

def extraer_url_real(motor, href):
    if motor == "duckduckgo":
        if 'uddg=' in href:
            try:
                return urllib.parse.unquote(href.split('uddg=')[1].split('&')[0])
            except:
                return None
        if href.startswith('http') and 'boe.es' in href:
            return href
        return None
    elif motor == "bing":
        if href.startswith('http') and 'boe.es' in href:
            return href
        return None

def buscar_en_boe(texto_busqueda, max_resultados=8):
    query = f"site:boe.es {texto_busqueda}"
    motores = [
        ("duckduckgo", f"https://html.duckduckgo.com/html/?q={urllib.parse.quote(query)}"),
        ("bing", f"https://www.bing.com/search?q={urllib.parse.quote(query)}&count={max_resultados}"),
    ]
    for nombre, url in motores:
        try:
            response = curl_requests.get(url, impersonate="chrome", timeout=20)
            print(f"[{nombre}] HTTP {response.status_code} | {len(response.text)} chars")
            if response.status_code != 200:
                continue
            soup = BeautifulSoup(response.text, 'html.parser')
            resultados, vistos = [], set()
            for a in soup.find_all('a', href=True):
                url_real = extraer_url_real(nombre, a['href'])
                if url_real and 'boe.es' in url_real and es_documento_boe(url_real):
                    if url_real not in vistos:
                        vistos.add(url_real)
                        titulo = a.get_text(strip=True) or url_real
                        resultados.append({'titulo': titulo[:100], 'enlace': url_real, 'fecha': ''})
                if len(resultados) >= max_resultados:
                    break
            if resultados:
                print(f"✅ [{nombre}] {len(resultados)} documentos del BOE")
                return resultados
            else:
                print(f"⚠️ [{nombre}] 0 documentos (probando siguiente motor)")
        except Exception as e:
            print(f"[{nombre}] error: {e}")
    return []

# ============================================================
# 2. DESCARGA Y ANÁLISIS DE TEXTO
# ============================================================
def descargar_contenido_boe(url):
    try:
        response = curl_requests.get(url, impersonate="chrome", timeout=20)
        if response.status_code != 200:
            return ""
        soup = BeautifulSoup(response.text, 'html.parser')
        return soup.get_text(separator=' ', strip=True)
    except:
        return ""

def analizar_contenido(texto):
    h = {'multas': [], 'sanciones': 0, 'infracciones': 0, 'subvenciones': 0, 'licitaciones': 0, 'impagos': 0}
    t = texto.lower()

    # Multas con cantidad en euros
    for m in re.findall(r'multa\s+(?:de\s+)?([\d\.,]+)\s*(?:euros|€)', t):
        try:
            h['multas'].append(float(m.replace('.', '').replace(',', '.')))
        except:
            pass

    # SANCIONES: corregido para NO contar "sancionar el contrato" (= aprobar)
    brutas = re.findall(r'sanci[oó]n|sancionad[oa]', t)
    falsos = re.findall(r'sancion\w*\s+(?:el|los|un|presente)\s+(?:contrato|convenio)', t)
    h['sanciones'] = max(0, len(brutas) - len(falsos))

    h['infracciones'] = len(re.findall(r'infracci[oó]n|infractor', t))
    h['subvenciones'] = len(re.findall(r'subvenci[oó]n|ayuda\s+p[uú]blica', t))
    h['licitaciones'] = len(re.findall(r'licitaci[oó]n|adjudicaci[oó]n|contrato\s+p[uú]blico', t))
    h['impagos'] = len(re.findall(r'impago|morosidad|deuda\s+p[eé]ndiente', t))
    return h

# ============================================================
# 3. SCORE Y ESTADO
# ============================================================
def calcular_score(h):
    score = 100
    total = sum(h['multas'])
    if total > 100000: score -= 40
    elif total > 50000: score -= 30
    elif total > 10000: score -= 20
    elif total > 0: score -= 10
    if h['sanciones'] > 5: score -= 30
    elif h['sanciones'] > 2: score -= 20
    elif h['sanciones'] > 0: score -= 10
    if h['infracciones'] > 3: score -= 20
    elif h['infracciones'] > 0: score -= 10
    if h['impagos'] > 0: score -= 15
    return max(0, min(100, score))

def obtener_estado(score):
    """Devuelve (nombre_limpio, color). El nombre va SIN emoji para la imagen."""
    if score >= 80: return "TRANSPARENTE", "green"
    elif score >= 50: return "REVISAR", "orange"
    else: return "ALERTA", "red"

# ============================================================
# 4. GENERACIÓN DE LA TARJETA (imagen PNG)
# ============================================================
def generar_tarjeta_imagen(empresa, score, estado_nombre, h, fecha):
    img = Image.new('RGB', (800, 600), 'white')
    d = ImageDraw.Draw(img)
    try:
        fg = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 40)
        fm = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 28)
        fp = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 20)
    except:
        fg = fm = fp = ImageFont.load_default()

    d.text((50, 30), "Scorecard de Transparencia", fill='black', font=fg)
    d.text((50, 100), f"Empresa: {empresa}", fill='black', font=fm)
    d.text((50, 150), f"Fecha: {fecha}", fill='gray', font=fp)
    color = 'green' if score >= 80 else ('orange' if score >= 50 else 'red')
    d.text((50, 220), f"Score: {score}/100", fill=color, font=fg)
    d.text((50, 290), f"Estado: {estado_nombre}", fill='black', font=fm)

    y = 370
    d.text((50, y), "Detalles:", fill='black', font=fm); y += 40
    if h['multas']: d.text((70, y), f"• Multas: {len(h['multas'])} (Total: {sum(h['multas']):.2f}€)", fill='black', font=fp); y += 30
    if h['sanciones'] > 0: d.text((70, y), f"• Sanciones: {h['sanciones']}", fill='black', font=fp); y += 30
    if h['infracciones'] > 0: d.text((70, y), f"• Infracciones: {h['infracciones']}", fill='black', font=fp); y += 30
    if h['subvenciones'] > 0: d.text((70, y), f"• Subvenciones: {h['subvenciones']}", fill='black', font=fp); y += 30
    if h['licitaciones'] > 0: d.text((70, y), f"• Licitaciones: {h['licitaciones']}", fill='black', font=fp); y += 30
    if h['impagos'] > 0: d.text((70, y), f"• Impagos: {h['impagos']}", fill='black', font=fp); y += 30
    if y == 410: d.text((70, y), "• Sin incidencias relevantes", fill='green', font=fp)
    d.text((50, 550), "Fuente: BOE", fill='gray', font=fp)

    nombre = f"scorecard_{empresa.replace(' ', '_').replace(',', '')}.png"
    img.save(nombre)
    return nombre

# ============================================================
# 5. FUNCIÓN PRINCIPAL + WEB STREAMLIT
# ============================================================
def analizar_empresa(empresa):
    resultados = buscar_en_boe(empresa, max_resultados=8)
    if not resultados:
        return None
    h_tot = {'multas': [], 'sanciones': 0, 'infracciones': 0, 'subvenciones': 0, 'licitaciones': 0, 'impagos': 0}
    for res in resultados:
        contenido = descargar_contenido_boe(res['enlace'])
        if contenido:
            h = analizar_contenido(contenido)
            h_tot['multas'].extend(h['multas'])
            for k in ['sanciones', 'infracciones', 'subvenciones', 'licitaciones', 'impagos']:
                h_tot[k] += h[k]
        time.sleep(1)

    score = calcular_score(h_tot)
    estado_nombre, color = obtener_estado(score)
    estado_web = EMOJI[color] + " " + estado_nombre   # con emoji para la web
    fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
    imagen = generar_tarjeta_imagen(empresa, score, estado_nombre, h_tot, fecha)  # sin emoji en la imagen
    return {'empresa': empresa, 'score': score, 'estado': estado_web, 'hallazgos': h_tot, 'imagen': imagen, 'fecha': fecha}

def main_streamlit():
    st.set_page_config(page_title="Scorecard Transparencia BOE", page_icon="🔍", layout="wide")
    st.title("🔍 Scorecard de Transparencia del BOE")
    st.markdown("Analiza la transparencia de cualquier empresa usando datos públicos del BOE.")
    st.markdown("---")
    empresa = st.text_input("Introduce el nombre de la empresa:", placeholder="Ej: REPSOL, IBERDROLA...")
    if st.button("🔍 Analizar Empresa", type="primary"):
        if not empresa:
            st.warning("Introduce un nombre."); return
        with st.spinner(f"Rastreando el BOE para {empresa}... (30-60 seg)"):
            r = analizar_empresa(empresa)
        if r:
            st.success(f"✅ Análisis completado para {r['empresa']}")
            c1, c2, c3 = st.columns(3)
            c1.metric("Score", f"{r['score']}/100")
            c2.metric("Estado", r['estado'])
            c3.metric("Fecha", r['fecha'])
            st.markdown("---")
            st.subheader("📊 Detalles")
            h = r['hallazgos']
            if h['multas']: st.write(f"**Multas:** {len(h['multas'])} (Total: {sum(h['multas']):.2f}€)")
            if h['sanciones'] > 0: st.write(f"**Sanciones:** {h['sanciones']}")
            if h['infracciones'] > 0: st.write(f"**Infracciones:** {h['infracciones']}")
            if h['subvenciones'] > 0: st.write(f"**Subvenciones:** {h['subvenciones']}")
            if h['licitaciones'] > 0: st.write(f"**Licitaciones:** {h['licitaciones']}")
            if h['impagos'] > 0: st.write(f"**Impagos:** {h['impagos']}")
            if not any([h['multas'], h['sanciones'], h['infracciones'], h['subvenciones'], h['licitaciones'], h['impagos']]):
                st.success("✅ No se encontraron incidencias relevantes.")
            st.markdown("---")
            st.subheader("🎨 Tarjeta Generada")
            st.image(r['imagen'], caption=f"Scorecard de {r['empresa']}")
            with open(r['imagen'], "rb") as f:
                st.download_button("📥 Descargar Imagen", data=f, file_name=r['imagen'], mime="image/png")
        else:
            st.error(f"❌ No se encontraron datos de '{empresa}'. Revisa la consola negra para el diagnóstico.")

if __name__ == "__main__":
    main_streamlit()