from typing import List, Dict, Tuple
import json
import requests

class RelationshipExtractor:
    def __init__(self, llm_call=None):
        self.llm_call = llm_call
        self.biological_contexts = {
            'cellular': ['cell', 'membrane', 'nucleus', 'cytoplasm', 'organelle'],
            'molecular': ['protein', 'gene', 'enzyme', 'receptor', 'molecule'],
            'physiological': ['tissue', 'organ', 'system', 'body', 'blood'],
            'pathway': ['cascade', 'signaling', 'pathway', 'mechanism', 'process'],
            'condition': ['disease', 'disorder', 'syndrome', 'condition', 'state']
        }

    def preprocess_sentence(self, sentence: str) -> str:
        """
        Normalize and structure complex sentences for better extraction.
        """
        # Remove unnecessary whitespace
        sentence = ' '.join(sentence.split())
        
        return sentence

    def generate_extraction_prompt(self, sentence: str) -> str:
 
        return f"""Analyze this biomedical sentence and extract ALL relationships.
        Return ONLY a JSON array of relationships.

        Input: "{sentence}"

        Required format:
        [
            {{
                "subject": "entity initiating the action",
                "predicate": "specific type of interaction",
                "object": "entity receiving the action",
                "context": "biological context or condition",
                "confidence": "high/medium/low based on explicitness",
                "relationship_type": "direct/indirect/regulatory/temporal"
            }}
        ]

        Guidelines:
        1. Include ONLY relationships explicitly stated
        2. Break complex pathways into steps
        3. Capture temporal and conditional relationships
        4. Note biological contexts and conditions
        5. Assign confidence levels based on statement clarity
        6. Return valid JSON only, no other text
        """

    def extract_relationships(self, sentence: str, max_retries: int = 3) -> List[Dict]:
        """
        Extract relationships with error handling and validation.
        """
        preprocessed = self.preprocess_sentence(sentence)
        prompt = self.generate_extraction_prompt(preprocessed)
        
        for attempt in range(max_retries):
            try:
                if self.llm_call:
                    # Use the external LLM function (Gemini)
                    text = self.llm_call(prompt, max_length=500)
                    if text is None:
                        print(f"LLM call returned None for sentence: {sentence[:50]}...")
                        continue
                    print(f"LLM response: {text[:100]}...")  # Debug: print first 100 chars
                else:
                    # Fallback to local Ollama (commented out for now)
                    print("No LLM function provided and local Ollama not available")
                    return []
                
                # Find the JSON array in the response
                start = text.find('[')
                end = text.rfind(']') + 1
                
                if start != -1 and end != -1:
                    relationships = json.loads(text[start:end])
                    return self.validate_and_score_relationships(preprocessed, relationships)

            # try:
            #       response = requests.post(
            #         'http://localhost:11434/api/generate',
            #         json={
            #             'model': 'phi',
            #             'prompt': prompt,
            #             'stream': False
            #         }
            #     )
                
            #     if response.status_code == 200:
            #         result = response.json()
            #         # Find the JSON array in the response
            #         text = result['response'].strip()
            #         start = text.find('[')
            #         end = text.rfind(']') + 1
                    
            #         if start != -1 and end != -1:
            #             relationships = json.loads(text[start:end])
            #             return self.validate_and_score_relationships(preprocessed, relationships)
                        

            except Exception as e:
                print(f"Attempt {attempt + 1} failed: {str(e)}")
                
        return []

    def validate_and_score_relationships(self, sentence: str, relationships: List[Dict]) -> List[Dict]:
        """
        Validate relationships and assign confidence scores.
        """
        validated = []
        sentence_lower = sentence.lower()
        
        for rel in relationships:
            score = self.calculate_confidence_score(sentence_lower, rel)
            if score >= 0.5:  # Minimum confidence threshold
                rel['confidence_score'] = score
                validated.append(rel)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_rels = []
        for rel in validated:
            key = (rel['subject'].lower(), rel['predicate'].lower(), rel['object'].lower())
            if key not in seen:
                seen.add(key)
                unique_rels.append(rel)
        
        return unique_rels

    def calculate_confidence_score(self, sentence: str, relationship: Dict) -> float:
        """
        Calculate a confidence score for a relationship based on multiple factors.
        """
        score = 0.0
        
        # Check subject and object presence (0.4 max)
        if relationship['subject'].lower() in sentence:
            score += 0.2
        if relationship['object'].lower() in sentence:
            score += 0.2
            
        # Check predicate validity (0.3 max)
        if relationship['predicate'].lower() in sentence:
            score += 0.3
        
        # Check context relevance (0.2 max)
        context = relationship['context'].lower()
        for context_type, terms in self.biological_contexts.items():
            if any(term in context for term in terms):
                score += 0.2
                break
        
        # Check relationship completeness (0.1 max)
        if all(key in relationship and relationship[key].strip() 
               for key in ['subject', 'predicate', 'object', 'context']):
            score += 0.1
            
        return round(score, 2)

def process_sentences_file(input_file: str, output_file: str):
    """
    Process sentences and extract relationships with improved handling.
    """
    extractor = RelationshipExtractor()
    all_relationships = []
    
    # Read sentences
    with open(input_file, 'r') as f:
        sentences = [line.strip() for line in f if line.strip()]
    
    print(f"Processing {len(sentences)} sentences...")
    
    for i, sentence in enumerate(sentences, 1):
        print(f"\nSentence {i}/{len(sentences)}:")
        print(f"Input: {sentence}")
        
        relationships = extractor.extract_relationships(sentence)
        
        if relationships:
            print(f"✓ Extracted {len(relationships)} validated relationships:")
            for rel in relationships:
                confidence = rel.get('confidence_score', 0)
                print(f"  • [{confidence:.2f}] {rel['subject']} {rel['predicate']} {rel['object']}"
                      f" ({rel['context']})")
            all_relationships.extend(relationships)
        else:
            print("× No valid relationships extracted")
    
    # Save results
    with open(output_file, 'w') as f:
        json.dump(all_relationships, f, indent=2)
    
    print(f"\nTotal: Extracted {len(all_relationships)} relationships and saved to {output_file}")
    return all_relationships

if __name__ == '__main__':
    # Get the absolute path to the data directory
    import os
    current_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(os.path.dirname(current_dir), 'data')
    
    input_file = os.path.join(data_dir, 'sentences.txt')
    output_file = os.path.join(data_dir, 'relationships.json')
    
    process_sentences_file(input_file, output_file)