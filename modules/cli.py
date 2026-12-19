"""Command line interface (InviaCedolini-cli.exe): analyse and send without opening the window.

Safety rules, stricter than the window because nobody looks at the previews:
- `invia` without --conferma only shows what would be sent;
- any anomaly (doubtful split, invalid address, too many pages...) blocks the send: check it in the app;
- payslips without an email block the send unless --salta-senza-email is given;
- payslips already delivered for the same period (history) block the send unless --reinvia is given,
  so a script run twice never sends the same payslips again; --continua sends only the others
  (after an interrupted or partly failed send);
- Ctrl+C in InviaCedolini-cli.exe creates the file named in IBP_CLI_STOP: the send stops after the
  email in progress, as the Stop button does in the window. On Linux there is no stub: the first
  Ctrl+C (SIGINT) does the same, a second one stops at once.

Exit codes: 0 ok, 1 error, 2 wrong arguments, 3 blocked by anomalies, 4 some emails not sent.
"""
import argparse
import contextlib
import json
import os
import shutil
import signal
import sys
import tempfile
import threading

from modules.service import Service
from modules.splitter import DOC_TYPES

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_BLOCKED, EXIT_NOT_SENT = 0, 1, 2, 3, 4
MISSING_EMAIL = "Email Mancante"
STOP_ENV = "IBP_CLI_STOP"  # set by InviaCedolini-cli.exe; the file appears on Ctrl+C


class CliError(Exception):
    pass


# argparse messages are English and go through its module-level gettext alias; the CLI is
# Italian, so they are swapped while parsing. Unlisted messages stay in English.
ARGPARSE_IT = {
    "usage: ": "uso: ",
    "%(prog)s: error: %(message)s\n": "%(prog)s: errore: %(message)s\n",
    "%(prog)s: warning: %(message)s\n": "%(prog)s: avviso: %(message)s\n",
    "positional arguments": "argomenti",
    "options": "opzioni",
    "show this help message and exit": "mostra questo aiuto ed esce",
    "the following arguments are required: %s": "mancano questi argomenti: %s",
    "unrecognized arguments: %s": "argomenti non riconosciuti: %s",
    "invalid choice: %(value)r (choose from %(choices)s)": "scelta non valida: %(value)r (scegli tra %(choices)s)",
    "argument %(argument_name)s: %(message)s": "argomento %(argument_name)s: %(message)s",
    "not allowed with argument %s": "non si può usare insieme a %s",
    "expected one argument": "manca il valore",
    "ambiguous option: %(option)s could match %(matches)s": "opzione ambigua: %(option)s può essere %(matches)s",
    "invalid %(type)s value: %(value)r": "valore non valido: %(value)r",
}


@contextlib.contextmanager
def _italian_argparse():
    original = argparse._
    argparse._ = lambda message: ARGPARSE_IT.get(message, original(message))
    try:
        yield
    finally:
        argparse._ = original


def build_parser(prog="InviaCedolini-cli" if sys.platform == "win32" else "InviaCedolini --cli"):
    p = argparse.ArgumentParser(
        prog=prog,
        description="Divide il PDF delle buste paga per codice fiscale e invia a ogni dipendente la sua busta.",
        epilog="Codici di uscita: 0 ok, 1 errore, 2 argomenti errati, 3 bloccato da anomalie, "
               "4 alcune email non inviate.")
    sub = p.add_subparsers(dest="comando", required=True, metavar="COMANDO")

    a = sub.add_parser("aziende", help="elenca le aziende configurate")
    a.add_argument("--json", action="store_true", help="risultato in formato JSON")

    for name, text in (("analizza", "divide il PDF e mostra chi riceve cosa, senza inviare"),
                       ("invia", "divide il PDF e invia le buste (serve --conferma)")):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("pdf", help="PDF unico con le buste paga")
        s.add_argument("--azienda", metavar="ID", help="id dell'azienda (vedi 'aziende'); predefinita: quella attiva")
        s.add_argument("--tipo", choices=DOC_TYPES, type=str.upper,
                       help="tipo di documento; predefinito: riconosciuto automaticamente")
        s.add_argument("--nome-documento", metavar="TESTO", default="",
                       help="nome del documento, obbligatorio con --tipo DOCUMENTO")
        s.add_argument("--json", action="store_true", help="risultato in formato JSON")
        if name == "invia":
            s.add_argument("--allegato", metavar="FILE", help="file aggiuntivo allegato a ogni email")
            s.add_argument("--conferma", action="store_true",
                           help="invia davvero; senza, mostra solo cosa verrebbe inviato")
            s.add_argument("--prova", action="store_true",
                           help="invia solo la prima busta al tuo indirizzo, con [PROVA] nell'oggetto")
            s.add_argument("--salta-senza-email", action="store_true",
                           help="invia anche se alcune buste non hanno un indirizzo email (quelle restano da inviare)")
            again = s.add_mutually_exclusive_group()
            again.add_argument("--continua", action="store_true",
                               help="invia solo le buste che non risultano ancora inviate nello storico "
                                    "(dopo un invio interrotto o con errori)")
            again.add_argument("--reinvia", action="store_true",
                               help="invia anche le buste dello stesso periodo che risultano già inviate nello storico")

    d = sub.add_parser("diagnosi", help="descrive come è scritto il PDF, senza dati personali (da allegare a una segnalazione)",
                       description="Descrive come è scritto il PDF senza dati personali: programma che l'ha creato, "
                                   "testo per pagina, codici fiscali trovati, periodo, struttura del testo con lettere "
                                   "e numeri nascosti. Da allegare a una segnalazione se le buste non vengono lette bene.")
    d.add_argument("pdf", help="PDF unico con le buste paga")
    d.add_argument("--json", action="store_true", help="risultato in formato JSON")
    sub.add_parser("versione", help="mostra la versione")
    return p


def _payslips(batch):
    return [{"cf": r["cf"], "nome": r["nome"], "cognome": r["cognome"], "email": r["email"],
             "pagine": r["pages"], "periodo": r.get("periodo", ""), "stato": r["stato"], "errore": r["errore"]}
            for r in batch.results]


def _label(batch):
    period = next((r.get("periodo") for r in batch.results if r.get("periodo") not in (None, "", "N/D")), "")
    return batch.doc_label or f"{batch.doc_type} {period}".strip()


def _already_sent(store, batch):
    done = {(h.get("cf"), h.get("periodo"), h.get("tipo")) for h in store.get_history() if h.get("stato") == "OK"}
    return [r for r in batch.results if (r["cf"], r.get("periodo", "N/D"), r.get("tipo", "MENSILE")) in done]


_interrupted = threading.Event()  # first Ctrl+C when the CLI runs directly in a terminal (Linux)


def _stop_requested():
    path = os.environ.get(STOP_ENV)
    return _interrupted.is_set() or (bool(path) and os.path.exists(path))


def _on_sigint(signum, frame):
    if _interrupted.is_set():
        raise KeyboardInterrupt
    _interrupted.set()
    print("Interruzione richiesta: termino l'email in corso. Premi di nuovo Ctrl+C per uscire subito.",
          file=sys.stderr, flush=True)


def _watch_stop(batch, done):
    """Ctrl+C in the console stub: stop after the email in progress (same as Stop in the window).
    Keeps setting the flag because starting the send resets it."""
    while not done.is_set():
        if _stop_requested():
            batch.job["cancel"] = True
        done.wait(0.1)


def _print_batch(batch, out):
    print(f"Documento: {_label(batch)}  ·  buste trovate: {len(batch.results)}", file=out)
    for r in batch.results:
        name = f"{r['nome']} {r['cognome']}".strip() or "(nome sconosciuto)"
        status = r["stato"] or "da inviare"
        line = f"  {r['cf']}  {name:<28} {r['email'] or '-':<34} pag. {r['pages']:<3} {status}"
        if r["errore"]:
            line += f"  ({r['errore']})"
        print(line, file=out)
    anomalies = [a.replace("**", "") for a in batch.anomalies()]
    if anomalies:
        print("Anomalie:", file=out)
        for a in anomalies:
            print(f"  - {a}", file=out)


def _check_pdf(path):
    if not os.path.isfile(path):
        raise CliError(f"File non trovato: {path}")
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(b"%PDF"):
        raise CliError(f"Il file non è un PDF: {path}")
    return data


def _analyze(service, args):
    data = _check_pdf(args.pdf)
    try:
        return service.analyze(data, args.tipo, args.nome_documento[:80])
    except ValueError as e:
        raise CliError(str(e))


def run(argv, companies, version, out=None, err=None):
    out, err = out or sys.stdout, err or sys.stderr
    with _italian_argparse():
        parser = build_parser()
        try:
            args = parser.parse_args(argv)
        except SystemExit as e:
            return EXIT_USAGE if e.code else EXIT_OK

    if args.comando == "versione":
        print(version, file=out)
        return EXIT_OK

    if args.comando == "diagnosi":
        from modules import pdf_diagnosis
        try:
            _check_pdf(args.pdf)
            report = pdf_diagnosis.diagnose(args.pdf)
        except CliError as e:
            print(str(e), file=err)
            return EXIT_ERROR
        except Exception as e:  # a damaged PDF must still give a readable message
            print(f"PDF non leggibile: {type(e).__name__}", file=err)
            return EXIT_ERROR
        report["versione_programma"] = version
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else
              f"InviaCedolini {version}\n" + pdf_diagnosis.format_text(report), file=out)
        return EXIT_OK

    if args.comando == "aziende":
        items = companies.list()
        if args.json:
            print(json.dumps(items, ensure_ascii=False, indent=2), file=out)
        else:
            for c in items:
                print(f"{'*' if c['active'] else ' '} {c['id']:<24} {c['name']}", file=out)
        return EXIT_OK

    try:
        shared = companies.service(args.azienda)
    except KeyError:
        print(f"Azienda non trovata: {args.azienda}. Usa 'aziende' per l'elenco.", file=err)
        return EXIT_ERROR

    # Own Service and work folder: never touches an analysis open in the app window
    service = Service(shared.store, company_id=shared.company_id)
    service.work_root = tempfile.mkdtemp(prefix="ibp_cli_")
    try:
        return _run_batch(service, args, out, err)
    except CliError as e:
        print(str(e), file=err)
        return EXIT_ERROR
    finally:
        shutil.rmtree(service.work_root, ignore_errors=True)


def _run_batch(service, args, out, err):
    batch = _analyze(service, args)
    anomalies = [a.replace("**", "") for a in batch.anomalies()]
    blocking = [a for a in anomalies if MISSING_EMAIL not in a]
    missing = [r for r in batch.results if not r["email"]]
    report = {"azienda": service.company_id, "documento": _label(batch),
              "tipo": batch.doc_type, "buste": _payslips(batch), "anomalie": anomalies}

    def finish(code, **extra):
        report.update(extra, buste=_payslips(batch))
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2), file=out)
        else:
            _print_batch(batch, out)
            if extra.get("messaggio"):
                out.flush()  # results before the final message, also when stderr is a separate pipe
                print(extra["messaggio"], file=out if code == EXIT_OK else err)
        return code

    if args.comando == "analizza":
        return finish(EXIT_OK)
    if not batch.results:
        return finish(EXIT_BLOCKED, messaggio="Nessuna busta trovata nel PDF.")
    if blocking:
        return finish(EXIT_BLOCKED, messaggio="Invio bloccato: ci sono anomalie. Controllale nel programma.")
    if missing and not args.salta_senza_email:
        return finish(EXIT_BLOCKED, messaggio=f"Invio bloccato: {len(missing)} buste senza email. "
                                              "Aggiungi gli indirizzi o usa --salta-senza-email.")
    repeated = _already_sent(service.store, batch)
    if repeated and not (args.reinvia or args.continua):
        return finish(EXIT_BLOCKED, messaggio=f"Invio bloccato: {len(repeated)} buste di questo documento risultano "
                                              "già inviate (vedi Storico). Usa --continua per inviare solo le altre, "
                                              "--reinvia per mandarle tutte di nuovo.",
                      gia_inviate=[r["cf"] for r in repeated])
    skipped = repeated if args.continua else []
    for r in skipped:
        r["stato"] = "OK"  # delivered by an earlier send: the send below skips it
    if skipped:
        report["gia_inviate"] = [r["cf"] for r in skipped]
    to_send = [r for r in batch.results if r["email"] and r["stato"] != "OK"]
    if not to_send:
        return finish(EXIT_OK, messaggio="Tutte le buste risultano già inviate: niente da fare.")
    if args.allegato:
        if not os.path.isfile(args.allegato):
            raise CliError(f"Allegato non trovato: {args.allegato}")
        with open(args.allegato, "rb") as f:
            service.set_extra(batch.id, os.path.basename(args.allegato), f.read())
    if not service.is_configured():
        raise CliError("Account email non configurato: apri il programma e vai in Impostazioni.")

    if args.prova:
        try:
            to = service.send_test(batch.id)
        except (RuntimeError, KeyError) as e:
            raise CliError(f"Prova non inviata: {e}")
        return finish(EXIT_OK, messaggio=f"Prova inviata a {to}.", prova=to)
    if not args.conferma:
        return finish(EXIT_OK, messaggio=f"Simulazione: verrebbero inviate {len(to_send)} email. "
                                         "Aggiungi --conferma per inviarle davvero.", simulazione=True)

    if _stop_requested():
        return finish(EXIT_NOT_SENT, messaggio="Invio annullato prima di iniziare: nessuna email inviata.",
                      inviate=0)
    done = threading.Event()
    threading.Thread(target=_watch_stop, args=(batch, done), daemon=True).start()
    previous = None
    if not os.environ.get(STOP_ENV) and threading.current_thread() is threading.main_thread():
        previous = signal.signal(signal.SIGINT, _on_sigint)
    try:
        # Progress goes to stderr so stdout stays clean (and valid JSON with --json)
        service.send_sync(batch, progress=lambda n, total, name: print(
            f"Invio {n}/{total}: {name}", file=err, flush=True))
    except RuntimeError as e:
        raise CliError(str(e))
    finally:
        done.set()
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
    sent = sum(r["stato"] == "OK" for r in to_send)
    failed = batch.job["failed"] or any(r["stato"] != "OK" for r in to_send)
    if batch.job["cancel"]:
        message = (f"Invio interrotto: inviate {sent} di {len(to_send)}. "
                   "Per inviare le altre ripeti il comando con --continua.")
    else:
        message = f"Inviate {sent} email." + (f" {batch.job['message']}" if batch.job["message"] else "")
        if failed:
            message += " Per riprovare solo quelle non inviate ripeti il comando con --continua."
    return finish(EXIT_NOT_SENT if failed else EXIT_OK, messaggio=message, inviate=sent,
                  verbale=batch.report_path or "")


def main(argv, data_dir, version):
    """Entry point used by launcher.py --cli."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    from modules.companies import CompanyManager
    try:
        companies = CompanyManager(data_dir)
    except Exception as e:
        print(f"Cartella dati non leggibile ({data_dir}): {e}", file=sys.stderr)
        return EXIT_ERROR
    return run(argv, companies, version)
