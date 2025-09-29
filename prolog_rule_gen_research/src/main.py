# Dependencies: pip install pypdf2 python-docx pymupdf tqdm ollama
# Note: Ensure Ollama is installed and 'llama2:7b' is pulled (run 'ollama pull llama2:7b').
# In Colab, you may need to tunnel a local Ollama server using ngrok or run this on a local machine.

import sys
from tqdm import tqdm
from converter import convert_to_text
from llm_handler import initialize_llm
from utils import improved_paragraph_split, extract_claims

def main(file_path):
    """
    Main function to process a file, extract text, split into chunks, and detect scientific claims.
    Args:
        file_path (str): Path to the input file (.pdf, .docx, .xml, or .ipynb).
    """
    print(f"Starting processing for file: {file_path}")

    # Initialize LLM (Ollama with Llama2:7B)
    print("Initializing LLM...")
    llm_call = initialize_llm(hf_token=None)
    if llm_call is None:
        print("Failed to initialize LLM. Exiting.")
        return

    print("LLM initialized.")

    # Load and process the file to text
    print("Converting file to text...")
    text = convert_to_text(file_path)
    if "Error" in text or "Unsupported" in text:
        print(text)
        return

    print("File conversion completed.")

    # Split text into chunks (paragraphs, with sub-splitting for long ones)
    chunks = improved_paragraph_split(text)

    # Extract claims from chunks
    print("Extracting claims from chunks...")
    claim_sentences = []
    for i, chunk in tqdm(enumerate(chunks), total=len(chunks), desc="Processing chunks"):
        claims = extract_claims(chunk, llm_call, i, len(chunks))
        for claim in claims:
            claim_sentences.append((chunk, claim))

    # Output results
    print("\nDetected claim sentences for knowledge graph generation:")
    if claim_sentences:
        for chunk, sent in claim_sentences:
            print(f"- Sentence: {sent}\n  (From chunk: {chunk[:100]}...)")
    else:
        print("No claim sentences detected.")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python main.py <file_path>")
        sys.exit(1)
    main(sys.argv[1])