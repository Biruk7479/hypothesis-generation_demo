import re

def clean_and_filter_sentences(text):
    print("Starting text cleaning and filtering...")
    
    # Split into lines for initial filtering
    lines = text.split('\n')
    filtered_lines = []
    
    # Patterns to identify and remove non-essential content
    skip_patterns = [
        # References and citations
        r'^\s*\d+\.\s*[A-Z].*?et al\.',  # Numbered references
        r'^\s*\[[0-9,\-\s]+\]',  # Citation brackets
        r'^\s*References\s*$',  # References section header
        r'^\s*Bibliography\s*$',  # Bibliography header
        
        # Headers and footers
        r'^\s*Page\s+\d+',  # Page numbers
        r'^\s*(Abstract|ABSTRACT)\s*$',  # Abstract headers
        r'^\s*(Introduction|INTRODUCTION)\s*$',  # Section headers (standalone)
        r'^\s*(Methods|METHODS)\s*$',
        r'^\s*(Results|RESULTS)\s*$',
        r'^\s*(Discussion|DISCUSSION)\s*$',
        r'^\s*(Conclusion|CONCLUSIONS?)\s*$',
        r'^\s*\d+\.\s*(Introduction|Methods|Results|Discussion)',  # Numbered section headers
        
        # Metadata and administrative
        r'^\s*doi:',  # DOI lines
        r'^\s*http[s]?://',  # URLs
        r'^\s*www\.',  # Web addresses
        r'^\s*©.*?rights reserved',  # Copyright notices
        r'^\s*Received:.*?Accepted:',  # Submission dates
        r'^\s*(Keywords?:?|Key words?:?)',  # Keywords lines
        r'^\s*Corresponding author',  # Author correspondence
        r'^\s*Email:',  # Email addresses
        
        # Figure and table references (standalone)
        r'^\s*(Figure|Fig\.?|Table|Supplementary)\s+\d+',
        r'^\s*See (Figure|Fig\.?|Table)',
        
        # Acknowledgments and funding
        r'^\s*(Acknowledgments?|Funding|Grant)',
        r'^\s*This work was supported',
        r'^\s*The authors? (thank|acknowledge)',
        
        # Mathematical formulas (standalone)
        r'^\s*[=<>≤≥±∞∑∏∫]',  # Mathematical symbols at start
        r'^\s*\([0-9]+\)\s*$',  # Equation numbers
        
        # Very short or incomplete lines
        r'^\s*[a-z]{1,2}\s*$',  # Single letters
        r'^\s*\d+\s*$',  # Just numbers
        r'^\s*[\.,:;]\s*$',  # Just punctuation
    ]
    
    for line in lines:
        line = line.strip()
        
        # Skip empty lines
        if not line:
            continue
            
        # Skip lines matching any skip pattern
        if any(re.match(pattern, line, re.IGNORECASE) for pattern in skip_patterns):
            continue
            
        # Additional content-based filtering
        # Skip lines that are likely metadata or artifacts
        if (len(line) < 10 or  # Very short lines
            line.count('_') > 3 or  # Lines with many underscores (formatting)
            line.count('|') > 2 or  # Table separators
            line.startswith('*') or  # Bullet points without content
            line.startswith('-') and len(line) < 20 or  # Short dash lines
            line.isupper() and len(line) < 50 or  # Short all-caps lines (likely headers)
            re.match(r'^\s*[A-Z\s]{3,20}\s*$', line)):  # Short all-caps lines
            continue
            
        filtered_lines.append(line)
    
    # Rejoin and apply sentence-level filtering
    text = ' '.join(filtered_lines)
    
    # Additional text cleaning
    text = re.sub(r'-\n', '', text)  # Handle hyphenated line breaks
    text = re.sub(r'\s+', ' ', text)  # Normalize whitespace
    text = re.sub(r'\[\d+\]', '', text)  # Remove citation numbers [1], [2], etc.
    text = re.sub(r'\([^)]*?et al\..*?\)', '', text)  # Remove inline citations
    text = re.sub(r'Fig\.?\s*\d+[a-z]?', 'Figure', text)  # Normalize figure references
    text = re.sub(r'Table\s*\d+', 'Table', text)  # Normalize table references
    
    # Split into sentences and filter
    sentences = re.split(r'(?<=\.)\s+', text)
    filtered_sentences = []
    
    for sentence in sentences:
        sentence = sentence.strip()
        
        # Skip sentences that are likely not meaningful
        if (len(sentence.split()) < 5 or  # Too short
            len(sentence.split()) > 100 or  # Too long (likely formatting error)
            sentence.count('(') != sentence.count(')') or  # Unbalanced parentheses
            sentence.count('[') != sentence.count(']') or  # Unbalanced brackets
            not re.search(r'[a-zA-Z]', sentence) or  # No letters
            sentence.count('.') > 5):  # Too many periods (likely formatting error)
            continue
            
        # Must end with proper punctuation for complete sentences
        if sentence.endswith(('.', '!', '?', ':')):
            filtered_sentences.append(sentence)
    
    cleaned_text = ' '.join(filtered_sentences)
    
    print(f"Text cleaning complete. Original length: {len(text)} chars, Cleaned length: {len(cleaned_text)} chars")
    print(f"Removed {len(lines) - len(filtered_sentences)} lines/sentences")
    
    return cleaned_text

def improved_paragraph_split(text, max_chunk_length=1000):
    print("Starting paragraph splitting...")
    
    # First clean and filter the text
    cleaned_text = clean_and_filter_sentences(text)
    
    if not cleaned_text.strip():
        print("No meaningful content found after cleaning.")
        return []
    
    print(f"Cleaned text sample (first 300 chars): {cleaned_text[:300]}...")

    # Split into sentences first
    sentences = re.split(r'(?<=\.)\s+', cleaned_text)
    sentences = [s.strip() for s in sentences if s.strip()]
    
    # Group sentences into chunks based on content similarity and length
    chunks = []
    current_chunk = ''
    
    for sentence in sentences:
        # Check if adding this sentence would exceed max length
        if len(current_chunk) + len(sentence) + 1 <= max_chunk_length:
            current_chunk += sentence + ' '
        else:
            # Save current chunk if it has content
            if current_chunk.strip():
                chunks.append(current_chunk.strip())
            current_chunk = sentence + ' '
    
    # Add the last chunk if it has content
    if current_chunk.strip():
        chunks.append(current_chunk.strip())
    
    # Final quality check - remove chunks that are too short or likely noise
    quality_chunks = []
    for chunk in chunks:
        # Must have at least 2 sentences or be substantial
        sentence_count = chunk.count('.') + chunk.count('!') + chunk.count('?')
        word_count = len(chunk.split())
        
        if (sentence_count >= 2 or word_count >= 20) and word_count >= 10:
            quality_chunks.append(chunk)
        else:
            print(f"Filtered out low-quality chunk: {chunk[:100]}...")
    
    print(f"Created {len(quality_chunks)} high-quality chunks from {len(sentences)} sentences")
    if quality_chunks:
        print(f"Sample chunk (first 150 chars): {quality_chunks[0][:150]}...")
    
    return quality_chunks

# def extract_gene_related_knowledge_elements(chunk, llm_call, index=0, total=1):
#     print(f"Processing chunk {index + 1} of {total}...")
#     clean_chunk = ' '.join(chunk.split())
    
#     prompt = f"""Extract gene-related knowledge statements from this research text. Focus ONLY on statements about genes and their relationships to phenotypes, expression, pathways, diseases, and mutations.

# Text: "{clean_chunk}"

# Extract statements that describe:

# 1.  **Factual Assertions about Genes**: Direct statements of fact about a gene's role, nature, or classification.
#     *   *Example*: "GATA3 is a master regulator."
#     *   *Example*: "OVOL1 is a transcription factor involved in epithelial cell differentiation."

# 2.  **Causal & Functional Relationships**: How a gene affects or is affected by other biological entities. This includes regulation, expression, and modulation.
#     *   *Example*: "GATA3 modulates the expression and production of type 2 cytokines."
#     *   *Example*: "OVOL1 regulates the expression of FLG."
#     *   *Example*: "IRF1 is upregulated by rhinovirus (RV) in epithelial cells."

# 3.  **Conditional Statements**: If-then or condition-dependent statements involving genes.
#     *   *Example*: "If the SNP is an eQTL for that gene, the causal variant acts on the phenotype."
#     *   *Example*: "This gene plays a role in asthma through epigenetic modifications."

# 4.  **Gene-Disease/Phenotype Associations**: Direct links between a gene and a disease, trait, or phenotype.
#     *   *Example*: "GATA3 is a candidate risk gene for COA."
#     *   *Example*: "Immune disease risk variants regulate gene expression dynamics."

# REQUIREMENTS:
# -   **Prioritize statements with specific gene names** (e.g., GATA3, OVOL1, IRF1, BACH2).
# -   Return each complete statement on a separate line.
# -   Use the exact wording from the source text.
# -   Focus on relationships, functions, and factual descriptions.
# -   Exclude general statements about genetics or methods unless they describe a specific, rule-like mechanism.
# -   If no relevant statements are found, return 'NONE'.

# Reject sentences that are:
# - Titles or section headers
# - Incomplete phrases or fragments
# - General statements without specific relationships
# - Methodology descriptions
# - References or citations

# Gene-Related Knowledge Elements:"""
    
#     try:
#         response = llm_call(prompt)
#         if response and response.strip() != 'NONE':
#             # Split response into individual claims
#             potential_claims = [c.strip() for c in response.split('\n') if c.strip()]
            
#             # Filter and clean claims
#             verified_claims = []
#             for claim in potential_claims:
#                 # Skip introductory phrases and numbering
#                 if claim.startswith(('Sure!', 'Here are', 'Note:', 'NONE', 'Example:', 'Examples:')):
#                     continue
                
#                 # Remove numbering and clean up the gene-related knowledge element
#                 clean_grke = re.sub(r'^\d+\.\s*', '', claim)  # Remove "1. ", "2. ", etc.
#                 clean_grke = re.sub(r'^["\']|["\']$', '', clean_grke)  # Remove surrounding quotes
#                 clean_grke = clean_grke.strip()
                
#                 # Skip empty or very short statements
#                 if len(clean_grke.split()) < 5:
#                     continue
                
#                 # Check if it contains gene-related keywords
#                 gene_keywords = ['gene', 'genes', 'genetic', 'genotype', 'gene expression', 'expression', 
#                                'mutation', 'mutations', 'mutant', 'allele', 'alleles', 'locus', 'loci', 'transcript',
#                                'transcription', 'regulation', 'regulatory', 'promoter', 'enhancer']
                
#                 relationship_keywords = ['affects', 'causes', 'leads to', 'characterizes', 'associates',
#                                        'regulates', 'controls', 'influences', 'modulates', 'correlates',
#                                        'predicts', 'upregulated', 'downregulated', 'overexpressed']
                
#                 phenotype_keywords = ['phenotype', 'phenotypes', 'trait', 'traits', 'disease', 'disorder',
#                                     'syndrome', 'pathology', 'symptoms', 'manifestation']
                
#                 # Check for specific gene mentions (common patterns)
                
#                 gene_patterns = [
#                     r'\b[A-Z][A-Z0-9]{2,}\b',  # Gene symbols like TP53, BRCA1, etc.
#                     r'\bensg\d+\b',  # Ensembl gene IDs like ENSG00000141510
#                     r'\b[a-z]{3,}\d+\b',  # Gene names like brca1, tp53, etc.
#                     r'\b[A-Z]{1,2}\d+[A-Z]?\b',  # Gene names like P53, H3K4, etc.
#                     r'\bgene\([^)]+\)',  # gene(something) format
#                     r'\bsnp\([^)]+\)',   # snp(something) format
#                 ]
                
#                 has_specific_gene = any(re.search(pattern, clean_grke, re.IGNORECASE) for pattern in gene_patterns)
#                 has_gene_content = any(keyword.lower() in clean_grke.lower() for keyword in gene_keywords)
#                 has_relationship = any(keyword.lower() in clean_grke.lower() for keyword in relationship_keywords)
#                 has_phenotype_content = any(keyword.lower() in clean_grke.lower() for keyword in phenotype_keywords)
                
#                 # Must have gene content OR specific gene mention, AND either a relationship or phenotype reference
#                 if (has_gene_content or has_specific_gene) and (has_relationship or has_phenotype_content):
#                     # More flexible verification - check if key parts exist in the chunk
#                     grke_words = set(clean_grke.lower().split())
#                     chunk_words = set(clean_chunk.lower().split())
                    
#                     # Check if at least 60% of GRKE words are present in the chunk
#                     overlap = len(grke_words.intersection(chunk_words))
#                     if overlap / len(grke_words) >= 0.6:
#                         verified_claims.append(clean_grke)
#                         if has_specific_gene:
#                             print(f"Verified GRKE (specific gene): {clean_grke}")
#                         else:
#                             print(f"Verified GRKE (general): {clean_grke}")
#                     else:
#                         print(f"Rejected unverified GRKE: {claim}")
#                 else:
#                     print(f"Rejected non-gene-related statement: {claim}")
            
#             print(f"Chunk {index + 1}: {len(verified_claims)} gene-related knowledge elements extracted")
#             print(f"Verified GRKEs: {verified_claims}")
#             return verified_claims
            
#     except Exception as e:
#         print(f"Error processing chunk: {e}")
    
#     return []



def extract_gene_related_knowledge_elements(chunk, llm_call, chunk_idx, total_chunks):
    
    print(f"Processing chunk {chunk_idx + 1} of {total_chunks}...")
    
    # Clean the chunk
    clean_chunk = ' '.join(chunk.split())
    
    # Debug: Show chunk preview
    print(f"Chunk content preview: '{clean_chunk[:100]}...'")
    
    # Prompt designed to clearly distinguish facts from rules
    prompt = f"""Extract biological knowledge from the text below for Prolog programming. CLASSIFY each statement as either a FACT or a RULE.

Text: "{clean_chunk}"

For each relevant sentence:
1. If it's a direct statement without conditions, mark it as [FACT]
2. If it contains a condition (if/when/depends on), mark it as [RULE]

EXAMPLES:
[FACT] GATA3 is a transcription factor.
[FACT] OVOL1 regulates FLG expression.
[RULE] IRF1 expression increases if cells are exposed to interferon.
[RULE] TP53 induces apoptosis when DNA damage is detected.
[RULE] If APOE has the epsilon4 allele, it increases Alzheimer's risk.

REQUIREMENTS:
- ONLY include statements with specific gene names (like GATA3, TP53, APOE)
- Each line must start with either [FACT] or [RULE]
- For [RULE] statements, ensure the condition is clearly stated
- If no valid statements found, return 'NONE'

Extracted Knowledge:"""

    try:
        response = llm_call(prompt)
        
        # Debug: Show raw LLM response
        print(f"\n=== LLM Raw Response for Chunk {chunk_idx + 1} ===")
        print(f"Response length: {len(response) if response else 0} chars")
        print(f"First 500 chars: {response[:500] if response else 'EMPTY'}")
        print("=" * 60)
        
        # Debug: Show LLM response status
        if not response or response.strip().upper() == 'NONE':
            print(f"LLM returned 'NONE' or empty response")
            return []
        
        # Parse response - be more flexible with formatting
        lines = [line.strip() for line in response.split('\n') if line.strip()]
        
        # Clean up common LLM response artifacts
        cleaned_lines = []
        for line in lines:
            # Skip meta-commentary from LLM
            if any(skip in line.lower() for skip in ['here are', 'here is', 'note:', 'example:', 'type a', 'type b', 'facts:', 'conditionals:']):
                continue
            # Remove common prefixes and bullets
            line = re.sub(r'^[\*\-\•\d+\.\)\]]+\s*', '', line)
            line = line.strip()
            if line and line.upper() != 'NONE':
                cleaned_lines.append(line)
        
        # Debug: Show potential claims count
        print(f"LLM returned {len(lines)} lines, {len(cleaned_lines)} after cleaning for chunk {chunk_idx + 1}")
        if cleaned_lines:
            print(f"Sample cleaned line: {cleaned_lines[0][:100]}...")
        
        # Filter and verify
        verified = []
        for line in cleaned_lines:
            
            if not line or line.upper() == 'NONE':
                continue
            
            # Enhanced validation checks using pattern-based approach
            line_lower = line.lower()
            
            # Check 1: Minimum and maximum length
            word_count = len(line.split())
            if word_count < 5 or word_count > 60:  # Relaxed from 8-50 to 5-60
                print(f"Rejected (length {word_count} words): {line[:80]}...")
                continue
            
            # Check 2: Must contain specific gene pattern (gene symbols: 2+ uppercase letters/numbers)
            # This catches GATA3, IRF1, TP53, BRCA1, APOE, FLG, etc.
            # Also look for common gene name patterns
            gene_patterns = [
                r'\b[A-Z][A-Z0-9]{1,}\b',  # 2+ uppercase letters/numbers (APOE, TP53, GATA3)
                r'\b[A-Z]{2,}\d+\b',  # Letters then numbers (IL6, TNF1)
                r'\bgene\b',  # Explicit mention of "gene"
            ]
            has_specific_gene = any(re.search(pattern, line) for pattern in gene_patterns)
            
            # Check 3: Must have a reasonable sentence structure
            # Check that it's not just a noun phrase - should have some action or relation
            # Simple heuristic: if it has multiple words and at least one non-gene word, it's likely a sentence
            words = line.split()
            has_reasonable_structure = (
                len(words) >= 3 and  # At least 3 words (subject, verb/relation, object)
                not all(w[0].isupper() for w in words if len(w) > 1)  # Not all uppercase (not just gene names)
            )
            
            # Check 4: Must NOT contain problematic formatting patterns
            problematic_patterns = [
                r'\.\.\.+',  # Multiple ellipsis
                r'\[[\d,\s-]+\]',  # Citation brackets [1,2,3]
                r':\s*$',  # Ends with colon (likely incomplete)
                r'\b(MPRA|eQTL|SNP|CRE)\s*:',  # Abbreviations followed by colon
                r'\([^)]{50,}\)',  # Very long parenthetical (likely citation)
            ]
            has_formatting_issues = any(re.search(pattern, line) for pattern in problematic_patterns)
            
            # Check 5: Must have balanced punctuation
            has_balanced_parens = line.count('(') == line.count(')')
            has_balanced_brackets = line.count('[') == line.count(']')
            
            # Check 6: Verify content overlap with source chunk (must be grounded in text)
            # Lower threshold to 30% to be more lenient with LLM paraphrasing
            line_words = set(w.lower() for w in re.findall(r'\b\w+\b', line))
            chunk_words = set(w.lower() for w in re.findall(r'\b\w+\b', clean_chunk))
            overlap = len(line_words & chunk_words) / len(line_words) if line_words else 0
            
            # Final validation: Apply all checks
            validation_results = {
                'has_specific_gene': has_specific_gene,
                'has_reasonable_structure': has_reasonable_structure,
                'no_formatting_issues': not has_formatting_issues,
                'balanced_punctuation': has_balanced_parens and has_balanced_brackets,
                'grounded_in_text': overlap >= 0.3  # Lowered from 0.4 to 0.3
            }
            
            # Statement must pass all checks
            if all(validation_results.values()):
                # Extract type (FACT/RULE) from the line
                fact_match = re.match(r'^\s*\[FACT\]\s*(.*)', line, re.IGNORECASE)
                rule_match = re.match(r'^\s*\[RULE\]\s*(.*)', line, re.IGNORECASE)
                
                if fact_match:
                    statement_type = 'fact'
                    content = fact_match.group(1).strip()
                    print(f"✓ Verified FACT: {content[:80]}...")
                elif rule_match:
                    statement_type = 'rule'
                    content = rule_match.group(1).strip()
                    print(f"✓ Verified RULE: {content[:80]}...")
                else:
                    # If no type prefix, default to fact
                    statement_type = 'fact'
                    content = line
                    print(f"✓ Verified (unclassified): {content[:80]}...")
                
                # Store both type and content
                verified.append({
                    'type': statement_type,
                    'content': content
                })
            else:
                # Report which checks failed
                failed_checks = [k for k, v in validation_results.items() if not v]
                print(f"✗ Rejected ({', '.join(failed_checks)}): {line[:80]}...")
        
        print(f"Chunk {chunk_idx + 1}: {len(verified)} gene-related knowledge elements extracted")
        if verified:
            facts = [item for item in verified if item['type'] == 'fact']
            rules = [item for item in verified if item['type'] == 'rule']
            print(f"Extracted {len(facts)} facts and {len(rules)} rules")
            if facts:
                print(f"Sample fact: {facts[0]['content'][:100]}...")
            if rules:
                print(f"Sample rule: {rules[0]['content'][:100]}...")
        else:
            print(f"⚠️ No statements passed validation. Check LLM response format and validation rules.")
        
        return verified
        
    except Exception as e:
        print(f"Error processing chunk: {e}")
        return []
