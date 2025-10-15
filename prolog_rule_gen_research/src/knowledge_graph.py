from typing import Dict, List, Set, Tuple
import json
import re
from collections import defaultdict
import networkx as nx
from datetime import datetime

class KnowledgeGraph:
    """
    Knowledge Graph for representing biological relationships and generating Prolog rules.
    """

    def __init__(self):
        self.graph = nx.DiGraph()
        self.entities = set()
        self.relationships = []
        self.entity_types = defaultdict(set)  # entity -> set of types
        self.prolog_rules = []  # Store proper Prolog rules (head :- body)

    def add_relationship(self, relationship: Dict):
        """
        Add a relationship to the knowledge graph.
        """
        subject = relationship.get('subject', '').strip()
        predicate = relationship.get('predicate', '').strip()
        obj = relationship.get('object', '').strip()
        context = relationship.get('context', '').strip()
        confidence = relationship.get('confidence_score', 1.0)
        is_rule = relationship.get('is_rule', False)
        
        # If this is a rule with premise and conclusion, process it properly
        if is_rule and ('premise' in relationship or 'conclusion' in relationship):
            self._process_structured_rule(relationship)
            return
        
        # Legacy rule handling (fallback)
        if is_rule and context:
            self._process_rule(subject, predicate, obj, context)
            return

        if not all([subject, predicate, obj]):
            return  # Skip incomplete relationships

        # Add nodes
        self.graph.add_node(subject, type=self._infer_entity_type(subject))
        self.graph.add_node(obj, type=self._infer_entity_type(obj))

        # Add edge with properties
        self.graph.add_edge(subject, obj,
                          predicate=predicate,
                          context=context,
                          confidence=confidence,
                          relationship_type=relationship.get('relationship_type', 'direct'))

        # Track entities and relationships
        self.entities.add(subject)
        self.entities.add(obj)
        self.relationships.append(relationship)

        # Update entity types
        self.entity_types[subject].add(self._infer_entity_type(subject))
        self.entity_types[obj].add(self._infer_entity_type(obj))

    def _process_structured_rule(self, relationship: Dict):
        """
        Process a rule with structured premise and conclusion fields.
        
        This creates a proper Prolog rule in the format: head :- body.
        Where head is derived from the conclusion and body from the premise.
        """
        # Extract premise and conclusion
        premise = relationship.get('premise', {})
        conclusion = relationship.get('conclusion', {})
        
        if not premise or not conclusion:
            # Fallback to old rule processing if premise/conclusion are missing
            subject = relationship.get('subject', '').strip()
            predicate = relationship.get('predicate', '').strip()
            obj = relationship.get('object', '').strip()
            context = relationship.get('context', '').strip()
            self._process_rule(subject, predicate, obj, context)
            return
            
        # Extract premise components
        prem_subj = premise.get('subject', '').strip()
        prem_pred = premise.get('predicate', '').strip()
        prem_obj = premise.get('object', '').strip()
        
        # Extract conclusion components
        conc_subj = conclusion.get('subject', '').strip()
        conc_pred = conclusion.get('predicate', '').strip()
        conc_obj = conclusion.get('object', '').strip()
        
        # Skip if missing essential components
        if not all([prem_subj, prem_pred, prem_obj, conc_subj, conc_pred, conc_obj]):
            print(f"Incomplete rule structure, missing components: {relationship}")
            return
            
        # Create Prolog-friendly predicate names from the actual predicates
        prem_pred_norm = self._normalize_for_prolog(prem_pred)
        conc_pred_norm = self._normalize_for_prolog(conc_pred)
        
        # Normalize entities for Prolog
        prem_subj_norm = self._normalize_for_prolog(prem_subj)
        prem_obj_norm = self._normalize_for_prolog(prem_obj)
        conc_subj_norm = self._normalize_for_prolog(conc_subj)
        conc_obj_norm = self._normalize_for_prolog(conc_obj)
        
        # Create rule body (premise)
        body = f"{prem_pred_norm}({prem_subj_norm}, {prem_obj_norm})"
        
        # Create rule head (conclusion)
        head = f"{conc_pred_norm}({conc_subj_norm}, {conc_obj_norm})"
        
        # Create the full rule
        rule = f"{head} :- {body}."
        
        # Add to prolog rules
        self.prolog_rules.append(rule)
        print(f"Added structured Prolog rule: {rule}")
        
        # Also add to the graph for visualization
        self.graph.add_node(prem_subj, type=self._infer_entity_type(prem_subj))
        self.graph.add_node(prem_obj, type=self._infer_entity_type(prem_obj))
        self.graph.add_node(conc_subj, type=self._infer_entity_type(conc_subj))
        self.graph.add_node(conc_obj, type=self._infer_entity_type(conc_obj))
        
        # Add edges with rule attributes
        self.graph.add_edge(
            prem_subj, prem_obj, 
            predicate=prem_pred,
            is_premise=True,
            relationship_type='condition'
        )
        self.graph.add_edge(
            conc_subj, conc_obj, 
            predicate=conc_pred,
            is_conclusion=True,
            relationship_type='effect'
        )
        self.graph.add_edge(
            prem_obj, conc_subj,
            predicate='enables',
            is_rule_link=True,
            relationship_type='logical'
        )
        
        # Add to entities
        self.entities.update([prem_subj, prem_obj, conc_subj, conc_obj])
        
        # Update entity types
        for entity in [prem_subj, prem_obj, conc_subj, conc_obj]:
            entity_type = self._infer_entity_type(entity)
            self.entity_types[entity].add(entity_type)

    def _process_rule(self, subject: str, predicate: str, obj: str, context: str):
        """
        Process a conditional rule and add it to prolog_rules.
        
        This creates a Prolog rule in the format: head :- body.
        Where head is the main relationship and body contains the conditions.
        """
        # Clean and normalize names for Prolog
        subj_norm = self._normalize_for_prolog(subject)
        pred_norm = self._normalize_for_prolog(predicate)
        obj_norm = self._normalize_for_prolog(obj)
        
        # The main relationship becomes the rule head
        head = f"{pred_norm}({subj_norm}, {obj_norm})"
        
        # Parse the context to extract conditions
        conditions = []
        
        # Common condition patterns
        if "if" in context.lower() or "when" in context.lower():
            # Extract condition after "if" or "when"
            match = re.search(r'(?:if|when)\s+(.+?)(?:$|,|\.|;)', context.lower())
            if match:
                condition_text = match.group(1).strip()
                # Convert to Prolog condition
                condition = self._text_to_prolog_condition(condition_text)
                if condition:
                    conditions.append(condition)
        
        # If we found any conditions, create a rule
        if conditions:
            body = ", ".join(conditions)
            rule = f"{head} :- {body}."
            self.prolog_rules.append(rule)
            print(f"Added Prolog rule: {rule}")
        else:
            # Fall back to adding as a normal relationship
            print(f"Could not extract conditions from context: {context}")
            # Still add to graph for normal processing
            self._add_basic_relationship(subject, predicate, obj, context)
    
    def _normalize_for_prolog(self, text: str) -> str:
        """
        Normalize text for use in Prolog (lowercase, replace spaces, etc.)
        Enhanced to handle biological entities better.
        """
        if not text or not isinstance(text, str):
            return ""
            
        # Remove quotes and extra whitespace
        text = text.replace("'", "").replace('"', "").strip()
        
        # Handle common biological abbreviations and terms
        text = self._clean_biological_terms(text)
        
        # Convert to lowercase and replace spaces with underscores
        text = text.lower().replace(' ', '_').replace('-', '_')
        
        # Remove special characters not allowed in Prolog atoms
        text = re.sub(r'[^\w_]', '', text)
        
        # Remove redundant underscores
        text = re.sub(r'_+', '_', text).strip('_')
        
        # Ensure first character is lowercase and not empty
        if text and text[0].isalpha():
            text = text[0].lower() + text[1:]
        elif not text:
            text = "unknown_entity"
            
        return text
    
    def _clean_biological_terms(self, text: str) -> str:
        """
        Basic cleaning of biological terms without hard-coded replacements.
        Focuses on simplification rather than domain-specific mapping.
        """
        if not text:
            return ""
            
        # Convert to lowercase for consistency
        text = text.lower()
        
        # Simplify common determiners and particles
        for word in ['the ', 'an ', 'a ', 'of ', 'with ', 'in the ', 'in ']:
            text = text.replace(word, '')
        
        # Simplify by shortening phrases with more than 5 words
        words = text.split()
        if len(words) > 5:
            # Keep important words (typically first, last and any containing biological terms)
            key_terms = ['gene', 'allele', 'effect', 'snp', 'binding', 'cell', 'chromatin']
            important_words = [w for w in words if any(term in w for term in key_terms)]
            
            # If we found important words, use them, otherwise keep first few words
            if important_words:
                text = '_'.join(important_words[:3])
            else:
                text = '_'.join(words[:3])
                
        return text
    
    def _standardize_predicate(self, predicate: str) -> str:
        """
        Standardize predicates to use consistent biological vocabulary.
        Keeps essential mappings while allowing for more flexibility.
        """
        pred_lower = predicate.lower().strip()
        
        # Core mappings organized by biological function
        predicate_mappings = {
            # Association/correlation mappings (most common variations)
            'is_associated_with': 'associated_with',
            'associated_with': 'associated_with',
            'correlates_with': 'associated_with',
            
            # Causal relationships
            'leads_to': 'causes',
            'results_in': 'causes',
            'triggers': 'causes',
            
            # Regulatory relationships
            'controls': 'regulates',
            'modulates': 'regulates',
            'influences': 'affects',
            
            # Part-whole relationships
            'is_part_of': 'part_of',
            'is_located_in': 'located_in',
            
            # Basic biological relationships that should be preserved
            'interacts_with': 'interacts_with',
            'binds_to': 'binds_to',
            'expresses': 'expresses',
            'codes_for': 'codes_for',
            'increases_risk_of': 'increases_risk',
            'decreases_risk_of': 'decreases_risk',
        }
        
        # First normalize for Prolog compatibility
        normalized = self._normalize_for_prolog(pred_lower)
        
        # Apply mappings if they exist, otherwise keep the normalized predicate
        return predicate_mappings.get(normalized, normalized)
    
    def _text_to_prolog_condition(self, text: str) -> str:
        """
        Convert a text condition to a Prolog predicate.
        """
        text = text.strip().lower()
        
        # Try to extract subject-predicate-object pattern
        # Common patterns:
        # "X is Y" -> is(X, Y)
        # "X has Y" -> has(X, Y) 
        # "X occurs in Y" -> occurs_in(X, Y)
        
        # Patterns for common verbs (is, has, contains, etc.)
        patterns = [
            (r'(.+?)\s+is\s+(.+)', r'is(\1, \2)'),
            (r'(.+?)\s+has\s+(.+)', r'has(\1, \2)'),
            (r'(.+?)\s+contains\s+(.+)', r'contains(\1, \2)'),
            (r'(.+?)\s+expresses\s+(.+)', r'expresses(\1, \2)'),
            (r'(.+?)\s+binds\s+to\s+(.+)', r'binds_to(\1, \2)'),
            (r'(.+?)\s+activates\s+(.+)', r'activates(\1, \2)'),
            (r'(.+?)\s+inhibits\s+(.+)', r'inhibits(\1, \2)'),
        ]
        
        for pattern, replacement in patterns:
            match = re.search(pattern, text)
            if match:
                # Clean up the extracted groups
                groups = [self._normalize_for_prolog(g) for g in match.groups()]
                # Replace with normalized values
                result = re.sub(pattern, replacement, text)
                for i, group in enumerate(groups):
                    result = result.replace(f'\\{i+1}', group)
                return result
        
        # If no pattern matches, use a generic condition
        words = [self._normalize_for_prolog(w) for w in text.split()]
        if len(words) >= 2:
            return f"condition({words[0]}, {words[-1]})"
        else:
            return f"condition({self._normalize_for_prolog(text)})"
    
    def _add_basic_relationship(self, subject, predicate, obj, context):
        """Add a basic relationship to the graph without rule processing"""
        # Add nodes
        self.graph.add_node(subject, type=self._infer_entity_type(subject))
        self.graph.add_node(obj, type=self._infer_entity_type(obj))
        
        # Add edge with properties
        self.graph.add_edge(subject, obj,
                          predicate=predicate,
                          context=context,
                          confidence=1.0,
                          relationship_type='direct')
        
        # Update entities
        self.entities.add(subject)
        self.entities.add(obj)
        
        # Update entity types
        self.entity_types[subject].add(self._infer_entity_type(subject))
        self.entity_types[obj].add(self._infer_entity_type(obj))
            
    def _infer_entity_type(self, entity: str) -> str:
        """
        Infer the type of a biological entity based on naming patterns.
        """
        entity_lower = entity.lower()

        # Gene patterns
        if any(pattern in entity_lower for pattern in ['gene', 'protein', 'enzyme', 'receptor']):
            return 'protein'
        if len(entity) <= 10 and entity.isupper() and not entity.isdigit():
            return 'gene'

        # Cell/tissue patterns
        if any(pattern in entity_lower for pattern in ['cell', 'tissue', 'organ', 'blood']):
            return 'cellular'

        # Disease/condition patterns
        if any(pattern in entity_lower for pattern in ['disease', 'disorder', 'syndrome', 'cancer']):
            return 'disease'

        # Pathway/process patterns
        if any(pattern in entity_lower for pattern in ['pathway', 'cascade', 'signaling', 'process']):
            return 'pathway'

        # Chemical/drug patterns
        if any(pattern in entity_lower for pattern in ['drug', 'compound', 'molecule', 'inhibitor']):
            return 'chemical'

        return 'unknown'

    def get_entity_types(self) -> Dict[str, Set[str]]:
        """
        Get all entity types in the graph.
        """
        return dict(self.entity_types)

    def get_relationships_by_type(self, rel_type: str) -> List[Dict]:
        """
        Get relationships filtered by relationship type.
        """
        return [r for r in self.relationships
                if r.get('relationship_type', 'direct') == rel_type]

    def get_neighbors(self, entity: str, direction: str = 'both') -> List[str]:
        """
        Get neighboring entities in the graph.
        """
        if direction == 'outgoing':
            return list(self.graph.successors(entity))
        elif direction == 'incoming':
            return list(self.graph.predecessors(entity))
        else:
            return list(self.graph.neighbors(entity))

    def generate_prolog_rules(self) -> List[str]:
        """
        Generate Prolog rules from the knowledge graph.
        Focus on biological predicates first, then add metadata separately.
        """
        # Separate lists for different types of rules
        biological_facts = []
        entity_declarations = []
        conditional_rules = []
        metadata_facts = []
        inference_rules = []

        # Generate entity type facts (cleaned up)
        for entity, types in self.entity_types.items():
            for entity_type in types:
                if entity_type != 'unknown':
                    entity_declarations.append(f"entity_type('{self._normalize_for_prolog(entity)}', {entity_type}).")

        # Process relationships from the original data (prioritize biological meaning)
        processed_predicates = set()
        
        for relationship in self.relationships:
            subject = relationship.get('subject', '').strip()
            predicate = relationship.get('predicate', '').strip() 
            obj = relationship.get('object', '').strip()
            
            if not all([subject, predicate, obj]):
                continue
                
            # Normalize for Prolog
            subject_norm = self._normalize_for_prolog(subject)
            predicate_norm = self._standardize_predicate(predicate)  # Use standardized predicates
            obj_norm = self._normalize_for_prolog(obj)
            
            # Create the main biological fact
            main_fact = f"{predicate_norm}('{subject_norm}', '{obj_norm}')."
            
            # Avoid duplicates
            if main_fact not in processed_predicates:
                biological_facts.append(main_fact)
                processed_predicates.add(main_fact)
                
                # Only add high-confidence metadata for important relationships
                confidence = relationship.get('confidence_score', 1.0)
                if confidence >= 0.7:  # Only for high-confidence relationships
                    context = relationship.get('context', '').strip()
                    if context and len(context) < 50:  # Avoid overly long contexts
                        context_norm = self._normalize_for_prolog(context)
                        metadata_facts.append(f"has_context({predicate_norm}('{subject_norm}', '{obj_norm}'), '{context_norm}').")

        # Add structured conditional rules (head :- body format)
        for rule in self.prolog_rules:
            conditional_rules.append(rule)
            
        # Generate meaningful inference rules (simplified)
        inference_rules.extend(self._generate_biological_inference_rules())

        # Combine all rules in order of importance
        all_rules = entity_declarations + biological_facts + conditional_rules + inference_rules + metadata_facts
        
        return all_rules

    def _generate_biological_inference_rules(self) -> List[str]:
        """
        Generate minimal inference rules based on actual predicates in the graph.
        This avoids hard-coded rules and focuses on deriving inferences from existing data.
        """
        rules = []
        
        # Find all predicates actually used in the graph
        predicates = set()
        for _, _, data in self.graph.edges(data=True):
            pred = data.get('predicate', '').strip()
            if pred:
                predicates.add(self._standardize_predicate(pred))
        
        # Only add transitive rules for predicates that exist in the data
        transitive_candidates = ['regulates', 'affects', 'causes', 'associated_with']
        
        for pred in transitive_candidates:
            if pred in predicates:
                # Add a transitive rule for this predicate
                rules.append(f"indirectly_{pred}(X, Z) :- {pred}(X, Y), {pred}(Y, Z), X \\= Z.")
        
        # Add a blank line between rules
        if rules:
            rules.append("")
            
        return rules

    def get_graph_statistics(self) -> Dict:
        """
        Get statistics about the knowledge graph.
        """
        return {
            'num_entities': len(self.entities),
            'num_relationships': len(self.relationships),
            'num_edges': self.graph.number_of_edges(),
            'entity_types': {k: list(v) for k, v in self.entity_types.items()},
            'density': nx.density(self.graph),
            'connected_components': nx.number_weakly_connected_components(self.graph)
        }

    def save_to_json(self, filepath: str):
        """
        Save the knowledge graph to a JSON file.
        """
        data = {
            'entities': list(self.entities),
            'relationships': self.relationships,
            'entity_types': {k: list(v) for k, v in self.entity_types.items()},
            'statistics': self.get_graph_statistics()
        }

        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)

    def save_prolog_rules(self, filepath: str):
        """
        Save generated Prolog rules to a file with clean organization.
        Focus on only core biological facts and conditional rules.
        """
        rules = self.generate_prolog_rules()
        
        # Categorize rules for clean output
        entity_types = []
        biological_facts = {}  # predicate -> list of facts
        conditional_rules = []
        
        for rule in rules:
            rule = rule.strip()
            if not rule or rule.startswith('%'):
                continue
                
            if ':-' in rule:
                # Only include conditional rules, not inference rules
                if not any(keyword in rule for keyword in ['indirectly_', 'pathway_', 'gene_product', 'disease_']):
                    conditional_rules.append(rule)
            elif rule.startswith('entity_type'):
                entity_types.append(rule)
            # Skip metadata facts (has_context)
            elif not rule.startswith('has_context'):
                # Extract predicate for biological facts
                match = re.match(r'^([a-z_]+)\(', rule)
                if match:
                    predicate = match.group(1)
                    if predicate not in biological_facts:
                        biological_facts[predicate] = []
                    biological_facts[predicate].append(rule)

        # Write organized output
        with open(filepath, 'w') as f:
            self._write_header(f)
            
            # 1. Entity Types (clean and sorted)
            if entity_types:
                f.write("% ============================================================================\n")
                f.write("% ENTITY TYPE DECLARATIONS\n") 
                f.write("% ============================================================================\n\n")
                for rule in sorted(set(entity_types)):
                    f.write(f"{rule}\n")
                f.write("\n")
            
            # 2. Biological Facts (core relationships, organized by predicate)
            if biological_facts:
                f.write("% ============================================================================\n")
                f.write("% BIOLOGICAL FACTS (Core Relationships)\n")
                f.write("% ============================================================================\n\n")
                
                # Prioritize important biological predicates
                priority_predicates = ['has_effect', 'associated_with', 'located_in', 'causes', 'regulates', 'codes_for']
                
                # Write priority predicates first
                for pred in priority_predicates:
                    if pred in biological_facts:
                        f.write(f"% {pred.replace('_', ' ').title()} relationships\n")
                        for fact in sorted(set(biological_facts[pred])):
                            f.write(f"{fact}\n")
                        f.write("\n")
                        del biological_facts[pred]
                
                # Write remaining predicates
                for pred, facts in sorted(biological_facts.items()):
                    f.write(f"% {pred.replace('_', ' ').title()} relationships\n")
                    for fact in sorted(set(facts)):
                        f.write(f"{fact}\n")
                    f.write("\n")
            
            # 3. Conditional Rules (if-then logic)
            if conditional_rules:
                f.write("% ============================================================================\n")
                f.write("% CONDITIONAL RULES (If-Then Logic)\n")
                f.write("% ============================================================================\n\n")
                for rule in sorted(set(conditional_rules)):
                    f.write(f"{rule}\n")
                f.write("\n")
            
            # End of file marker
            f.write("% ============================================================================\n")
            f.write("% End of core biological knowledge base\n")
            f.write("% ============================================================================\n")

        # Count meaningful rules (exclude metadata and comments)
        meaningful_count = len(entity_types) + sum(len(facts) for facts in biological_facts.values()) + len(conditional_rules)
        print(f"Saved {meaningful_count} rules to simplified Prolog file: {filepath}")
        print(f"  - {len(entity_types)} entity declarations")
        print(f"  - {sum(len(facts) for facts in biological_facts.values())} biological facts") 
        print(f"  - {len(conditional_rules)} conditional rules")
    
    def _write_header(self, f):
        """Write a clean header for the simplified Prolog file."""
        f.write("% ============================================================================\n")
        f.write("% SIMPLIFIED BIOMEDICAL KNOWLEDGE BASE\n")
        f.write("% Auto-generated from research paper extraction\n")
        f.write(f"% Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("% ============================================================================\n")
        f.write("%\n")
        f.write("% This simplified knowledge base contains only:\n") 
        f.write("% 1. Entity type declarations (genes, diseases, etc.)\n")
        f.write("% 2. Biological facts (core relationships)\n")
        f.write("% 3. Conditional rules (if-then logic)\n")
        f.write("%\n")
        f.write("% Usage examples:\n")
        f.write("% ?- entity_type(Gene, gene).\n")
        f.write("% ?- has(rs157585, What).\n")
        f.write("%\n")
        f.write("% ============================================================================\n\n")

    @classmethod
    def from_relationships(cls, relationships: List[Dict]) -> 'KnowledgeGraph':
        """
        Create a KnowledgeGraph from a list of relationships.
        """
        kg = cls()
        for rel in relationships:
            kg.add_relationship(rel)
        return kg