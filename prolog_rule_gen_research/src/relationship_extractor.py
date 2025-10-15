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

    def preprocess_sentence(self, sentence):
        """
        Normalize and structure complex sentences for better extraction.
        """
        # Handle both string and dictionary formats
        if isinstance(sentence, dict):
            # Extract actual sentence from dictionary
            content = sentence.get('content', '')
            # Remove unnecessary whitespace
            return ' '.join(content.split())
        else:
            # Remove unnecessary whitespace from string
            return ' '.join(sentence.split())

    def generate_extraction_prompt(self, sentence: str, is_rule: bool = False) -> str:
        """
        Generate prompt for extraction, with different formats for facts and rules.
        """
        if is_rule:
            # Special prompt for conditional rules that separates premise and conclusion
            return f"""Analyze this conditional biomedical rule and extract the premise (condition) and conclusion.
            Return ONLY a JSON array with premise and conclusion relationships.

            Input: "{sentence}"

            Required format:
            [
                {{
                    "premise": {{
                        "subject": "entity in the condition",
                        "predicate": "relationship in the condition",
                        "object": "target in the condition"
                    }},
                    "conclusion": {{
                        "subject": "entity affected by the condition",
                        "predicate": "resulting relationship",
                        "object": "resulting target"
                    }},
                    "context": "biological context",
                    "confidence": "high/medium/low based on explicitness",
                    "relationship_type": "direct/indirect/regulatory/temporal",
                    "is_rule": true
                }}
            ]

            Guidelines:
            1. Identify conditional keywords: "if", "when", "in the presence of", "depends on", etc.
            2. The premise is the condition part (e.g., "if X has Y")
            3. The conclusion is the result part (e.g., "then Z occurs")
            4. Create clear subject-predicate-object triples for both premise and conclusion
            5. Return valid JSON only, no other text
            """
        else:
            # Standard prompt for facts
            return f"""Analyze this biomedical fact and extract ALL relationships.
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
                    "relationship_type": "direct/indirect/regulatory/temporal",
                    "is_rule": false
                }}
            ]

            Guidelines:
            1. Include ONLY relationships explicitly stated
            2. Break complex pathways into steps
            3. Capture direct, non-conditional relationships
            4. Note biological contexts
            5. Assign confidence levels based on statement clarity
            6. Return valid JSON only, no other text
            """

    def extract_relationships(self, sentence, max_retries: int = 3) -> List[Dict]:
        """
        Extract relationships with error handling and validation.
        """
        # Handle the new dictionary format
        is_rule = False
        if isinstance(sentence, dict):
            content = sentence.get('content', '')
            is_rule = sentence.get('type', 'fact') == 'rule'
            preprocessed = self.preprocess_sentence(content)
        else:
            # Check if it has a type prefix like [FACT] or [RULE]
            import re
            fact_match = re.match(r'^\s*\[FACT\]\s*(.*)', sentence, re.IGNORECASE)
            rule_match = re.match(r'^\s*\[RULE\]\s*(.*)', sentence, re.IGNORECASE)
            
            if fact_match:
                preprocessed = self.preprocess_sentence(fact_match.group(1))
                is_rule = False
            elif rule_match:
                preprocessed = self.preprocess_sentence(rule_match.group(1))
                is_rule = True
            else:
                preprocessed = self.preprocess_sentence(sentence)
                is_rule = False
        
        # Print whether we're processing a fact or rule
        print(f"Processing {'RULE' if is_rule else 'FACT'}: {preprocessed[:80]}...")
        
        # Use the appropriate prompt based on whether this is a rule
        prompt = self.generate_extraction_prompt(preprocessed, is_rule=is_rule)
        
        for attempt in range(max_retries):
            try:
                if self.llm_call:
                    # Use the external LLM function (Gemini)
                    text = self.llm_call(prompt, max_length=500)
                    if text is None:
                        print(f"LLM call returned None for sentence: {preprocessed[:50]}...")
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
            # Check if this is a rule with premise and conclusion structure
            if 'premise' in rel and 'conclusion' in rel:
                # This is a structured rule
                score = self.calculate_rule_confidence_score(sentence_lower, rel)
                if score >= 0.5:  # Minimum confidence threshold
                    rel['confidence_score'] = score
                    rel['is_rule'] = True
                    
                    # Create a properly structured relationship that preserves rule format
                    # but can be integrated with the existing pipeline
                    formatted_rel = {
                        'subject': rel['conclusion'].get('subject', ''),
                        'predicate': rel['conclusion'].get('predicate', ''),
                        'object': rel['conclusion'].get('object', ''),
                        'context': f"IF {rel['premise'].get('subject', '')} {rel['premise'].get('predicate', '')} {rel['premise'].get('object', '')}",
                        'confidence_score': score,
                        'confidence': rel.get('confidence', 'medium'),
                        'relationship_type': rel.get('relationship_type', 'conditional'),
                        'is_rule': True,
                        'premise': rel['premise'],
                        'conclusion': rel['conclusion']
                    }
                    validated.append(formatted_rel)
            else:
                # Standard relationship
                score = self.calculate_confidence_score(sentence_lower, rel)
                if score >= 0.5:  # Minimum confidence threshold
                    rel['confidence_score'] = score
                    # Ensure is_rule is set (defaulting to False if not present)
                    rel['is_rule'] = rel.get('is_rule', False)
                    validated.append(rel)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_rels = []
        for rel in validated:
            if rel.get('is_rule', False):
                # For rules, use premise and conclusion in the key
                if 'premise' in rel and 'conclusion' in rel:
                    premise = rel['premise']
                    conclusion = rel['conclusion']
                    key = (
                        premise.get('subject', '').lower(), 
                        premise.get('predicate', '').lower(), 
                        premise.get('object', '').lower(),
                        conclusion.get('subject', '').lower(),
                        conclusion.get('predicate', '').lower(),
                        conclusion.get('object', '').lower()
                    )
                else:
                    # Fallback for rules without structured premise/conclusion
                    key = (rel['subject'].lower(), rel['predicate'].lower(), rel['object'].lower())
            else:
                # For facts, use standard subject-predicate-object
                key = (rel['subject'].lower(), rel['predicate'].lower(), rel['object'].lower())
                
            if key not in seen:
                seen.add(key)
                unique_rels.append(rel)
        
        return unique_rels

    def calculate_rule_confidence_score(self, sentence: str, relationship: Dict) -> float:
        """
        Calculate a confidence score for a rule relationship with premise and conclusion.
        """
        score = 0.0
        max_score = 1.0
        
        # Get premise and conclusion
        premise = relationship.get('premise', {})
        conclusion = relationship.get('conclusion', {})
        
        # Check 1: Premise completeness and presence in original text (0.3 max)
        premise_subj = premise.get('subject', '').lower()
        premise_pred = premise.get('predicate', '').lower()
        premise_obj = premise.get('object', '').lower()
        
        # Check premise subject presence
        if premise_subj and premise_subj in sentence:
            score += 0.1
            
        # Check premise predicate presence
        if premise_pred and any(word in sentence for word in premise_pred.split()):
            score += 0.1
            
        # Check premise object presence
        if premise_obj and premise_obj in sentence:
            score += 0.1
            
        # Check 2: Conclusion completeness and presence in original text (0.3 max)
        concl_subj = conclusion.get('subject', '').lower()
        concl_pred = conclusion.get('predicate', '').lower()
        concl_obj = conclusion.get('object', '').lower()
        
        # Check conclusion subject presence
        if concl_subj and concl_subj in sentence:
            score += 0.1
            
        # Check conclusion predicate presence
        if concl_pred and any(word in sentence for word in concl_pred.split()):
            score += 0.1
            
        # Check conclusion object presence
        if concl_obj and concl_obj in sentence:
            score += 0.1
            
        # Check 3: Conditional indicators (0.2 max)
        # Look for conditional keywords in the original sentence
        conditional_keywords = ['if', 'when', 'depends', 'requires', 'presence', 'condition', 'during']
        if any(keyword in sentence.lower() for keyword in conditional_keywords):
            score += 0.2
            
        # Check 4: Context relevance (0.1 max)
        context = relationship.get('context', '').lower()
        if context:
            # Check if the context contains biological terms
            flat_bio_terms = [term for category in self.biological_contexts.values() for term in category]
            if any(term in context for term in flat_bio_terms):
                score += 0.05
                
            # Check if the context appears in the original text
            if any(part in sentence for part in context.split()):
                score += 0.05
                
        # Check 5: Structure completeness (0.1 max)
        # Both premise and conclusion must have all fields
        if premise_subj and premise_pred and premise_obj and concl_subj and concl_pred and concl_obj:
            score += 0.1
            
        # Normalize the score to be between 0 and 1
        return round(min(score, max_score), 2)
        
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
    
    print(f"Using input file: {input_file}")
    print(f"Output will be saved to: {output_file}")
    
    process_sentences_file(input_file, output_file)