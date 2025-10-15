from neo4j import GraphDatabase
from typing import List, Dict

class KnowledgeGraphGenerator:
    def __init__(self, uri: str = "bolt://localhost:7687", 
                 username: str = "neo4j", 
                 password: str = "password"):
        """Initialize the Knowledge Graph Generator."""
        self.driver = GraphDatabase.driver(uri, auth=(username, password))
        
    def close(self):
        """Close the Neo4j driver connection."""
        self.driver.close()
    
    def create_knowledge_graph(self, relationships: List[Dict[str, str]]):
        """
        Create a knowledge graph from a list of relationship dictionaries.
        Each dictionary should have 'subject', 'predicate', 'object', and optional 'context' keys.
        Handles cases where context might be empty or missing.
        """
        with self.driver.session() as session:
            # Create constraints for uniqueness
            session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Entity) REQUIRE n.name IS UNIQUE")
            session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Context) REQUIRE n.name IS UNIQUE")
            
            for rel in relationships:
                # Check for required fields
                subject = rel.get('subject', '').strip()
                predicate = rel.get('predicate', '').strip() 
                obj = rel.get('object', '').strip()
                
                if not all([subject, predicate, obj]):
                    # Skip incomplete relationships
                    continue
                
                # Handle empty/missing context - use 'unknown' as default
                context = rel.get('context', '').strip()
                if not context:
                    context = 'unknown'
                
                # Create basic relationship without context if it's unknown
                if context == 'unknown':
                    query = """
                    MERGE (s:Entity {name: $subject})
                    MERGE (o:Entity {name: $object})
                    CREATE (s)-[:RELATIONSHIP {type: $predicate}]->(o)
                    """
                    session.run(query, 
                              subject=subject,
                              object=obj,
                              predicate=predicate)
                else:
                    # Create full relationship with context
                    query = """
                    MERGE (s:Entity {name: $subject})
                    MERGE (o:Entity {name: $object})
                    MERGE (c:Context {name: $context})
                    WITH s, o, c
                    CREATE (s)-[:RELATIONSHIP {type: $predicate}]->(o)
                    CREATE (s)-[:IN_CONTEXT]->(c)
                    CREATE (o)-[:IN_CONTEXT]->(c)
                    """
                    session.run(query, 
                              subject=subject,
                              object=obj,
                              predicate=predicate,
                              context=context)
    
    def get_graph_statistics(self) -> Dict:
        """
        Get detailed statistics about the knowledge graph.
        Handles potential errors and provides safe fallbacks.
        """
        stats = {
            "entities": 0,
            "relationships": 0,
            "contexts": 0,
            "relationship_types": []
        }
        
        try:
            with self.driver.session() as session:
                # Count entities
                result = session.run("MATCH (n:Entity) RETURN count(n) as count")
                stats["entities"] = result.single()["count"]
                
                # Count relationships
                result = session.run("MATCH ()-[r:RELATIONSHIP]->() RETURN count(r) as count")
                stats["relationships"] = result.single()["count"]
                
                # Count contexts
                result = session.run("MATCH (c:Context) RETURN count(c) as count")
                stats["contexts"] = result.single()["count"]
                
                # Get relationship types
                result = session.run("MATCH ()-[r:RELATIONSHIP]->() RETURN DISTINCT r.type as type")
                rel_types = result.values()
                stats["relationship_types"] = [r[0] for r in rel_types if r[0] is not None]
        except Exception as e:
            print(f"Error getting graph statistics: {str(e)}")
            
        return stats
            
    def find_connected_entities(self, entity_name: str) -> List[Dict]:
        """
        Find all entities connected to a given entity and their relationships.
        Handles potential errors and provides safe handling.
        """
        connections = []
        
        if not entity_name:
            return connections
            
        try:
            with self.driver.session() as session:
                result = session.run("""
                    MATCH (e:Entity {name: $name})-[r:RELATIONSHIP]-(connected:Entity)
                    RETURN connected.name as connected_entity, 
                           r.type as relationship_type,
                           CASE WHEN startNode(r) = e THEN 'outgoing' ELSE 'incoming' END as direction
                """, name=entity_name)
                
                for record in result:
                    # Make sure all values exist before adding to connections
                    if all(key in record and record[key] is not None 
                          for key in ["connected_entity", "relationship_type", "direction"]):
                        connections.append({
                            "entity": record["connected_entity"],
                            "relationship": record["relationship_type"],
                            "direction": record["direction"]
                        })
        except Exception as e:
            print(f"Error finding connected entities for '{entity_name}': {str(e)}")
            
        return connections