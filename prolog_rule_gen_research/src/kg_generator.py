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
        Each dictionary should have 'subject', 'predicate', 'object', and 'context' keys.
        """
        with self.driver.session() as session:
            # Create constraints for uniqueness
            session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Entity) REQUIRE n.name IS UNIQUE")
            session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Context) REQUIRE n.name IS UNIQUE")
            
            for rel in relationships:
                # Create nodes and relationships with context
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
                          subject=rel['subject'],
                          object=rel['object'],
                          predicate=rel['predicate'],
                          context=rel['context'])
    
    def get_graph_statistics(self) -> Dict:
        """
        Get detailed statistics about the knowledge graph.
        """
        with self.driver.session() as session:
            stats = {}
            
            # Count entities
            stats["entities"] = session.run(
                "MATCH (n:Entity) RETURN count(n) as count"
            ).single()["count"]
            
            # Count relationships
            stats["relationships"] = session.run(
                "MATCH ()-[r:RELATIONSHIP]->() RETURN count(r) as count"
            ).single()["count"]
            
            # Count contexts
            stats["contexts"] = session.run(
                "MATCH (c:Context) RETURN count(c) as count"
            ).single()["count"]
            
            # Get relationship types
            rel_types = session.run(
                "MATCH ()-[r:RELATIONSHIP]->() RETURN DISTINCT r.type as type"
            ).values()
            stats["relationship_types"] = [r[0] for r in rel_types]
            
            return stats
            
    def find_connected_entities(self, entity_name: str) -> List[Dict]:
        """
        Find all entities connected to a given entity and their relationships.
        """
        with self.driver.session() as session:
            result = session.run("""
                MATCH (e:Entity {name: $name})-[r:RELATIONSHIP]-(connected:Entity)
                RETURN connected.name as connected_entity, 
                       r.type as relationship_type,
                       CASE WHEN startNode(r) = e THEN 'outgoing' ELSE 'incoming' END as direction
            """, name=entity_name)
            
            connections = []
            for record in result:
                connections.append({
                    "entity": record["connected_entity"],
                    "relationship": record["relationship_type"],
                    "direction": record["direction"]
                })
            
            return connections