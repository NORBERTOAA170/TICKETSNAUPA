import datetime as dt
import io
import os
import re
import urllib.parse
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont
import streamlit as st

try:
    from supabase import create_client
    SUPABASE_DISPONIBLE = True
except ImportError:
    SUPABASE_DISPONIBLE = False

try:
    from fpdf import FPDF
    FPDF_DISPONIBLE = True
except ImportError:
    FPDF_DISPONIBLE = False


st.set_page_config(
    page_title="Notas de Planta - GAS NAUPA",
    layout="wide",
)

CONTRASENA_NAUPAGAS = "NAUPAGAS"
TABLA_FOLIOS_TICKETS = "folios_tickets_naupagas"
TABLA_TICKETS_PLANTA = "tickets_planta_naupagas"

SUPABASE_URL = "https://unjvdwolxsxsakvbroxt.supabase.co"
SUPABASE_KEY = "sb_publishable_bzvU-oe_TEAhzb3ewbhkHA_xrtAyI5G"

DATOS_GAS_NAUPA = {
    "empresa": "GAS NAUPA",
    "direccion": "CARRET. FEDERAL MEXICO-VERACRUZ KM 92.8 PEROTE VER.",
    "permiso": "LP/20474/DIST/PLA/2017",
    "rfc": "NGA1608221S4",
    "telefono_pedidos": "282 103 35 34",
    "lema": "SERVICIO LAS 24 HORAS",
}


@st.cache_resource
def init_supabase():
    if SUPABASE_DISPONIBLE and SUPABASE_URL and SUPABASE_KEY:
        try:
            return create_client(SUPABASE_URL, SUPABASE_KEY)
        except Exception:
            return None
    return None


supabase = init_supabase()


def obtener_ruta_logo_naupagas():
    try:
        base_dir = os.path.dirname(os.path.abspath(__file__))
    except Exception:
        base_dir = ""

    carpetas = [base_dir, os.getcwd()]
    nombres = [
        "LOGO NAUPAGAS",
        "logo_naupagas",
        "Logo Naupagas",
        "logo naupagas",
        "NAUPAGAS",
        "logo",
    ]
    extensiones = [".png", ".jpg", ".jpeg", ".webp"]

    for carpeta in carpetas:
        if not carpeta or not os.path.isdir(carpeta):
            continue
        for nombre in nombres:
            for ext in extensiones:
                ruta = os.path.join(carpeta, f"{nombre}{ext}")
                if os.path.exists(ruta):
                    return ruta
        try:
            for archivo in os.listdir(carpeta):
                base, ext = os.path.splitext(archivo)
                if "naupa" in base.lower() and ext.lower() in extensiones:
                    return os.path.join(carpeta, archivo)
        except Exception:
            pass
    return None


RUTA_LOGO = obtener_ruta_logo_naupagas()

if "auth_naupagas_tickets" not in st.session_state:
    st.session_state.auth_naupagas_tickets = False
if "tickets_locales_naupagas" not in st.session_state:
    st.session_state.tickets_locales_naupagas = []
if "folio_local_ticket_naupagas" not in st.session_state:
    st.session_state.folio_local_ticket_naupagas = 0
if "ultimo_ticket_naupagas" not in st.session_state:
    st.session_state.ultimo_ticket_naupagas = None


def safe_str(valor):
    if valor is None:
        return ""
    texto = str(valor).replace("–", "-").replace("—", "-")
    return texto.encode("latin-1", "replace").decode("latin-1")


def formatear_telefono_mx(telefono_raw):
    digitos = re.sub(r"\D", "", str(telefono_raw or ""))
    if not digitos:
        return ""
    if digitos.startswith("52") and len(digitos) == 12:
        return digitos
    if len(digitos) == 10:
        return f"52{digitos}"
    return digitos


def construir_enlace_whatsapp(ticket):
    tel_mx = formatear_telefono_mx(ticket.get("telefono_cliente", ""))
    if not tel_mx:
        return None

    litros = float(ticket.get("litros") or 0.0)
    precio_litro = float(ticket.get("precio_litro") or 0.0)
    total = float(ticket.get("total") or (litros * precio_litro))
    folio = ticket.get("folio", "")
    fecha_hora = ticket.get("fecha_hora", "")
    cliente = ticket.get("cliente_o_unidad", "") or "Venta en Planta"
    forma_pago = ticket.get("forma_pago", "") or "Efectivo"
    despachador = (ticket.get("despachador") or "").strip()
    obs = (ticket.get("observaciones") or "").strip()

    lineas = [
        "*GAS NAUPA - NOTA DE CARGA EN PLANTA*",
        "----------------------------------------",
        f"*Folio:* {folio}",
        f"*Fecha/Hora:* {fecha_hora}",
        f"*Cliente/Ref.:* {cliente}",
        "",
        "*DETALLE DE CARGA*",
        f"*Litros cargados:* {litros:,.2f} L",
        f"*Precio por litro:* ${precio_litro:,.2f}",
        f"*TOTAL A PAGAR:* ${total:,.2f} MXN",
        f"*Forma de pago:* {forma_pago}",
    ]

    if despachador:
        lineas.append(f"*Despachador:* {despachador}")
    if obs:
        lineas.append(f"*Observaciones:* {obs}")

    lineas.extend([
        "----------------------------------------",
        f"Pedidos: {DATOS_GAS_NAUPA['telefono_pedidos']}",
        f"_{DATOS_GAS_NAUPA['lema']}_",
    ])

    mensaje = "\n".join(lineas)
    return f"https://wa.me/{tel_mx}?text={urllib.parse.quote(mensaje)}"


def siguiente_folio_ticket():
    if supabase is not None:
        try:
            res = (
                supabase.table(TABLA_FOLIOS_TICKETS)
                .select("ultimo_folio")
                .eq("id", 1)
                .execute()
            )
            if res.data:
                ultimo = int(res.data[0]["ultimo_folio"])
                nuevo = ultimo + 1
                (
                    supabase.table(TABLA_FOLIOS_TICKETS)
                    .update({"ultimo_folio": nuevo})
                    .eq("id", 1)
                    .execute()
                )
                return f"{nuevo:06d}"
        except Exception:
            pass

    st.session_state.folio_local_ticket_naupagas += 1
    return f"{st.session_state.folio_local_ticket_naupagas:06d}"


def _filtrar_columnas_conocidas(datos):
    permitidas = {
        "folio",
        "fecha_hora",
        "despachador",
        "cliente_o_unidad",
        "telefono_cliente",
        "unidad_planta",
        "litros",
        "precio_litro",
        "total",
        "forma_pago",
        "observaciones",
    }
    return {k: v for k, v in datos.items() if k in permitidas}


def guardar_ticket_supabase(datos_ticket):
    payload = _filtrar_columnas_conocidas(datos_ticket)
    if supabase is not None:
        try:
            res = supabase.table(TABLA_TICKETS_PLANTA).insert(payload).execute()
            registro = {**datos_ticket}
            if res.data and isinstance(res.data, list) and len(res.data) > 0:
                registro["id"] = res.data[0].get("id")
            st.session_state.tickets_locales_naupagas.insert(0, registro)
            return True, None
        except Exception as exc:
            st.session_state.tickets_locales_naupagas.insert(0, datos_ticket)
            return False, str(exc)

    st.session_state.tickets_locales_naupagas.insert(0, datos_ticket)
    return False, "Modo local activo; guardado en sesión."


def cargar_tickets_supabase():
    tickets_nube = []
    if supabase is not None:
        try:
            res = (
                supabase.table(TABLA_TICKETS_PLANTA)
                .select("*")
                .order("id", desc=True)
                .execute()
            )
            if res.data is not None:
                tickets_nube = res.data
                return tickets_nube
        except Exception:
            pass

    folios_nube = {t.get("folio") for t in tickets_nube}
    combinados = list(tickets_nube)
    for item in st.session_state.tickets_locales_naupagas:
        if item.get("folio") not in folios_nube:
            combinados.insert(0, item)
    return combinados


def construir_imagen_nota_bytes(ticket):
    ancho, alto = 560, 740
    fondo = (255, 255, 255)
    negro = (20, 20, 20)
    rojo_folio = (190, 25, 45)
    gris_linea = (40, 40, 40)

    img = Image.new("RGB", (ancho, alto), fondo)
    draw = ImageDraw.Draw(img)

    def cargar_fuente(tamano, bold=False):
        candidatos = [
            "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        for ruta in candidatos:
            if os.path.exists(ruta):
                try:
                    return ImageFont.truetype(ruta, tamano)
                except Exception:
                    pass
        return ImageFont.load_default()

    f_enc = cargar_fuente(15, bold=True)
    f_folio_lbl = cargar_fuente(22, bold=True)
    f_folio_num = cargar_fuente(24, bold=True)
    f_lbl = cargar_fuente(20, bold=True)
    f_val = cargar_fuente(20, bold=False)
    f_tot_lbl = cargar_fuente(24, bold=True)
    f_tot_val = cargar_fuente(24, bold=True)
    f_lema = cargar_fuente(20, bold=True)

    if RUTA_LOGO and os.path.exists(RUTA_LOGO):
        try:
            logo_img = Image.open(RUTA_LOGO).convert("RGB")
            logo_img.thumbnail((170, 95))
            img.paste(logo_img, (24, 22))
        except Exception:
            pass

    enc_texto = (
        f"{DATOS_GAS_NAUPA['direccion']}\n"
        f"PERMISO: {DATOS_GAS_NAUPA['permiso']}\n"
        f"R.F.C.: {DATOS_GAS_NAUPA['rfc']}\n"
        f"PEDIDOS AL TEL. {DATOS_GAS_NAUPA['telefono_pedidos']}"
    )
    draw.multiline_text((536, 22), enc_texto, fill=negro, font=f_enc, anchor="ra", align="right", spacing=4)

    draw.text((375, 132), "PLANTA", fill=negro, font=f_folio_lbl, anchor="ra")
    draw.text((536, 130), str(ticket.get("folio", "")), fill=rojo_folio, font=f_folio_num, anchor="ra")

    draw.line([(20, 172), (540, 172)], fill=gris_linea, width=2)

    litros = float(ticket.get("litros") or 0.0)
    precio_litro = float(ticket.get("precio_litro") or 0.0)
    total = float(ticket.get("total") or (litros * precio_litro))
    tel_cliente = ticket.get("telefono_cliente") or "-"

    filas = [
        ("Fecha/Hora:", str(ticket.get("fecha_hora", ""))),
        ("Cliente/Ref.:", str(ticket.get("cliente_o_unidad", "") or "Venta en Planta")),
        ("Tel. Cliente:", str(tel_cliente)),
        ("Despachador:", str(ticket.get("despachador", "") or "-")),
        ("Forma pago:", str(ticket.get("forma_pago", "") or "Efectivo")),
    ]

    y = 192
    for lbl, val in filas:
        draw.text((22, y), lbl, fill=negro, font=f_lbl)
        draw.text((205, y), val, fill=negro, font=f_val)
        y += 38

    draw.line([(20, y + 8), (540, y + 8)], fill=gris_linea, width=2)
    y += 28

    draw.text((22, y), "Litros vendidos:", fill=negro, font=f_lbl)
    draw.text((538, y), f"{litros:,.2f} L", fill=negro, font=f_val, anchor="ra")
    y += 38

    draw.text((22, y), "Precio por litro:", fill=negro, font=f_lbl)
    draw.text((538, y), f"${precio_litro:,.2f}", fill=negro, font=f_val, anchor="ra")
    y += 44

    draw.line([(20, y), (540, y)], fill=gris_linea, width=2)
    y += 24

    draw.text((22, y), "TOTAL:", fill=negro, font=f_tot_lbl)
    draw.text((538, y), f"${total:,.2f} MXN", fill=negro, font=f_tot_val, anchor="ra")
    y += 58

    obs = (ticket.get("observaciones") or "").strip()
    if obs:
        draw.text((22, y), "Observaciones:", fill=negro, font=f_lbl)
        y += 32
        draw.multiline_text((22, y), obs, fill=negro, font=f_val, spacing=4)
        y += 46

    draw.text((ancho // 2, max(y + 20, alto - 55)), f"\"{DATOS_GAS_NAUPA['lema']}\"", fill=negro, font=f_lema, anchor="mm")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def construir_pdf_ticket(ticket):
    if not FPDF_DISPONIBLE:
        return None

    pdf = FPDF(orientation="P", unit="mm", format=(80, 145))
    pdf.set_margins(5, 5, 5)
    pdf.set_auto_page_break(auto=True, margin=5)
    pdf.add_page()

    if RUTA_LOGO and os.path.exists(RUTA_LOGO):
        try:
            pdf.image(RUTA_LOGO, x=6, y=5, w=22)
        except Exception:
            pass

    pdf.set_xy(30, 5)
    pdf.set_font("helvetica", "B", 6.2)
    pdf.multi_cell(
        45,
        2.9,
        safe_str(
            f"{DATOS_GAS_NAUPA['direccion']}\n"
            f"PERMISO: {DATOS_GAS_NAUPA['permiso']}\n"
            f"R.F.C.: {DATOS_GAS_NAUPA['rfc']}\n"
            f"PEDIDOS AL TEL. {DATOS_GAS_NAUPA['telefono_pedidos']}"
        ),
        align="R",
    )

    pdf.set_y(21)
    pdf.set_font("helvetica", "B", 8)
    pdf.cell(45, 4.5, safe_str("PLANTA"), align="R", ln=0)
    pdf.set_text_color(190, 25, 45)
    pdf.set_font("helvetica", "B", 9.5)
    pdf.cell(25, 4.5, safe_str(ticket.get("folio", "")), align="R", ln=1)
    pdf.set_text_color(0, 0, 0)

    pdf.ln(1)
    pdf.line(5, pdf.get_y(), 75, pdf.get_y())
    pdf.ln(2)

    litros = float(ticket.get("litros") or 0.0)
    precio_litro = float(ticket.get("precio_litro") or 0.0)
    total = float(ticket.get("total") or (litros * precio_litro))
    tel_cliente = ticket.get("telefono_cliente") or "-"

    datos_renglon = [
        ("Fecha/Hora:", ticket.get("fecha_hora", "")),
        ("Cliente/Ref.:", ticket.get("cliente_o_unidad", "") or "Venta en Planta"),
        ("Tel. Cliente:", tel_cliente),
        ("Despachador:", ticket.get("despachador", "") or "-"),
        ("Forma pago:", ticket.get("forma_pago", "") or "Efectivo"),
    ]

    for lbl, val in datos_renglon:
        pdf.set_font("helvetica", "B", 7.8)
        pdf.cell(24, 4.0, safe_str(lbl), ln=0)
        pdf.set_font("helvetica", "", 7.8)
        pdf.multi_cell(46, 4.0, safe_str(val), align="L")

    pdf.ln(1.5)
    pdf.line(5, pdf.get_y(), 75, pdf.get_y())
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 8.2)
    pdf.cell(38, 4.5, safe_str("Litros vendidos:"), ln=0)
    pdf.set_font("helvetica", "", 8.2)
    pdf.cell(32, 4.5, safe_str(f"{litros:,.2f} L"), align="R", ln=1)

    pdf.set_font("helvetica", "B", 8.2)
    pdf.cell(38, 4.5, safe_str("Precio por litro:"), ln=0)
    pdf.set_font("helvetica", "", 8.2)
    pdf.cell(32, 4.5, safe_str(f"${precio_litro:,.2f}"), align="R", ln=1)

    pdf.ln(1.5)
    pdf.line(5, pdf.get_y(), 75, pdf.get_y())
    pdf.ln(2)

    pdf.set_font("helvetica", "B", 10)
    pdf.cell(32, 6, safe_str("TOTAL:"), ln=0)
    pdf.cell(38, 6, safe_str(f"${total:,.2f} MXN"), align="R", ln=1)

    obs = (ticket.get("observaciones") or "").strip()
    if obs:
        pdf.ln(1.5)
        pdf.set_font("helvetica", "B", 7.2)
        pdf.cell(0, 3.8, safe_str("Observaciones:"), ln=1)
        pdf.set_font("helvetica", "", 7.2)
        pdf.multi_cell(70, 3.6, safe_str(obs), align="L")

    pdf.ln(4)
    pdf.set_font("helvetica", "B", 7.5)
    pdf.cell(0, 4, safe_str(f"\"{DATOS_GAS_NAUPA['lema']}\""), align="C", ln=1)

    salida = pdf.output(dest="S")
    if isinstance(salida, str):
        return salida.encode("latin-1")
    return bytes(salida)


# ================= LOGIN =================
if not st.session_state.auth_naupagas_tickets:
    st.markdown(
        """
        <style>
            [data-testid="stSidebar"] {display: none;}
            [data-testid="collapsedControl"] {display: none;}
        </style>
        """,
        unsafe_allow_html=True,
    )
    _, col_centro, _ = st.columns([1, 1.3, 1])
    with col_centro:
        if RUTA_LOGO and os.path.exists(RUTA_LOGO):
            st.image(RUTA_LOGO, use_container_width=True)
        st.markdown("## GAS NAUPA - Notas de Planta")
        st.caption(f"{DATOS_GAS_NAUPA['direccion']} | {DATOS_GAS_NAUPA['lema']}")
        with st.form("form_login_tickets_naupagas"):
            clave = st.text_input("Contraseña", type="password", placeholder="Ingresa la contraseña")
            entrar = st.form_submit_button("Entrar", type="primary", use_container_width=True)
        if entrar:
            if clave == CONTRASENA_NAUPAGAS:
                st.session_state.auth_naupagas_tickets = True
                st.rerun()
            else:
                st.error("Contraseña incorrecta.")
    st.stop()


# ================= NAVEGACIÓN =================
with st.sidebar:
    if RUTA_LOGO and os.path.exists(RUTA_LOGO):
        st.image(RUTA_LOGO, width=130)
    st.markdown("### GAS NAUPA Planta")
    st.caption(f"Tel. pedidos: {DATOS_GAS_NAUPA['telefono_pedidos']}")
    vista = st.radio(
        "Sección:",
        ["Emitir Nota", "Historial de Notas"],
    )
    st.markdown("---")
    if st.button("Cerrar sesión", use_container_width=True):
        st.session_state.auth_naupagas_tickets = False
        st.rerun()


ahora_mx = dt.datetime.now(ZoneInfo("America/Mexico_City"))

if vista == "Emitir Nota":
    st.title("GAS NAUPA - Emisión de Nota de Planta")
    st.write("Captura los litros vendidos, el precio del Gas LP y el teléfono del cliente.")
    st.markdown("---")

    with st.container(border=True):
        col_c1, col_c2 = st.columns(2)
        with col_c1:
            litros_vendidos = st.number_input(
                "Litros vendidos (L)",
                min_value=0.0,
                value=0.0,
                step=1.0,
                format="%.2f",
            )
        with col_c2:
            precio_gas_lp = st.number_input(
                "Precio del Gas LP por litro ($ MXN)",
                min_value=0.0,
                value=0.0,
                step=0.05,
                format="%.2f",
            )

        total_calculado = round(float(litros_vendidos) * float(precio_gas_lp), 2)

        m1, m2, m3 = st.columns(3)
        m1.metric("Litros", f"{litros_vendidos:,.2f} L")
        m2.metric("Precio / Litro", f"${precio_gas_lp:,.2f}")
        m3.metric("Total a Cobrar", f"${total_calculado:,.2f} MXN")

    with st.container(border=True):
        st.subheader("Datos del Cliente y Operación")
        d1, d2, d3 = st.columns(3)
        with d1:
            cliente_o_unidad = st.text_input("Cliente / Referencia", value="Venta en Planta")
        with d2:
            telefono_cliente = st.text_input(
                "Teléfono del cliente (10 dígitos)",
                placeholder="Ej. 2821234567",
                max_chars=15,
            )
        with d3:
            forma_pago = st.selectbox("Forma de pago", ["Efectivo", "Transferencia", "Tarjeta", "Crédito"])

        o1, o2 = st.columns(2)
        with o1:
            despachador = st.text_input("Despachador / Operador", placeholder="Nombre del despachador")
        with o2:
            observaciones = st.text_input("Observaciones (opcional)", placeholder="Ej. Tanque estacionario o nota")

    if st.button("Registrar y Generar Nota", type="primary", use_container_width=True):
        if litros_vendidos <= 0 or precio_gas_lp <= 0:
            st.warning("Ingresa una cantidad de litros y un precio por litro mayores a cero.")
        else:
            folio_nuevo = siguiente_folio_ticket()
            tel_limpio = formatear_telefono_mx(telefono_cliente)
            datos_ticket = {
                "folio": folio_nuevo,
                "fecha_hora": ahora_mx.strftime("%d/%m/%Y %H:%M:%S"),
                "despachador": despachador.strip(),
                "cliente_o_unidad": cliente_o_unidad.strip() or "Venta en Planta",
                "telefono_cliente": tel_limpio,
                "unidad_planta": "PLANTA",
                "litros": float(litros_vendidos),
                "precio_litro": float(precio_gas_lp),
                "total": float(total_calculado),
                "forma_pago": forma_pago,
                "observaciones": observaciones.strip(),
            }
            guardado_ok, error_msg = guardar_ticket_supabase(datos_ticket)
            st.session_state.ultimo_ticket_naupagas = datos_ticket

            if guardado_ok:
                st.success(f"Nota Folio {folio_nuevo} guardada. Total: ${total_calculado:,.2f} MXN")
            else:
                st.info(f"Nota Folio {folio_nuevo} generada en sesión local. Total: ${total_calculado:,.2f} MXN")
                if error_msg:
                    texto_error = str(error_msg)
                    if "<html" in texto_error.lower() or "<!doctype" in texto_error.lower():
                        st.caption("Aviso de base de datos: respuesta temporal del servidor (526 / conexión).")
                    else:
                        st.caption(f"Aviso de base de datos: {texto_error[:240]}")

    if st.session_state.ultimo_ticket_naupagas:
        tk = st.session_state.ultimo_ticket_naupagas
        st.markdown("---")
        with st.container(border=True):
            st.subheader(f"Nota Generada - Folio {tk.get('folio')}")
            img_bytes = construir_imagen_nota_bytes(tk)
            pdf_bytes = construir_pdf_ticket(tk)
            wa_url = construir_enlace_whatsapp(tk)

            col_a1, col_a2, col_a3 = st.columns(3)
            with col_a1:
                st.download_button(
                    label="Descargar Imagen (PNG)",
                    data=img_bytes,
                    file_name=f"Nota_GAS_NAUPA_{tk.get('folio')}.png",
                    mime="image/png",
                    use_container_width=True,
                )
            with col_a2:
                if pdf_bytes:
                    st.download_button(
                        label="Descargar PDF",
                        data=pdf_bytes,
                        file_name=f"Nota_GAS_NAUPA_{tk.get('folio')}.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )
            with col_a3:
                if wa_url:
                    st.link_button(
                        label="Enviar Nota por WhatsApp",
                        url=wa_url,
                        use_container_width=True,
                    )
                else:
                    st.button(
                        label="Sin teléfono de cliente",
                        disabled=True,
                        use_container_width=True,
                    )

elif vista == "Historial de Notas":
    st.title("GAS NAUPA - Historial de Notas de Planta")
    registros = cargar_tickets_supabase()

    if not registros:
        st.info("Aún no hay notas registradas.")
    else:
        total_litros_hist = sum(float(r.get("litros") or 0.0) for r in registros)
        total_importe_hist = sum(float(r.get("total") or 0.0) for r in registros)

        r1, r2, r3 = st.columns(3)
        r1.metric("Notas Emitidas", len(registros))
        r2.metric("Litros Totales", f"{total_litros_hist:,.2f} L")
        r3.metric("Importe Acumulado", f"${total_importe_hist:,.2f} MXN")

        st.markdown("---")
        for idx, tk in enumerate(registros):
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 3, 2])
                with c1:
                    st.write(f"**Folio:** {tk.get('folio', '')} (PLANTA)")
                    st.write(f"**Fecha:** {tk.get('fecha_hora', '')}")
                with c2:
                    lit = float(tk.get("litros") or 0.0)
                    prc = float(tk.get("precio_litro") or 0.0)
                    tot = float(tk.get("total") or (lit * prc))
                    st.write(f"**Venta:** {lit:,.2f} L @ ${prc:,.2f} = **${tot:,.2f} MXN**")
                    st.write(
                        f"**Cliente:** {tk.get('cliente_o_unidad', '')} | "
                        f"**Tel:** {tk.get('telefono_cliente') or '-'}"
                    )
                with c3:
                    img_tk = construir_imagen_nota_bytes(tk)
                    st.download_button(
                        label="Descargar Imagen (PNG)",
                        data=img_tk,
                        file_name=f"Nota_GAS_NAUPA_{tk.get('folio', 'nota')}_{idx}.png",
                        mime="image/png",
                        key=f"dl_img_hist_{idx}",
                        use_container_width=True,
                    )
                    wa_hist = construir_enlace_whatsapp(tk)
                    if wa_hist:
                        st.link_button(
                            label="Enviar por WhatsApp",
                            url=wa_hist,
                            use_container_width=True,
                        )
