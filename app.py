import streamlit as st
import pandas as pd
import os
import re
import html
import shutil
import tempfile
import json
from datetime import datetime
import keyring
from modules.splitter import PDFSplitter, MONTHS
from modules.data_manager import DataManager
from modules.mailer import EmailSender
from modules.checker import AnomalyDetector
from modules.reporter import generate_report
from dotenv import dotenv_values, set_key, unset_key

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
ENV_FILE = os.path.join(DATA_DIR, ".env")
KEYRING_SERVICE = "InviaBustePaga"

def load_settings():
    default_settings = {
        "email_subject": "Busta Paga {MESE}",  # Default smart subject
        "email_body": "Gentile {NOME} {COGNOME},\n\nIn allegato la tua busta paga di {MESE}.\n\nCordiali saluti,\nL'amministrazione"
    }
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return default_settings
    return default_settings

def save_settings(subject, body):
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump({"email_subject": subject, "email_body": body}, f)

def log_history(entries):
    """Appends new entries to the history file."""
    history = []
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
                history = json.load(f)
        except Exception:
            pass

    history.extend(entries)

    with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(history, f, indent=4)

def load_env_vars():
    """SMTP config from DATA_DIR/.env; the password lives in Windows Credential Manager."""
    env = dotenv_values(ENV_FILE) if os.path.exists(ENV_FILE) else {}
    sender = env.get("SENDER_EMAIL") or ""

    # One-time migration: plaintext password from older versions -> Credential Manager
    legacy_password = env.get("SENDER_PASSWORD")
    if legacy_password and sender:
        keyring.set_password(KEYRING_SERVICE, sender, legacy_password)
        unset_key(ENV_FILE, "SENDER_PASSWORD")

    return {
        "smtp_server": env.get("SMTP_SERVER") or "smtp.gmail.com",
        "smtp_port": env.get("SMTP_PORT") or "465",
        "sender_email": sender,
        "password": (keyring.get_password(KEYRING_SERVICE, sender) if sender else None) or "",
    }

def save_env_vars(server, port, email, password):
    old = load_env_vars()
    if not os.path.exists(ENV_FILE):
        with open(ENV_FILE, 'w') as f:
            f.write("")

    set_key(ENV_FILE, "SMTP_SERVER", server)
    set_key(ENV_FILE, "SMTP_PORT", str(port))
    set_key(ENV_FILE, "SENDER_EMAIL", email)

    # Empty password field = keep the current one (carried over if the email changed)
    password = password or old["password"]
    if password and email:
        keyring.set_password(KEYRING_SERVICE, email, password)

def render_template(template, res):
    return (template.replace("{NOME}", res['nome'])
                    .replace("{COGNOME}", res['cognome'])
                    .replace("{MESE}", res['periodo'])
                    .replace("{FILE}", os.path.basename(res['file'])))

def archive_folder(period, base):
    """'GENNAIO 2025' -> base/Archivio/2025/Gennaio; anything else -> base/Archivio/<anno>/Non_Datati."""
    m = re.fullmatch(rf"({'|'.join(MONTHS)}) (\d{{4}})", period or "")
    if m:
        return os.path.join(base, "Archivio", m.group(2), m.group(1).capitalize())
    return os.path.join(base, "Archivio", datetime.now().strftime("%Y"), "Non_Datati")

def reset_batch():
    for key in ('results', 'analyzed', 'send_status', 'global_warnings', 'report', 'send_summary'):
        st.session_state.pop(key, None)

# Paths
# base_dir for CODE assets (modules) is still __file__ dir (which is correct for imports)
code_base_dir = os.path.dirname(os.path.abspath(__file__))

# csv_path and output_dir depend on DATA_DIR
csv_path = os.path.join(DATA_DIR, "dipendenti.csv")
output_dir = os.path.join(DATA_DIR, "output")
work_dir = os.path.join(output_dir, "_in_lavorazione")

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

        # A different PDF invalidates the previous analysis and send progress
        if st.session_state.get('upload_id') != uploaded_file.file_id:
            reset_batch()
            st.session_state['upload_id'] = uploaded_file.file_id

        if extra_file:
            st.success(f"Allegato extra caricato: {extra_file.name}")

        if st.button("🔍 Analizza (Simulazione)", type="primary"):
            with st.spinner("Analisi e divisione PDF in corso..."):
                tmp_path = None
                try:
                    dm = DataManager(csv_path)
                    dm.load_data()

                    # Fresh working folder: no leftovers from previous analyses
                    shutil.rmtree(work_dir, ignore_errors=True)
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                        tmp.write(uploaded_file.getvalue())
                        tmp_path = tmp.name

                    splitter = PDFSplitter(tmp_path)
                    results = splitter.split_by_cf(work_dir, dm)

                    global_warnings = list(splitter.global_warnings)
                    if dm.duplicates:
                        global_warnings.append(f"Codici fiscali duplicati in anagrafica (viene usata la prima riga): {dm.duplicates}")

                    reset_batch()
                    st.session_state['results'] = results
                    st.session_state['analyzed'] = True
                    st.session_state['send_status'] = {}
                    st.session_state['global_warnings'] = global_warnings

                    st.success(f"Analisi completata! Trovate {len(results)} buste.")
                except Exception as e:
                    st.error(f"Errore durante l'analisi: {e}")
                finally:
                    # The uploaded PDF contains every payslip: never leave it in %TEMP%
                    if tmp_path and os.path.exists(tmp_path):
                        os.remove(tmp_path)

        # Display Results Check
        issues = []
        if st.session_state.get('analyzed') and 'results' in st.session_state:
            results = st.session_state['results']
            send_status = st.session_state['send_status']

            matched = len([r for r in results if r['email']])
            col1, col2 = st.columns(2)
            col1.metric("Buste Totali", len(results))
            col2.metric("Dipendenti Riconosciuti", f"{matched}/{len(results)}")

            df = pd.DataFrame(results)
            # Display preview of extracted period
            if not df.empty and 'periodo' in df.columns:
                detected_month = df.iloc[0]['periodo']
                st.caption(f"📅 Periodo Rilevato dal PDF: **{detected_month}**")

            if not df.empty:
                display_df = df[['cf', 'file', 'email', 'pages']].copy()
                display_df['stato invio'] = [send_status.get(r['cf'], "") for r in results]
                st.dataframe(display_df, width='stretch')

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
                        bitmap.close()
                        pdf.close()

                        col_img, col_info = st.columns([1, 1])
                        with col_img:
                            st.image(pil_image, caption=f"Anteprima: {res['file']}", width='stretch')
                        with col_info:
                            st.info(f"**Dipendente:** {res['nome']} {res['cognome']}")
                            st.write(f"**CF:** {res['cf']}")
                            st.write(f"**File:** {os.path.basename(res['file'])}")
                            st.write(f"**Pagine:** {res['pages']}")
                            for w in res.get('warnings', []):
                                st.warning(w)
                            if res['email']:
                                st.success(f"📧 Invio previsto a: {res['email']}")
                            else:
                                st.error("❌ Nessuna email associata!")
                    except Exception as e:
                        st.error(f"Impossibile generare anteprima: {e}")

            # --- ANOMALY CHECK ---
            detector = AnomalyDetector()
            issues = [f"⚠️ **Documento**: {w}" for w in st.session_state.get('global_warnings', [])]
            issues += detector.check(results)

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
                    prev_sub = render_template(email_subject, sample)
                    st.caption(f"👀 Anteprima (per {sample['nome']}): **{prev_sub}**")

            st.divider()
            st.subheader("Invio Email")

            for kind, msg in st.session_state.get('send_summary', []):
                getattr(st, kind)(msg)

            results = st.session_state['results']
            send_status = st.session_state['send_status']
            # Only what has not been sent yet: re-clicking never re-sends a delivered payslip
            pending = [r for r in results if r['email'] and send_status.get(r['cf']) != "OK"]

            if not (creds['sender_email'] and creds['password']):
                st.error("Configura prima l'email nel tab 'Configurazione Email'!")
            elif not pending:
                st.success("✅ Tutte le buste con email associata sono state inviate.")
            else:
                archive_choice = st.checkbox("📂 Archivia automaticamente i file inviati (Consigliato)", value=True)

                confirmed = True
                if issues:
                    confirmed = st.checkbox("Ho controllato le anomalie segnalate sopra e voglio procedere comunque")

                st.warning("Premi il pulsante sotto SOLO se vuoi inviare realmente le mail.")
                if st.button(f"📤 Invia le mail ({len(pending)} da inviare)", disabled=not confirmed):
                    mailer = EmailSender(creds['smtp_server'], int(creds['smtp_port']), creds['sender_email'], creds['password'])

                    # Extra attachment keeps its original name for the recipient
                    extra_path = None
                    if extra_file:
                        extra_dir = tempfile.mkdtemp()
                        extra_path = os.path.join(extra_dir, os.path.basename(extra_file.name))
                        with open(extra_path, "wb") as f:
                            f.write(extra_file.getvalue())

                    # Employees without email: record them once
                    for res in results:
                        if not res['email'] and res['cf'] not in send_status:
                            send_status[res['cf']] = "NO EMAIL"
                            log_history([{
                                "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "destinatario": f"{res['nome']} {res['cognome']}",
                                "email": res['email'],
                                "cf": res['cf'],
                                "stato": "SKIPPED",
                                "periodo": res.get('periodo', 'N/D')
                            }])

                    progress_bar = st.progress(0)
                    status_text = st.empty()
                    sent_count = 0
                    errors = []

                    try:
                        for idx, res in enumerate(pending):
                            status_text.text(f"Invio a {res['nome']} {res['cognome']} ({res['cf']})...")

                            final_subject = render_template(email_subject, res)
                            final_body = html.escape(render_template(email_body, res))
                            final_body_html = f"<html><body><p>{final_body.replace(chr(10), '<br>')}</p></body></html>"

                            attachments = [res['path']]
                            if extra_path:
                                attachments.append(extra_path)

                            if mailer.send_email(res['email'], final_subject, final_body_html, attachments):
                                sent_count += 1
                                status_code = "OK"
                            else:
                                errors.append(f"{res['nome']} {res['cognome']} ({res['cf']})")
                                status_code = "ERROR"

                            # Saved immediately: an interrupted run resumes where it stopped
                            send_status[res['cf']] = status_code
                            log_history([{
                                "data": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "destinatario": f"{res['nome']} {res['cognome']}",
                                "email": res['email'],
                                "cf": res['cf'],
                                "stato": status_code,
                                "periodo": res.get('periodo', 'N/D')
                            }])

                            progress_bar.progress((idx + 1) / len(pending))
                    finally:
                        if extra_path:
                            shutil.rmtree(os.path.dirname(extra_path), ignore_errors=True)

                    summary = [("success", f"Inviate correttamente: {sent_count} mail.")]
                    if errors:
                        summary.append(("error", f"Errori invio per: {errors}. Ripremi il pulsante per riprovare solo questi."))

                    # --- REPORT GENERATION ---
                    sending_log = []
                    now_str = datetime.now().strftime("%H:%M:%S")
                    for res in results:
                        status = send_status.get(res['cf'], "NON INVIATA")
                        if status == "ERROR":
                            status = "ERRORE"
                        sending_log.append({
                            'cf': f"{res['cf']} ({res['nome']} {res['cognome']})",
                            'email': res['email'] if res['email'] else "-",
                            'status': status,
                            'timestamp': now_str
                        })

                    os.makedirs(output_dir, exist_ok=True)
                    report_name = f"Report_Invio_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
                    report_path = os.path.join(output_dir, report_name)
                    generate_report(sending_log, report_path)
                    with open(report_path, "rb") as f:
                        st.session_state['report'] = (report_name, f.read())

                    # --- AUTO ARCHIVING ---
                    # Only delivered payslips are moved; failed ones stay for a retry
                    if archive_choice:
                        try:
                            final_dest = archive_folder(results[0].get('periodo') if results else None, output_dir)
                            os.makedirs(final_dest, exist_ok=True)

                            moved_count = 0
                            for res in results:
                                if send_status.get(res['cf']) == "OK" and os.path.exists(res['path']) \
                                        and os.path.dirname(res['path']) != final_dest:
                                    new_path = os.path.join(final_dest, os.path.basename(res['path']))
                                    shutil.move(res['path'], new_path)
                                    res['path'] = new_path
                                    moved_count += 1

                            shutil.move(report_path, os.path.join(final_dest, report_name))

                            summary.append(("success", f"📂 Archiviazione completata! {moved_count} buste + Report spostati in: {os.path.relpath(final_dest, output_dir)}"))
                        except Exception as e:
                            summary.append(("warning", f"Errore durante l'archiviazione: {e}"))

                    # Rerun so the page (pending count, table) reflects the new state
                    st.session_state['send_summary'] = summary
                    st.rerun()

        if st.session_state.get('report'):
            report_name, report_bytes = st.session_state['report']
            st.download_button(
                label="📄 Scarica Verbale di Invio (PDF)",
                data=report_bytes,
                file_name=report_name,
                mime="application/pdf",
                type="primary"
            )

# --- TAB 2: GESTIONE DIPENDENTI ---
with tab2:
    st.write("### 👥 Anagrafica Dipendenti")
    st.write("Modifica qui sotto i dati dei dipendenti e premi Salva.")

    if os.path.exists(csv_path):
        df_dip = pd.read_csv(csv_path, dtype=str, keep_default_na=False)
    else:
        st.warning("File dipendenti.csv non trovato, ne creo uno nuovo.")
        df_dip = pd.DataFrame(columns=["CODICEFISCALE", "EMAIL", "NOME", "COGNOME"], dtype=str)

    edited_df = st.data_editor(df_dip, num_rows="dynamic", width='stretch')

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
        # Never sent back to the browser: empty field keeps the stored password
        new_password = st.text_input(
            "Password (o App Password)", type="password",
            placeholder="Password salvata - lascia vuoto per non modificarla" if current_vars['password'] else "",
        )

        if st.form_submit_button("💾 Salva Configurazione"):
            if not new_port.strip().isdigit():
                st.error("La porta SMTP deve essere un numero (es. 465).")
            else:
                save_env_vars(new_server.strip(), new_port.strip(), new_email.strip(), new_password)
                st.success("Configurazione salvata! Ora puoi inviare le mail.")
                st.rerun()

    st.info("Nota: Se usi Gmail, devi generare una 'App Password' nelle impostazioni del tuo account Google. "
            "La password viene salvata in Gestione Credenziali di Windows, non in chiaro.")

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
                col_h1.metric("Totale Buste Inviate", len(df_history[df_history['stato'] == "OK"]))
                col_h2.metric("Ultimo Invio", str(df_history.iloc[0]['data']))

                st.dataframe(df_history, width='stretch')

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
