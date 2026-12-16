from pypdf import PdfReader, PdfWriter
import re
import os
from datetime import datetime

class PDFSplitter:
    def __init__(self, pdf_path):
        self.pdf_path = pdf_path
        # Regex for Italian Fiscal Code (Codice Fiscale)
        self.cf_regex = re.compile(r'[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]')
        # Regex for common date formats in payslips (e.g., "Gennaio 2024", "01/2024", "GEN 2024")
        # Matches: [MonthName] [Year] or [MM]/[YYYY] or [MM]-[YYYY]
        self.date_regexes = [
            re.compile(r'(?:Gennaio|Febbraio|Marzo|Aprile|Maggio|Giugno|Luglio|Agosto|Settembre|Ottobre|Novembre|Dicembre)\s+\d{4}', re.IGNORECASE),
            re.compile(r'\b\d{1,2}[/-]\d{4}\b') 
        ]

    def extract_period(self, text):
        """Attempts to find a reference period (Month Year) in the text."""
        for regex in self.date_regexes:
            match = regex.search(text)
            if match:
                return match.group(0).upper()
        return None

    def split_by_cf(self, output_dir, data_manager=None):
        """
        Splits the PDF by CF and saves files.
        If data_manager is provided, it attempts to match emails.
        """
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        reader = PdfReader(self.pdf_path)
        total_pages = len(reader.pages)
        
        current_cf = None
        current_pages = []
        results = []
        global_detected_period = None # Persist detection across docs if needed

        for i in range(total_pages):
            page = reader.pages[i]
            text = page.extract_text()
            
            # Try to detect period from the first few pages (usually consistent)
            if not global_detected_period:
                period = self.extract_period(text)
                if period:
                    global_detected_period = period

            # Extract CF
            matches = self.cf_regex.findall(text)
            cf = matches[0] if matches else None
            
            if cf:
                # If we found a NEW CF and we have accumulated pages for a previous one, save them
                if cf != current_cf and current_cf is not None:
                    self._save_payslip(current_cf, current_pages, output_dir, data_manager, results, global_detected_period)
                    current_pages = [] # Reset
                
                current_cf = cf
                current_pages.append(page)
            else:
                # If no CF found, assume it belongs to the previous CF (continuation page)
                if current_cf:
                    current_pages.append(page)
                else:
                    pass
        
        # Save the last one
        if current_cf and current_pages:
             self._save_payslip(current_cf, current_pages, output_dir, data_manager, results, global_detected_period)
            
        return results

    def _save_payslip(self, cf, pages, output_dir, dm, results, detected_period):
        writer = PdfWriter()
        for p in pages:
            writer.add_page(p)
        
        email = None
        name = ""
        surname = ""
        
        if dm:
            emp_data = dm.get_employee_info(cf)
            if emp_data:
                email = emp_data.get('EMAIL')
                name = emp_data.get('NOME', '')
                surname = emp_data.get('COGNOME', '')
        
        # Use period in filename if detected
        period_suffix = f"_{detected_period.replace(' ', '_')}" if detected_period else ""
        filename = f"Busta_{name.replace(' ', '_')}_{surname.replace(' ', '_')}_{cf}{period_suffix}.pdf"
        # Sanitize filename
        filename = re.sub(r'[^\w\-. ]', '', filename)
        
        output_path = os.path.join(output_dir, filename)
        
        with open(output_path, "wb") as f:
            writer.write(f)
            
        display_period = detected_period if detected_period else "N/D"
            
        results.append({
            'cf': cf,
            'file': filename,
            'email': email,
            'pages': len(pages),
            'path': output_path,
            'nome': name,
            'cognome': surname,
            'periodo': display_period
        })
