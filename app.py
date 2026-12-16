import streamlit as st
import pandas as pd
import os
import tempfile
import json
from modules.splitter import PDFSplitter
from modules.data_manager import DataManager
from modules.mailer import EmailSender
from dotenv import load_dotenv, set_key

# Layout config
st.set_page_config(page_title="Invio Buste Paga", page_icon="✉️", layout="wide")

import argparse

# Parse Arguments for Data Directory (passed from launcher)
parser = argparse.ArgumentParser()
parser.add_argument("--data-dir", type=str, default=os.path.dirname(os.path.abspath(__file__)))
try:
    args, unknown = parser.parse_known_args()
    DATA_DIR = args.data_dir
except SystemExit:
    # Streamlit might interfere with arg parsing in some edges, fallback
    DATA_DIR = os.path.dirname(os.path.abspath(__file__))

# --- SETTINGS MANAGEMENT ---
# --- CONFIGURATION & PATHS ---
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")

def load_settings():
    default_settings = {
        "email_subject": "Busta Paga {MESE}",  # Default smart subject
        "email_body": "Gentile {NOME} {COGNOME},\\n\\nIn allegato la tua busta paga di {MESE}.\\n\\nCordiali saluti,\\nL'amministrazione"
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, 'r') as f:
                return json.load(f)
        except:
            return default_settings
    return default_settings

def save_settings(subject, body):
    with open(SETTINGS_FILE, 'w') as f:
        json.dump({"email_subject": subject, "email_body": body}, f)

def log_history(entries):
    """Appends new entries to the history file."""
    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r') as f:
                history = json.load(f)
        except:
            pass
    
    history.extend(entries)
    
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f, indent=4)

def load_env_vars():
    load_dotenv(override=True)
    # Check for .env in DATA_DIR as well implies we need a way to load from there?
    # python-dotenv looks for .env in cwd or specific path.
    # We should explicitly load from DATA_DIR/.env if it exists.
    env_path = os.path.join(DATA_DIR, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path, override=True)

    return {
        "smtp_server": os.getenv("SMTP_SERVER", "smtp.gmail.com"),
        "smtp_port": os.getenv("SMTP_PORT", "465"),
        "sender_email": os.getenv("SENDER_EMAIL", ""),
        "password": os.getenv("SENDER_PASSWORD", "")
    }

def save_env_vars(server, port, email, password):
    env_path = os.path.join(DATA_DIR, ".env")
    if not os.path.exists(env_path):
        with open(env_path, 'w') as f:
            f.write("")
    
    set_key(env_path, "SMTP_SERVER", server)
    set_key(env_path, "SMTP_PORT", str(port))
    set_key(env_path, "SENDER_EMAIL", email)
    set_key(env_path, "SENDER_PASSWORD", password)
    st.cache_data.clear()

# Paths
# base_dir for CODE assets (modules) is still __file__ dir (which is correct for imports)
code_base_dir = os.path.dirname(os.path.abspath(__file__))

# csv_path and output_dir depend on DATA_DIR
csv_path = os.path.join(DATA_DIR, "dipendenti.csv")
output_dir = os.path.join(DATA_DIR, "output")

st.title("✉️ Sistema Invio Buste Paga")

# Create Tabs
tab1, tab2, tab3, tab4 = st.tabs(["📤 Invio Buste", "👥 Gestione Dipendenti", "⚙️ Configurazione Email", "📜 Storico Invii"])

# --- TAB 1: INVIO BUSTE ---
with tab1:
    st.write("### Carica e Invia")
    st.write("Carica il PDF unico delle buste paga per iniziare.")

    creds = load_env_vars()
    if creds["sender_email"] and creds["password"]:
        st.success(f"✅ Email pronta: {creds['sender_email']}")
    else:
        st.error("❌ Email NON configurata! Vai nel tab 'Configurazione Email'.")

    uploaded_file = st.file_uploader("Seleziona il PDF delle buste paga", type="pdf")
    extra_file = st.file_uploader("📎 Allegato Extra (Opzionale)", type=["pdf", "doc", "docx", "jpg", "png"], help="Un file da inviare a TUTTI i dipendenti (es. circolare)")

    if uploaded_file is not None:
        st.info(f"File caricato: {uploaded_file.name}")
        
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(uploaded_file.getvalue())
            tmp_path = tmp.name
        
        # Save extra file if present
        extra_file_path = None
        if extra_file:
            # Determine suffix
            _, ext = os.path.splitext(extra_file.name)
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_extra:
                tmp_extra.write(extra_file.getvalue())
                extra_file_path = tmp_extra.name
            st.success(f"Allegato extra caricato: {extra_file.name}")

        if st.button("🔍 Analizza (Simulazione)", type="primary"):
            with st.spinner("Analisi e divisione PDF in corso..."):
                try:
                    dm = DataManager(csv_path)
                    dm.load_data()
                    splitter = PDFSplitter(tmp_path)
                    
                    results = splitter.split_by_cf(output_dir, dm)
                    
                    st.session_state['results'] = results
                    st.session_state['analyzed'] = True
                    st.session_state['extra_file_path'] = extra_file_path # Save config for send step
                    
                    st.success(f"Analisi completata! Trovate {len(results)} buste.")
                except Exception as e:
                    st.error(f"Errore durante l'analisi: {e}")

        # Display Results Check
        if st.session_state.get('analyzed') and 'results' in st.session_state:
            results = st.session_state['results']
            
            matched = len([r for r in results if r['email']])
            col1, col2 = st.columns(2)
            col1.metric("Buste Totali", len(results))
            col2.metric("Dipendenti Riconosciuti", f"{matched}/{len(results)}")
            
            df = pd.DataFrame(results)
            # Display preview of extracted period
            if not df.empty and 'periodo' in df.columns:
                detected_month = df.iloc[0]['periodo']
                st.caption(f"📅 Periodo Rilevato dal PDF: **{detected_month}**")
            
            display_df = df[['cf', 'file', 'email', 'pages']].copy()
            st.dataframe(display_df, use_container_width=True)

            if matched < len(results):
                st.warning("⚠️ Alcuni codici fiscali non hanno una mail associata (vedi tabella).")
            
            # --- VISUAL PREVIEW ---
            st.divider()
            with st.expander("👁️ Anteprima Visiva Buste", expanded=False):
                st.write("Verifica che le buste corrispondano ai dipendenti.")
                
                # Create a list for the selectbox
                preview_options = [f"{r['cf']} - {r['nome']} {r['cognome']}" for r in results]
                selected_preview = st.selectbox("Seleziona una busta da visualizzare:", preview_options)
                
                if selected_preview:
                    # Find the corresponding result
                    selected_idx = preview_options.index(selected_preview)
                    res = results[selected_idx]
                    
                    try:
                        # Use pypdfium2 to render the PDF page as an image
                        import pypdfium2 as pdfium
                        
                        pdf = pdfium.PdfDocument(res['path'])
                        page = pdf[0] # Load first page
                        bitmap = page.render(scale=2) # Render at 2x scale for quality
                        pil_image = bitmap.to_pil()
                        
                        col_img, col_info = st.columns([1, 1])
                        with col_img:
                            st.image(pil_image, caption=f"Anteprima: {res['file']}", use_container_width=True)
                        with col_info:
                            st.info(f"**Dipendente:** {res['nome']} {res['cognome']}")
                            st.write(f"**CF:** {res['cf']}")
                            st.write(f"**File:** {os.path.basename(res['file'])}")
                            st.write(f"**Pagine:** {res['pages']}")
                            if res['email']:
                                st.success(f"📧 Invio previsto a: {res['email']}")
                            else:
                                st.error("❌ Nessuna email associata!")
                    except Exception as e:
                        st.error(f"Impossibile generare anteprima: {e}")

            # --- ANOMALY CHECK ---
            from modules.checker import AnomalyDetector
            detector = AnomalyDetector()
            issues = detector.check(results)
            
            if issues:
                st.divider()
                st.error(f"🚨 Rilevate {len(issues)} potenziali anomalie!")
                for issue in issues:
                    st.markdown(issue)
            else:
                st.divider()
                st.success("✅ Controllo Anomalie: Nessun problema rilevato (Pagine ok, email valide).")

        # Send Section
        if st.session_state.get('analyzed'):
            st.divider()
            st.subheader("Personalizza Messaggio")
            
            # Template Loading
            settings = load_settings()
            
            with st.expander("Modifica Oggetto e Testo Email", expanded=True):
                st.info("Segnaposto disponibili: `{NOME}`, `{COGNOME}`, `{MESE}` (Periodo trovato), `{FILE}`")
                
                # Pre-fill subject with detected month if possible
                default_sub = settings.get("email_subject", "")
                
                email_subject = st.text_input("Oggetto", value=default_sub)
                email_body = st.text_area("Testo Email", value=settings.get("email_body", ""), height=150)
                
                col_save, col_preview = st.columns([1, 4])
                if col_save.button("💾 Salva Default"):
                    save_settings(email_subject, email_body)
                    st.toast("Modello salvato!")
                
                # Live Preview
                if st.session_state['results']:
                    sample = st.session_state['results'][0]
                    prev_sub = email_subject.replace("{NOME}", sample['nome']).replace("{COGNOME}", sample['cognome']).replace("{MESE}", sample['periodo']).replace("{FILE}", sample['file'])
                    st.caption(f"👀 Anteprima (per {sample['nome']}): **{prev_sub}**")

            st.divider()
            st.subheader("Invio Email")
            
            if not (creds['sender_email'] and creds['password']):
                st.error("Configura prima l'email nel tab 'Configurazione Email'!")
            else:
                st.warning("Premi il pulsante sotto SOLO se vuoi inviare realmente le mail.")
                if st.button("📤 Invia le mail a tutti i dipendenti"):
                    results = st.session_state['results']
                    mailer = EmailSender(creds['smtp_server'], int(creds['smtp_port']), creds['sender_email'], creds['password'])
                    extra_attachment = st.session_state.get('extra_file_path')
                    
                    archive_choice = st.checkbox("📂 Archivia automaticamente i file inviati (Consigliato)", value=True)
                    
                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    sent_count = 0
                    errors = []
                    
                    # Prepare log buffer
                    history_buffer = []
                    from datetime import datetime
                    import shutil

                    # Detect period for archiving (use the first one found or Current Month)
                    archive_period = "NON_RILEVATO"
                    if results and results[0].get('periodo'):
                        archive_period = results[0]['periodo'] # e.g. "GENNAIO 2025"
                    
                    for idx, res in enumerate(results):
                        status_text.text(f"Invio a {res['cf']}...")
                        status_code = "SKIPPED"
                        
                        if res['email']:
                            # Replace placeholders
                            final_subject = email_subject.replace("{NOME}", res['nome']).replace("{COGNOME}", res['cognome']).replace("{MESE}", res['periodo']).replace("{FILE}", os.path.basename(res['file']))
                            final_body = email_body.replace("{NOME}", res['nome']).replace("{COGNOME}", res['cognome']).replace("{MESE}", res['periodo']).replace("{FILE}", os.path.basename(res['file']))
                            
                            final_body_html = f"<html><body><p>{final_body.replace(chr(10), '<br>')}</p></body></html>"
                            
                            attachments = [res['path']]
                            if extra_attachment:
                                attachments.append(extra_attachment)

                            if mailer.send_email(res['email'], final_subject, final_body_html, attachments):
                                sent_count += 1
                                status_code = "OK"
                            else:
                                errors.append(res['cf'])
                                status_code = "ERROR"
                        
                        # Add to history buffer
                        history_buffer.append({
                            "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "destinatario": f"{res['nome']} {res['cognome']}",
                            "email": res['email'],
                            "cf": res['cf'],
                            "stato": status_code,
                            "periodo": res.get('periodo', 'N/D')
                        })
                        
                        progress_bar.progress((idx + 1) / len(results))
                    
                    # Save History
                    log_history(history_buffer)
                    
                    status_text.text("Operazione conclusa.")
                    st.success(f"Inviate correttamente: {sent_count} mail.")
                    if errors:
                        st.error(f"Errori invio per: {errors}")
                    
                    # --- REPORT GENERATION ---
                    from modules.reporter import generate_report
                    
                    # Prepare log data (reconstruct from results and errors)
                    sending_log = []
                    now_str = datetime.now().strftime("%H:%M:%S")
                    
                    for res in results:
                        status = "OK" if res['cf'] not in errors and res['email'] else "ERRORE"
                        if not res['email']: status = "NO EMAIL"
                        
                        sending_log.append({
                            'cf': f"{res['cf']} ({res['nome']} {res['cognome']})",
                            'email': res['email'] if res['email'] else "-",
                            'status': status,
                            'timestamp': now_str
                        })
                        
                    report_name = f"Report_Invio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                    report_path = os.path.join(output_dir, report_name)
                    generate_report(sending_log, report_path)
                    
                    with open(report_path, "rb") as pdf_file:
                        st.download_button(
                            label="📄 Scarica Verbale di Invio (PDF)",
                            data=pdf_file,
                            file_name=report_name,
                            mime="application/pdf",
                            type="primary"
                        )
                    
                    # --- AUTO ARCHIVING ---
                    if archive_choice:
                        try:
                            # Parse period to structure: Output/Archivio/2025/Gennaio
                            # Expect formatting like "GENNAIO 2025" or "01/2025" or fallback to CurrentDate
                            import re
                            
                            year_folder = datetime.now().strftime("%Y")
                            month_folder = datetime.now().strftime("%B_%Y") # Fallback
                            
                            # Simple heuristics for "Month Year" string
                            # Try to extract Year (4 digits)
                            year_match = re.search(r'\d{4}', archive_period)
                            if year_match:
                                year_folder = year_match.group(0)
                                # Try to clean the rest as month name
                                month_folder = archive_period.replace(year_folder, "").strip().replace("/", "-")
                                if not month_folder: month_folder = "PDF_Vari"
                            else:
                                # Fallback if no year found
                                month_folder = archive_period if archive_period != "NON_RILEVATO" else "Non_Datati"
                                
                            archive_base = os.path.join(output_dir, "Archivio")
                            final_dest = os.path.join(archive_base, year_folder, month_folder)
                            
                            os.makedirs(final_dest, exist_ok=True)
                            
                            # Move Payslips
                            moved_count = 0
                            for res in results:
                                if os.path.exists(res['path']):
                                    shutil.move(res['path'], os.path.join(final_dest, os.path.basename(res['path'])))
                                    moved_count += 1
                                    
                            # Move Report
                            if os.path.exists(report_path):
                                shutil.move(report_path, os.path.join(final_dest, report_name))
                                
                            st.success(f"📂 Archiviazione completata! {moved_count} buste + Report spostati in: {year_folder}/{month_folder}")
                            
                        except Exception as e:
                            st.warning(f"Errore durante l'archiviazione: {e}")

# --- TAB 2: GESTIONE DIPENDENTI ---
with tab2:
    st.write("### 👥 Anagrafica Dipendenti")
    st.write("Modifica qui sotto i dati dei dipendenti. Le modifiche vengono salvate automaticamente.")
    
    if os.path.exists(csv_path):
        df_dip = pd.read_csv(csv_path)
    else:
        st.warning("File dipendenti.csv non trovato, ne creo uno nuovo.")
        df_dip = pd.DataFrame(columns=["CODICEFISCALE", "EMAIL", "NOME", "COGNOME"])

    edited_df = st.data_editor(df_dip, num_rows="dynamic", use_container_width=True)

    if st.button("💾 Salva Modifiche Dipendenti"):
        edited_df.to_csv(csv_path, index=False)
        st.success("Dati dipendenti salvati con successo!")
        st.rerun()

# --- TAB 3: CONFIGURAZIONE EMAIL ---
with tab3:
    st.write("### ⚙️ Impostazioni Email")
    st.write("Configura qui la mail da cui verranno inviate le buste paga.")
    
    current_vars = load_env_vars()
    
    with st.form("email_config"):
        col1, col2 = st.columns(2)
        new_server = col1.text_input("Server SMTP", value=current_vars['smtp_server'])
        new_port = col2.text_input("Porta SMTP", value=current_vars['smtp_port'])
        
        new_email = st.text_input("Tua Email (Mittente)", value=current_vars['sender_email'])
        new_password = st.text_input("Password (o App Password)", value=current_vars['password'], type="password")
        
        if st.form_submit_button("💾 Salva Configurazione"):
            save_env_vars(new_server, new_port, new_email, new_password)
            st.success("Configurazione salvata! Ora puoi inviare le mail.")
            st.rerun()
    
    st.info("Nota: Se usi Gmail, devi generare una 'App Password' nelle impostazioni del tuo account Google.")

# --- TAB 4: STORICO ---
with tab4:
    st.write("### 📜 Storico Invii")
    st.write("Qui trovi il registro di tutte le mail inviate.")
    
    if os.path.exists(HISTORY_FILE):
        try:
            df_history = pd.read_json(HISTORY_FILE)
            # Sort by date desc
            if not df_history.empty:
                df_history = df_history.sort_values(by="data", ascending=False)
                
                # Metrics
                col_h1, col_h2 = st.columns(2)
                col_h1.metric("Totale Buste Inviate", len(df_history))
                col_h2.metric("Ultimo Invio", df_history.iloc[0]['data'])
                
                st.dataframe(df_history, use_container_width=True)
                
                if st.button("🗑️ Cancella Tutto lo Storico", type="secondary"):
                    os.remove(HISTORY_FILE)
                    st.success("Storico cancellato.")
                    st.rerun()
            else:
                st.info("Lo storico è vuoto.")
        except Exception as e:
            st.error(f"Errore lettura storico: {e}")
    else:
        st.info("Nessun invio effettuato ancora.")
