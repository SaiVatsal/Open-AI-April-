import os
import base64
from pypdf import PdfReader

class FileReader:
    def __init__(self):
        pass

    def log(self, msg):
        print(f"[FileReader] {msg}")

    def read_file(self, filepath):
        """
        Determines file type and reads content.
        Returns a dict: {"type": "text/image/pdf", "content": ... , "filename": ...}
        """
        if not os.path.exists(filepath):
            return {"error": "File does not exist."}

        filename = os.path.basename(filepath)
        ext = os.path.splitext(filename)[1].lower()

        if ext in [".png", ".jpg", ".jpeg", ".webp"]:
            # Image: return base64 encoded data
            try:
                base64_data = self.encode_image_to_base64(filepath)
                return {
                    "type": "image",
                    "content": base64_data,
                    "filepath": filepath,
                    "filename": filename
                }
            except Exception as e:
                return {"error": f"Failed to read image: {e}"}

        elif ext == ".pdf":
            # PDF: extract text
            try:
                text = self.extract_pdf_text(filepath)
                return {
                    "type": "pdf",
                    "content": text,
                    "filepath": filepath,
                    "filename": filename
                }
            except Exception as e:
                return {"error": f"Failed to parse PDF: {e}"}
                
        else:
            # Assume text/code files
            try:
                with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
                # Limit length to avoid blowing up context window
                max_chars = 15000
                if len(text) > max_chars:
                    text = text[:max_chars] + "\n\n[Content truncated due to length...]"
                return {
                    "type": "text",
                    "content": text,
                    "filepath": filepath,
                    "filename": filename
                }
            except Exception as e:
                return {"error": f"Failed to read text file: {e}"}

    def encode_image_to_base64(self, filepath):
        with open(filepath, "rb") as image_file:
            encoded_bytes = base64.b64encode(image_file.read())
            return encoded_bytes.decode("utf-8")

    def extract_pdf_text(self, filepath, max_pages=15):
        reader = PdfReader(filepath)
        text_list = []
        
        total_pages = len(reader.pages)
        pages_to_read = min(total_pages, max_pages)
        
        self.log(f"Reading {pages_to_read} of {total_pages} pages from PDF: {filepath}")
        
        for i in range(pages_to_read):
            page = reader.pages[i]
            text_list.append(page.extract_text() or "")
            
        full_text = "\n\n--- Page {} ---\n\n".join(text_list)
        # Format the page splits
        formatted_text = ""
        for idx, page_content in enumerate(text_list):
            formatted_text += f"\n--- Page {idx+1} ---\n{page_content}"
            
        if total_pages > max_pages:
            formatted_text += f"\n\n--- Truncated: PDF has {total_pages} total pages, read limit is {max_pages} pages ---"
            
        return formatted_text

file_reader = FileReader()
