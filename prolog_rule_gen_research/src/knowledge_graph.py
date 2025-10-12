from typing import Dict, List, Set, Tuple
import json
from collections import defaultdict
import networkx as nx

class KnowledgeGraph:
    """
    Knowledge Graph for representing biological relationships and generating Prolog rules.
    """

    def __init__(self):
        self.graph = nx.DiGraph()
        self.entities = set()
        self.relationships = []
        self.entity_types = defaultdict(set)  # entity -> set of types

    def add_relationship(self, relationship: Dict):
        """
        Add a relationship to the knowledge graph.
        """
        subject = relationship.get('subject', '').strip()
        predicate = relationship.get('predicate', '').strip()
        obj = relationship.get('object', '').strip()
        context = relationship.get('context', '').strip()
        confidence = relationship.get('confidence_score', 1.0)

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
        """
        rules = []

        # Generate entity type facts
        for entity, types in self.entity_types.items():
            for entity_type in types:
                if entity_type != 'unknown':
                    rules.append(f"entity_type('{entity}', {entity_type}).")

        # Generate relationship facts
        for edge in self.graph.edges(data=True):
            subject, obj, data = edge
            predicate = data.get('predicate', '').replace(' ', '_').lower()
            context = data.get('context', '').replace(' ', '_').lower()
            confidence = data.get('confidence', 1.0)

            # Basic relationship fact
            rules.append(f"rel('{subject}', '{predicate}', '{obj}').")

            # Context-specific fact
            if context:
                rules.append(f"rel_context('{subject}', '{predicate}', '{obj}', '{context}').")

            # Confidence fact
            rules.append(f"rel_confidence('{subject}', '{predicate}', '{obj}', {confidence}).")

        # Generate inference rules
        rules.extend(self._generate_inference_rules())

        return rules

    def _generate_inference_rules(self) -> List[str]:
        """
        Generate higher-level inference rules from the graph structure.
        """
        rules = []

        # Transitive relationships (if A regulates B and B regulates C, then A indirectly_regulates C)
        for node in self.graph.nodes():
            successors = list(self.graph.successors(node))
            if len(successors) > 1:
                for i, succ1 in enumerate(successors):
                    for succ2 in successors[i+1:]:
                        # Check if there's a common path
                        if nx.has_path(self.graph, succ1, succ2) or nx.has_path(self.graph, succ2, succ1):
                            rules.append(f"indirectly_related('{node}', '{succ1}', '{succ2}').")

        # Regulatory cascades
        regulatory_nodes = [node for node, data in self.graph.nodes(data=True)
                          if any('regulat' in str(edge_data.get('predicate', '')).lower()
                                for _, _, edge_data in self.graph.in_edges(node, data=True))]

        for reg_node in regulatory_nodes:
            targets = list(self.graph.successors(reg_node))
            if len(targets) > 1:
                targets_str = "', '".join(targets)
                rules.append(f"regulatory_cascade('{reg_node}', ['{targets_str}']).")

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
        Save generated Prolog rules to a file.
        """
        rules = self.generate_prolog_rules()

        with open(filepath, 'w') as f:
            f.write("% Auto-generated Prolog rules from knowledge graph\n")
            f.write("% Generated from biological relationship extraction\n\n")
            for rule in rules:
                f.write(rule + '\n')

        print(f"Saved {len(rules)} Prolog rules to {filepath}")

    @classmethod
    def from_relationships(cls, relationships: List[Dict]) -> 'KnowledgeGraph':
        """
        Create a KnowledgeGraph from a list of relationships.
        """
        kg = cls()
        for rel in relationships:
            kg.add_relationship(rel)
        return kg