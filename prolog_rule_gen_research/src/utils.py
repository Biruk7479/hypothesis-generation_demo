import re

def improved_paragraph_split(text, max_chunk_length=1000):
    """
    Splits text into paragraphs/chunks, handling document artifacts and ensuring chunks are not too long for LLM processing.
    Args:
        text (str): Raw text from the document.
        max_chunk_length (int): Maximum character length for each chunk.
    Returns:
        list: List of paragraphs/chunks.
    """
    print("Starting paragraph splitting...")
    # Log raw text for debugging
    print(f"Raw text sample (first 500 chars): {text[:500]}...")

    # Replace multiple newlines and clean up artifacts
    text = re.sub(r'-\n', '', text)  # Handle hyphenated line breaks
    text = re.sub(r'\n\s*\n+', '\n\n', text)  # Normalize multiple newlines
    text = re.sub(r'\n(?![A-Z0-9])', ' ', text)  # Merge lines within paragraphs
    text = re.sub(r'\s+', ' ', text)  # Normalize spaces

    # Split into paragraphs
    paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
    # Filter out very short paragraphs (likely headers/footers) and specific metadata
    paragraphs = [p for p in paragraphs if len(p.split()) >= 3 and not p.startswith(('doi:', 'http', 'Page'))]

    # Further split long paragraphs into chunks if exceeding max length
    chunks = []
    for p in paragraphs:
        if len(p) > max_chunk_length:
            # Split long paragraph into smaller chunks
            sentences = re.split(r'(?<=\.)\s+', p)
            current_chunk = ''
            for sentence in sentences:
                if len(current_chunk) + len(sentence) <= max_chunk_length:
                    current_chunk += sentence + ' '
                else:
                    chunks.append(current_chunk.strip())
                    current_chunk = sentence + ' '
            if current_chunk:
                chunks.append(current_chunk.strip())
        else:
            chunks.append(p)

    # Log extracted chunks
    print(f"Extracted {len(chunks)} chunks. Sample (first 100 chars): {chunks[0][:100] if chunks else 'None'}...")
    return chunks

def extract_claims(chunk, llm_call, index, total):
    """
    Extracts sentences containing scientific claims from a chunk (paragraph).
    Args:
        chunk (str): The chunk to analyze.
        llm_call (function): Function to call the LLM.
        index (int): Current chunk index (for progress tracking).
        total (int): Total number of chunks (for progress tracking).
    Returns:
        list: List of claim sentences from the chunk.
    """
    print(f"Processing chunk {index + 1} of {total}...")
    prompt = f"""
    Extract all sentences from the following chunk of a biomedical research paper that contain scientific claims or key findings (results, hypotheses, or conclusions from the study). Return them as a comma-separated list. If no claims, return 'NONE'.

    Chunk: "{chunk}"
    """
    output = llm_call(prompt, max_length=300)
    if isinstance(output, str) and output.strip() != 'NONE':
        claims = [claim.strip() for claim in output.split(',') if claim.strip()]
    else:
        claims = []
    print(f"Chunk {index + 1}: {len(claims)} claims extracted")
    print(f"Claims: {claims}")
    return claims