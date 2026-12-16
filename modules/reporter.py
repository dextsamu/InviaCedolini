from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from datetime import datetime
from xml.sax.saxutils import escape

def generate_report(results_log, output_path):
    """
    Generates a professional PDF report using Platypus Tables with Wrapping.
    results_log: list of dicts {'cf': str, 'email': str, 'status': str, 'timestamp': str}
    """
    doc = SimpleDocTemplate(output_path, pagesize=A4)
    elements = []
    styles = getSampleStyleSheet()
    
    # Custom styles for table content
    style_cell_normal = ParagraphStyle('CellNormal', parent=styles['Normal'], fontSize=9, leading=11)
    style_cell_header = ParagraphStyle('CellHeader', parent=styles['Normal'], fontSize=10, leading=12, fontName='Helvetica-Bold')

    # Title
    elements.append(Paragraph("Verbale Invio Buste Paga", styles['Title']))
    elements.append(Spacer(1, 12))
    
    # Metadata
    date_str = datetime.now().strftime('%d/%m/%Y %H:%M:%S')
    elements.append(Paragraph(f"<b>Data Operazione:</b> {date_str}", styles['Normal']))
    elements.append(Spacer(1, 24))

    # Table Header
    # Using Paragraphs in header too for consistency
    headers = [
        Paragraph('Dipendente (CF)', style_cell_header),
        Paragraph('Email Destinatario', style_cell_header),
        Paragraph('Esito', style_cell_header),
        Paragraph('Orario', style_cell_header)
    ]
    
    data = [headers]
    
    success_count = 0
    
    for log in results_log:
        cf_clean = log.get('cf', 'N/A')
        email_clean = log.get('email', 'N/A')
        status = log.get('status', 'Unknown')
        timestamp = log.get('timestamp', '')
        
        if status == "OK":
            success_count += 1

        # Wrap text content in Paragraphs to allow multi-line wrapping in cells
        row = [
            Paragraph(escape(cf_clean), style_cell_normal),
            Paragraph(escape(email_clean), style_cell_normal),
            status, # Status is short, str is fine
            timestamp # Time is short, str is fine
        ]
        data.append(row)

    # Table Style
    table_style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.Color(0.9, 0.9, 0.9)), # Light gray header
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), # Align text to top
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('GRID', (0, 0), (-1, -1), 1, colors.Color(0.8, 0.8, 0.8)),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
    ])

    # Dynamic styling for Status (row index off by 1 due to header)
    for i, log in enumerate(results_log, start=1):
        status = log.get('status', 'Unknown')
        if status == "OK":
            table_style.add('TEXTCOLOR', (2, i), (2, i), colors.green)
        elif status == "NO EMAIL":
            table_style.add('TEXTCOLOR', (2, i), (2, i), colors.orange)
        else:
            table_style.add('TEXTCOLOR', (2, i), (2, i), colors.red)

    # Create Table with fixed widths
    # Total A4 width ~595. Margins ~72*2=144. Useable ~450.
    # CF (150) + Email (180) + Status (60) + Time (60) = 450
    t = Table(data, colWidths=[150, 180, 60, 60])
    t.setStyle(table_style)
    elements.append(t)
    
    elements.append(Spacer(1, 24))
    
    # Footer Summary
    elements.append(Paragraph(f"<b>Totale Inviati:</b> {success_count} / {len(results_log)}", styles['Heading4']))

    # Build PDF
    doc.build(elements)
    
    return output_path
