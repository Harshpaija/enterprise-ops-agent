import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import glob
import fitz  # PyMuPDF
from app.db.qdrant import init_qdrant_collection, upsert_documents

DOCS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "raw_docs")

VENDOR_FILENAME_MAP = {
    "apex_logistics_sla.pdf": "Apex Logistics",
    "swiftfreight_sla.pdf": "SwiftFreight",
    "novasupply_sla.pdf": "NovaSupply",
    "zenith_cargo_sla.pdf": "Zenith Cargo",
    "metrohaul_sla.pdf": "MetroHaul"
}


def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> list[str]:
    clean_text = " ".join(text.split())
    if len(clean_text) <= chunk_size:
        return [clean_text] if clean_text else []

    chunks = []
    start = 0
    while start < len(clean_text):
        end = start + chunk_size
        chunk = clean_text[start:end]
        if chunk.strip():
            chunks.append(chunk.strip())
        start += (chunk_size - overlap)
    return chunks


def index_all_contracts(docs_dir: str = DOCS_DIR) -> int:
    init_qdrant_collection()
    pdf_paths = glob.glob(os.path.join(docs_dir, "*.pdf"))
    if not pdf_paths:
        print(f"No PDF files found in {docs_dir}. Please run data/generate_docs.py first.")
        return 0

    all_chunks = []
    point_id = 1

    for pdf_path in pdf_paths:
        filename = os.path.basename(pdf_path)
        vendor_name = VENDOR_FILENAME_MAP.get(filename, filename.replace("_sla.pdf", "").replace("_", " ").title())
        doc = fitz.open(pdf_path)
        print(f"Indexing {filename} ({vendor_name}) - {len(doc)} pages...")

        for page_idx in range(len(doc)):
            page = doc[page_idx]
            page_text = page.get_text("text")
            page_number = page_idx + 1

            chunks = chunk_text(page_text, chunk_size=500, overlap=80)
            for chunk_idx, chunk in enumerate(chunks):
                all_chunks.append({
                    "id": point_id,
                    "text": chunk,
                    "source_doc": filename,
                    "vendor_name": vendor_name,
                    "page_number": page_number,
                    "chunk_index": chunk_idx
                })
                point_id += 1

    total_upserted = upsert_documents(all_chunks)
    print(f"Successfully indexed {total_upserted} chunks into Qdrant.")
    return total_upserted


if __name__ == "__main__":
    index_all_contracts()
