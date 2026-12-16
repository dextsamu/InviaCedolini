import pandas as pd
import os

class DataManager:
    def __init__(self, csv_path):
        self.csv_path = csv_path
        self.data = pd.DataFrame()
        self.duplicates = []

    def load_data(self):
        """Loads employee data from CSV."""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"CSV file not found: {self.csv_path}")
        
        try:
            # dtype=str + keep_default_na=False: empty cells become "" instead of NaN
            self.data = pd.read_csv(self.csv_path, dtype=str, keep_default_na=False)
            # Normalize column names to uppercase and strip whitespace
            self.data.columns = [c.strip().upper() for c in self.data.columns]
            
            required_cols = ['CODICEFISCALE', 'EMAIL']
            for col in required_cols:
                if col not in self.data.columns:
                    raise ValueError(f"Missing required column: {col}")
            
            # Clean data
            for col in self.data.columns:
                self.data[col] = self.data[col].str.strip()
            self.data['CODICEFISCALE'] = self.data['CODICEFISCALE'].str.upper()
            self.data = self.data[self.data['CODICEFISCALE'] != ""]
            
            # Check for duplicates
            self.duplicates = self.data[self.data['CODICEFISCALE'].duplicated()]['CODICEFISCALE'].tolist()
                
        except Exception as e:
            raise Exception(f"Error loading CSV: {e}")

    def get_email_by_cf(self, cf):
        """Returns the email for a given Fiscal Code."""
        row = self.data[self.data['CODICEFISCALE'] == cf]
        if not row.empty:
            return row.iloc[0]['EMAIL'] or None
        return None

    def get_employee_info(self, cf):
        """Returns a dictionary with employee info."""
        row = self.data[self.data['CODICEFISCALE'] == cf]
        if not row.empty:
            return row.iloc[0].to_dict()
        return None
