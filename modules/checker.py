import os
import re

class AnomalyDetector:
    def __init__(self):
        self.anomalies = []

    def check(self, results):
        """
        Analyzes the list of processed payslips for potential issues.
        Returns a list of finding strings.
        """
        self.anomalies = []
        
        # Thresholds
        MAX_PAGES = 5
        MAX_SIZE_KB = 5000 # 5MB

        for res in results:
            cf = res.get('cf', 'Unknown')
            name = f"{res.get('nome', '')} {res.get('cognome', '')}".strip()
            pages = res.get('pages', 0)
            path = res.get('path', '')
            email = res.get('email', '')

            # 1. Page Count Check
            if pages > MAX_PAGES and res.get('tipo') != "CU":
                self.anomalies.append(f"⚠️ **Pagine Eccessive**: {name} ({cf}) ha {pages} pagine. Verifica che non ci siano errori di unione.")

            # 2. File Size Check
            if os.path.exists(path):
                size_kb = os.path.getsize(path) / 1024
                if size_kb > MAX_SIZE_KB:
                    self.anomalies.append(f"⚠️ **File Pesante**: La busta di {name} è {size_kb:.1f}KB. Potrebbe intasare la mail.")
            
            # 3. Email Validity Check (Basic Regex)
            if email:
                if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
                    self.anomalies.append(f"❌ **Email Non Valida**: {name} ha un indirizzo strano: '{email}'.")
            else:
                self.anomalies.append(f"⚠️ **Email Mancante**: {name} ({cf}) non è in anagrafica o non ha email. Non verrà inviata.")

            # 5. Splitting warnings (ambiguous CF, pages without CF, non-contiguous pages)
            for w in res.get('warnings', []):
                self.anomalies.append(f"⚠️ **Verifica Divisione**: {name} ({cf}): {w}. Controlla l'anteprima.")
            
            # 4. Zero Pages (Should not happen but good sanity check)
            if pages == 0:
                self.anomalies.append(f"❌ **Busta Vuota**: Generato file vuoto per {cf}.")

        return self.anomalies
