import os
import fitz  # PyMuPDF
import docx
import xml.etree.ElementTree as ET
import json

def convert_to_text(file_path):
    """
    Converts a .docx, .pdf, .xml, or .ipynb file to text.
    """
    if not file_path:
        return "Error: No file path provided."
    _, file_extension = os.path.splitext(file_path)

    if file_extension == '.pdf':
        return convert_pdf_to_text(file_path)
    elif file_extension == '.docx':
        return convert_docx_to_text(file_path)
    elif file_extension == '.xml':
        return convert_xml_to_text(file_path)
    elif file_extension == '.ipynb':
        return convert_ipynb_to_text(file_path)
    else:
        return "Unsupported file format. Please provide a .docx, .pdf, .xml, or .ipynb file."

def convert_pdf_to_text(pdf_path):
    """
    Extracts text from a .pdf file using PyMuPDF.
    """
    try:
        doc = fitz.open(pdf_path)
        text = ""
        for page in doc:
            page_text = page.get_text("text")
            if page_text:
                text += page_text + "\n\n"
        doc.close()
        if text.strip():
            print(f"Extracted text length: {len(text)} characters")
            print(f"Extracted text sample (first 1000 chars): {text[:1000]}...")
            return text
        return "Error: No text extracted from PDF."
    except Exception as e:
        return f"Error processing PDF file: {e}"

def convert_docx_to_text(docx_path):
    """
    Extracts text from a .docx file.
    """
    try:
        doc = docx.Document(docx_path)
        text = ""
        for paragraph in doc.paragraphs:
            text += paragraph.text + '\n'
        return text
    except Exception as e:
        return f"Error processing DOCX file: {e}"

def convert_xml_to_text(xml_path):
    """
    Extracts text from an .xml file.
    """
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        text = ""
        for elem in root.iter():
            if elem.text:
                text += elem.text.strip() + '\n'
        return text
    except Exception as e:
        return f"Error processing XML file: {e}"

def convert_ipynb_to_text(file_path):
    """
    Extracts text from a .ipynb file.
    """
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)
        text = ""
        for cell in data.get('cells', []):
            if cell.get('cell_type') == 'markdown':
                text += ''.join(cell.get('source', [])) + "\n\n"
            elif cell.get('cell_type') == 'code':
                text += ''.join(cell.get('source', [])) + "\n\n"
        return text if text.strip() else "Error: No text extracted from IPYNB."
    except Exception as e:
        return f"Error processing IPYNB file: {e}"