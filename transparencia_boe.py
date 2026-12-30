import streamlit as st
import urllib.parse
import re
from curl_cffi import requests as curl_requests
from bs4 import BeautifulSoup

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
# 2. WEB: solo enlaces, sin puntuaciones ni recuentos
# ============================================================
def main_streamlit():
    st.set_page_config(page_title="Buscador en el BOE", page_icon="🔍")
    st.title("🔍 Menciones de empresas en el BOE")
    st.caption("Resultados de un buscador externo; pueden faltar documentos o no referirse a la empresa. "
               "Una mención no implica sanción ni irregularidad.")
    empresa = st.text_input("Nombre de la empresa:", placeholder="Ej: REPSOL")
    if st.button("Buscar", type="primary") and empresa:
        resultados = buscar_en_boe(empresa)
        if not resultados:
            st.error("No se han podido obtener resultados. Inténtalo más tarde.")
        for r in resultados:
            st.markdown(f"- [{r['titulo']}]({r['enlace']})")

if __name__ == "__main__":
    main_streamlit()
