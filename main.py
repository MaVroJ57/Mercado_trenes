import sqlite3
import requests
import time
import csv
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI()

# 1. Iniciar Base de Datos (Ahora con 2 tablas)
def iniciar_db():
    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            nombre TEXT PRIMARY KEY,
            puntos INTEGER
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS apuestas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            jugador TEXT,
            tren_id TEXT,
            tipo_apuesta TEXT,
            cantidad INTEGER
        )
    """)
    conexion.commit()
    conexion.close()

iniciar_db()

# Base de datos de trenes (Sin espacios en los IDs para evitar errores en la nube)
trenes_db_1 = [
    {"id": "AVE-03142", "operadora": "Renfe", "pool_retraso": 1000, "pool_puntual": 1000},
    {"id": "OUIGO-06451", "operadora": "Ouigo", "pool_retraso": 3500, "pool_puntual": 500},
    {"id": "IRYO-08821", "operadora": "Iryo", "pool_retraso": 200, "pool_puntual": 1800}
]

# Obtención de información a través de la API
def obtener_trenes():
    timestamp = int(time.time()) * 1000
    url = f"https://tiempo-real.largorecorrido.renfe.com/renfe-visor/flotaLD.json?v={timestamp}"

    respuesta = requests.get(url, timeout=10)
    respuesta.raise_for_status()

    datos = respuesta.json()
    

    trenes = []

    for tren in datos["trenes"]:
        trenes.append({
            "id": tren["mat"],                     
            "operadora": "Renfe",
            "pool_retraso": 1000,
            "pool_puntual": 1000,
            "retraso": int(tren["ultRetraso"]),
            "origen": tren["codOrigen"],
            "destino": tren["codDestino"],
            "latitud": tren["latitud"],
            "longitud": tren["longitud"],
            "hora_llegada": tren["horaLlegadaSigEst"]
        })

    return trenes

# Obtención del nombre de la estación a partir del código
ESTACIONES = {}

with open("estaciones.csv", encoding="cp1252") as f:
    reader = csv.DictReader(f, delimiter=";")
    for fila in reader:
        ESTACIONES[str(fila["CODIGO"])] = fila["DESCRIPCION"]


# --- RUTA 1: PANTALLA PRINCIPAL ---
@app.get("/", response_class=HTMLResponse)
def leer_inicio(request: Request):
    nombre_usuario = request.cookies.get("usuario_trenes")
    trenes_db = obtener_trenes()
    if not nombre_usuario:
        return """
        <!DOCTYPE html>
        <html lang="es">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Entrar - Mercado de Trenes</title>
        </head>
        <body style="background-color: #111827; color: white; font-family: Arial, sans-serif; text-align: center; padding-top: 15%;">
            <h1 style="font-size: 2.5rem; margin-bottom: 1rem; margin-top: 0;">🚂 Mercado de Retrasos</h1>
            <p style="color: #9ca3af; margin-bottom: 2rem;">Introduce tu nombre para recibir tus 5.000 Puntos AVE:</p>
            <form action="/login" method="get">
                <input type="text" name="nombre" placeholder="Ej: PasajeroCabreado" required 
                       style="padding: 12px; border-radius: 8px; border: none; font-size: 1.1rem; outline: none;">
                <button type="submit" 
                        style="padding: 12px 24px; background-color: #fbbf24; border: none; border-radius: 8px; font-weight: bold; font-size: 1.1rem; cursor: pointer; margin-left: 10px;">
                    Entrar a jugar
                </button>
            </form>
        </body>
        </html>
        """

    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    cursor.execute("SELECT puntos FROM usuarios WHERE nombre = ?", (nombre_usuario,))
    resultado = cursor.fetchone()
    conexion.close()
    
    puntos_actuales = resultado[0] if resultado else 0

    tarjetas_html = ""
    oraculo_html = "" 
    
    for tren in trenes_db:
        total_pool = tren["pool_retraso"] + tren["pool_puntual"]
        precio_retraso = tren["pool_retraso"] / total_pool
        precio_puntual = tren["pool_puntual"] / total_pool

        origen = ESTACIONES.get(
            str(tren["origen"]),
            str(tren["origen"])
        )

        destino = ESTACIONES.get(
            str(tren["destino"]),
            str(tren["destino"])
        )
        
        prob_retraso = round(precio_retraso * 100, 1)
        cuota_retraso = round(1 / precio_retraso, 2)
        cuota_puntual = round(1 / precio_puntual, 2)
        
        # Reemplazamos el guion por un espacio solo visualmente para que se vea bonito
        nombre_bonito = f"Tren {tren['id']} "

        
        tarjeta = """
        <div class="tarjeta">
            <div class="cabecera">
                <span>""" + nombre_bonito + """ <span style="color:#9ca3af; font-size:0.9rem;">(""" + tren['operadora'] + """)</span></span>
                <span class="prob">""" + str(prob_retraso) + """% prob. retraso</span>
            </div>
            <div style="color:#9ca3af; font-size:0.9rem;">
                """ + origen + """ → """ + destino + """
            </div>
            <div class="botones">
                <form action="/apostar" method="get" style="flex:1;">
                    <input type="hidden" name="tren_id" value=\"""" + tren['id'] + """\">
                    <input type="hidden" name="tipo" value="puntual">
                    <button type="submit" class="btn btn-puntual">
                        Puntual <span class="cuota">Paga x""" + str(cuota_puntual) + """</span>
                    </button>
                </form>
                <form action="/apostar" method="get" style="flex:1;">
                    <input type="hidden" name="tren_id" value=\"""" + tren['id'] + """\">
                    <input type="hidden" name="tipo" value="retraso">
                    <button type="submit" class="btn btn-retraso">
                        Retraso (+15m) <span class="cuota">Paga x""" + str(cuota_retraso) + """</span>
                    </button>
                </form>
                <a href="https://www.google.com/maps?q=""" + str(tren["latitud"]) + "," + str(tren["longitud"]) + """" target="_blank">
                    📍 Ver ubicación
                </a>
            </div>
        </div>
        """
        tarjetas_html += tarjeta
        
        oraculo_html += """
        <div style="margin-bottom: 0.8rem; display: flex; gap: 0.5rem; align-items: center; background-color: #374151; padding: 10px; border-radius: 8px;">
            <span style="color: white; width: 140px; font-weight: bold;">""" + nombre_bonito + """</span>
            <a href="/oraculo/""" + tren['id'] + """/puntual" style="background-color: #16a34a; padding: 6px 12px; border-radius: 6px; color: white; text-decoration: none; font-size: 0.85rem;">Llegó Puntual</a>
            <a href="/oraculo/""" + tren['id'] + """/retraso" style="background-color: #dc2626; padding: 6px 12px; border-radius: 6px; color: white; text-decoration: none; font-size: 0.85rem;">Se Retrasó</a>
        </div>
        """

    html_contenido = """
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Mercado de Trenes</title>
        <style>
            body { background-color: #111827; color: white; font-family: Arial, sans-serif; padding: 2rem; margin: 0; }
            .contenedor { max-width: 600px; margin: 0 auto; }
            .marcador { display: flex; justify-content: space-between; align-items: center; background-color: #1f2937; padding: 1rem 1.5rem; border-radius: 12px; margin-bottom: 1rem; border: 1px solid #374151; }
            .saldo { font-size: 1.3rem; font-weight: bold; color: #fbbf24; }
            h1 { font-size: 2.2rem; margin-bottom: 0.5rem; margin-top: 0; }
            p.subtitulo { color: #9ca3af; margin-bottom: 2rem; margin-top: 0; font-size: 1.1rem; }
            .tarjeta { background-color: #1f2937; padding: 1.5rem; border-radius: 12px; border: 1px solid #374151; margin-bottom: 1.5rem; box-shadow: 0 4px 6px rgba(0,0,0,0.3); }
            .cabecera { display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; font-weight: bold; font-size: 1.3rem; }
            .prob { color: #f87171; background-color: rgba(127, 29, 29, 0.4); padding: 5px 12px; border-radius: 20px; font-size: 0.9rem; }
            .botones { display: flex; gap: 1rem; }
            .btn { width: 100%; padding: 1rem; border-radius: 8px; border: none; cursor: pointer; font-weight: bold; color: white; font-size: 1.1rem; transition: 0.2s; }
            .btn:hover { filter: brightness(1.2); transform: translateY(-2px); }
            .btn:active { transform: translateY(0); }
            .btn-puntual { background-color: #16a34a; }
            .btn-retraso { background-color: #dc2626; }
            .cuota { display: block; font-size: 0.85rem; font-weight: normal; margin-top: 5px; opacity: 0.9; }
            .panel-admin { margin-top: 4rem; padding-top: 2rem; border-top: 2px dashed #4b5563; }
        </style>
    </head>
    <body>
        <div class="contenedor">
            <div class="marcador">
                <div>
                    <span style="color: #9ca3af;">Jugador:</span> 
                    <strong>@""" + nombre_usuario + """</strong>
                </div>
                <div class="saldo">
                    💰 """ + str(puntos_actuales) + """ Pts
                </div>
            </div>
            
            <div style="text-align: center; margin-bottom: 2rem;">
                <a href="/jugadores" style="background-color: #3b82f6; padding: 8px 16px; border-radius: 8px; color: white; text-decoration: none; font-weight: bold; display: inline-block;">Ver Ranking 🏆</a>
            </div>

            <h1>🚂 Mercado de Retrasos</h1>
            <p class="subtitulo">Apuesta 100 puntos por clic. ¿Llegarán a tiempo?</p>
            """ + tarjetas_html + """
            
            <div class="panel-admin">
                <h2 style="color: #9ca3af; font-size: 1.2rem; margin-bottom: 1rem; margin-top: 0;">⚡ Panel de Resolución (Oráculo)</h2>
                <p style="color: #6b7280; font-size: 0.9rem; margin-bottom: 1rem;">Al pulsar, se reparten los premios a los que acertaron y se reinicia el tren.</p>
                """ + oraculo_html + """
            </div>
        </div>
    </body>
    </html>
    """
    return html_contenido

# --- RUTA 2: SISTEMA DE LOGIN ---
@app.get("/login")
def hacer_login(nombre: str):
    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    cursor.execute("INSERT OR IGNORE INTO usuarios (nombre, puntos) VALUES (?, ?)", (nombre, 5000))
    conexion.commit()
    conexion.close()
    
    respuesta = RedirectResponse(url="/", status_code=303)
    respuesta.set_cookie(key="usuario_trenes", value=nombre)
    return respuesta

# --- RUTA 3: PROCESAR APUESTAS ---
@app.get("/apostar")
def procesar_apuesta(request: Request, tren_id: str, tipo: str):
    nombre_usuario = request.cookies.get("usuario_trenes")
    if not nombre_usuario:
        return RedirectResponse(url="/", status_code=303)
        
    coste_apuesta = 100
    trenes_db = obtener_trenes()
    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    cursor.execute("SELECT puntos FROM usuarios WHERE nombre = ?", (nombre_usuario,))
    resultado = cursor.fetchone()
    
    if resultado:
        puntos_actuales = resultado[0]
        if puntos_actuales >= coste_apuesta:
            cursor.execute("UPDATE usuarios SET puntos = puntos - ? WHERE nombre = ?", (coste_apuesta, nombre_usuario))
            cursor.execute("INSERT INTO apuestas (jugador, tren_id, tipo_apuesta, cantidad) VALUES (?, ?, ?, ?)", 
                           (nombre_usuario, tren_id, tipo, coste_apuesta))
            conexion.commit()
            
            for tren in trenes_db:
                if tren["id"] == tren_id:
                    if tipo == "retraso":
                        tren["pool_retraso"] += coste_apuesta
                    elif tipo == "puntual":
                        tren["pool_puntual"] += coste_apuesta
                    break
                
    conexion.close()
    return RedirectResponse(url="/", status_code=303)

# --- RUTA 4: EL ORÁCULO ---
@app.get("/oraculo/{tren_id}/{resultado_real}")
def resolver_mercado(tren_id: str, resultado_real: str):
    cuota_final = 1.0
    for tren in trenes_db:
        if tren["id"] == tren_id:
            total_pool = tren["pool_retraso"] + tren["pool_puntual"]
            if resultado_real == "retraso":
                precio = tren["pool_retraso"] / total_pool
            else:
                precio = tren["pool_puntual"] / total_pool
            cuota_final = round(1 / precio, 2)
            break
            
    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    
    cursor.execute("SELECT jugador, cantidad FROM apuestas WHERE tren_id = ? AND tipo_apuesta = ?", (tren_id, resultado_real))
    ganadores = cursor.fetchall()
    
    for ganador in ganadores:
        nombre_jugador = ganador[0]
        cantidad_apostada = ganador[1]
        premio = int(cantidad_apostada * cuota_final)
        cursor.execute("UPDATE usuarios SET puntos = puntos + ? WHERE nombre = ?", (premio, nombre_jugador))
        
    cursor.execute("DELETE FROM apuestas WHERE tren_id = ?", (tren_id,))
    conexion.commit()
    conexion.close()
    
    for tren in trenes_db:
        if tren["id"] == tren_id:
            tren["pool_retraso"] = 1000
            tren["pool_puntual"] = 1000
            break

    return RedirectResponse(url="/", status_code=303)

# --- RUTA 5: RANKING DE JUGADORES ---
@app.get("/jugadores", response_class=HTMLResponse)
def ver_jugadores():
    conexion = sqlite3.connect("mercado.db")
    cursor = conexion.cursor()
    cursor.execute("SELECT nombre, puntos FROM usuarios ORDER BY puntos DESC")
    jugadores = cursor.fetchall()
    conexion.close()

    lista_html = ""
    for jugador in jugadores:
        lista_html += "<tr><td style='padding: 12px; border-bottom: 1px solid #374151;'>👤 <strong>" + jugador[0] + "</strong></td><td style='padding: 12px; border-bottom: 1px solid #374151; color: #fbbf24; text-align: right;'>💰 " + str(jugador[1]) + " Pts</td></tr>"

    html_contenido = """
    <!DOCTYPE html>
    <html lang="es">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Ranking - Mercado de Trenes</title>
    </head>
    <body style="background-color: #111827; color: white; font-family: Arial, sans-serif; padding: 2rem; margin: 0;">
        <div style="max-width: 500px; margin: 0 auto; background-color: #1f2937; padding: 2rem; border-radius: 12px; border: 1px solid #374151;">
            <h1 style="font-size: 2rem; margin-bottom: 1.5rem; color: #fbbf24; text-align: center; margin-top: 0;">🏆 Ranking</h1>
            <table style="width: 100%; border-collapse: collapse; font-size: 1.1rem; margin-bottom: 2rem;">
                """ + lista_html + """
            </table>
            <div style="text-align: center;">
                <a href="/" style="background-color: #4b5563; padding: 10px 20px; border-radius: 8px; color: white; text-decoration: none; font-weight: bold;">⬅ Volver al mercado</a>
            </div>
        </div>
    </body>
    </html>
    """
    return html_contenido
