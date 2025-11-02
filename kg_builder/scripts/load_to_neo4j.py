"""
Neo4j Database Module - Step 4 of eQTL KG Pipeline
Creates and manages the Neo4j graph database for eQTL associations
"""

import pandas as pd
import numpy as np
from neo4j import GraphDatabase
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
import time
from contextlib import contextmanager
from config import config

logger = logging.getLogger(__name__)

@dataclass
class GraphStats:
    """Statistics for graph creation"""
    tissues_created: int = 0
    genes_created: int = 0
    variants_created: int = 0
    associations_created: int = 0
    contains_relationships: int = 0
    total_execution_time: float = 0.0

class Neo4jManager:
    """Manages Neo4j database operations for eQTL knowledge graph"""
    
    def __init__(self, uri: Optional[str] = None, username: Optional[str] = None, 
                 password: Optional[str] = None):
        """
        Initialize Neo4j connection
        
        Args:
            uri: Neo4j URI (defaults to config)
            username: Neo4j username (defaults to config) 
            password: Neo4j password (defaults to config)
        """
        self.uri = uri or config.neo4j_uri
        self.username = username or config.neo4j_username
        self.password = password or config.neo4j_password
        
        self.driver = None
        self.batch_size = config.batch_size
        self.stats = GraphStats()
        
    def connect(self):
        """Establish connection to Neo4j database"""
        try:
            self.driver = GraphDatabase.driver(
                self.uri, 
                auth=(self.username, self.password),
                connection_timeout=30,
                max_connection_lifetime=3600
            )
            
            # Test connection
            with self.driver.session() as session:
                result = session.run("RETURN 1 as test")
                test_result = result.single()
                
            logger.info("Successfully connected to Neo4j database")
            return True
            
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {str(e)}")
            raise
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    @contextmanager
    def session_scope(self):
        """Context manager for Neo4j sessions"""
        if not self.driver:
            self.connect()
        
        session = self.driver.session()
        try:
            yield session
        finally:
            session.close()
    
    def clear_database(self, confirm: bool = False):
        """
        Clear all data from the database
        
        Args:
            confirm: Must be True to actually clear the database
        """
        if not confirm:
            logger.warning("Database clear requested but not confirmed. Set confirm=True to proceed.")
            return
        
        with self.session_scope() as session:
            # Delete all relationships first
            session.run("MATCH ()-[r]-() DELETE r")
            
            # Delete all nodes
            session.run("MATCH (n) DELETE n")
            
            logger.info("Database cleared successfully")
    
    def create_constraints_and_indexes(self):
        """Create constraints and indexes for optimal performance"""
        constraints_and_indexes = [
            # Constraints for uniqueness
            "CREATE CONSTRAINT tissue_name_unique IF NOT EXISTS FOR (t:Tissue) REQUIRE t.name IS UNIQUE",
            "CREATE CONSTRAINT gene_id_unique IF NOT EXISTS FOR (g:Gene) REQUIRE g.id IS UNIQUE",
            "CREATE CONSTRAINT variant_id_unique IF NOT EXISTS FOR (v:Variant) REQUIRE v.id IS UNIQUE",
            "CREATE CONSTRAINT association_id_unique IF NOT EXISTS FOR (a:Association) REQUIRE a.id IS UNIQUE",
            
            # Indexes for performance
            "CREATE INDEX gene_symbol_index IF NOT EXISTS FOR (g:Gene) ON (g.symbol)",
            "CREATE INDEX tissue_name_index IF NOT EXISTS FOR (t:Tissue) ON (t.name)",
            "CREATE INDEX variant_id_index IF NOT EXISTS FOR (v:Variant) ON (v.id)",
            "CREATE INDEX association_pvalue_index IF NOT EXISTS FOR (a:Association) ON (a.p_value)",
            "CREATE INDEX association_tissue_index IF NOT EXISTS FOR (a:Association) ON (a.tissue)"
        ]
        
        with self.session_scope() as session:
            for query in constraints_and_indexes:
                try:
                    session.run(query)
                    logger.debug(f"Executed: {query}")
                except Exception as e:
                    logger.warning(f"Failed to execute {query}: {str(e)}")
        
        logger.info("Constraints and indexes created successfully")
    
    def create_graph_from_dataframe(self, df: pd.DataFrame) -> GraphStats:
        """
        Create the complete eQTL knowledge graph from cleaned DataFrame
        
        Args:
            df: Cleaned DataFrame with eQTL associations
            
        Returns:
            GraphStats object with creation statistics
        """
        start_time = time.time()
        logger.info(f"Creating knowledge graph from {len(df)} associations")
        
        # Reset stats
        self.stats = GraphStats()
        
        with self.session_scope() as session:
            # Create nodes in batches
            self._create_tissue_nodes(session, df)
            self._create_gene_nodes(session, df)
            self._create_variant_nodes(session, df)
            self._create_association_nodes(session, df)
            
            # Create relationships
            self._create_contains_relationships(session, df)
            self._create_eqtl_relationships(session, df)
        
        self.stats.total_execution_time = time.time() - start_time
        
        logger.info("Knowledge graph creation completed")
        self._log_creation_stats()
        
        return self.stats
    
    def _create_tissue_nodes(self, session, df: pd.DataFrame):
        """Create tissue nodes"""
        tissues = df['tissue'].unique()
        
        query = """
        UNWIND $tissues as tissue_name
        MERGE (t:Tissue {name: tissue_name})
        ON CREATE SET 
            t.created_at = datetime(),
            t.association_count = 0
        ON MATCH SET 
            t.updated_at = datetime()
        RETURN COUNT(t) as created_count
        """
        
        result = session.run(query, tissues=tissues.tolist())
        count = result.single()['created_count']
        
        self.stats.tissues_created = count
        logger.info(f"Created/updated {count} tissue nodes")
    
    def _create_gene_nodes(self, session, df: pd.DataFrame):
        """Create gene nodes"""
        # Prepare gene data
        genes_df = df[['gene_id', 'original_gene_id']].drop_duplicates()
        genes_data = []
        
        for _, row in genes_df.iterrows():
            gene_data = {
                'id': row['gene_id'],
                'original_id': row.get('original_gene_id', row['gene_id'])
            }
            
            # Extract gene symbol from original_gene_id if it looks like a symbol
            original_id = gene_data['original_id']
            if original_id and not original_id.startswith('ENSG'):
                gene_data['symbol'] = original_id
            else:
                gene_data['symbol'] = gene_data['id']  # Use Ensembl ID as fallback
            
            genes_data.append(gene_data)
        
        # Batch create gene nodes
        query = """
        UNWIND $genes as gene
        MERGE (g:Gene {id: gene.id})
        ON CREATE SET 
            g.symbol = gene.symbol,
            g.original_id = gene.original_id,
            g.created_at = datetime(),
            g.association_count = 0
        ON MATCH SET 
            g.updated_at = datetime()
        RETURN COUNT(g) as created_count
        """
        
        # Process in batches
        total_created = 0
        for i in range(0, len(genes_data), self.batch_size):
            batch = genes_data[i:i + self.batch_size]
            result = session.run(query, genes=batch)
            batch_count = result.single()['created_count']
            total_created += batch_count
        
        self.stats.genes_created = total_created
        logger.info(f"Created/updated {total_created} gene nodes")
    
    def _create_variant_nodes(self, session, df: pd.DataFrame):
        """Create variant nodes"""
        # Prepare variant data
        variants_df = df[['variant_id', 'original_variant_id']].drop_duplicates()
        variants_data = []
        
        for _, row in variants_df.iterrows():
            variant_data = {
                'id': row['variant_id'],
                'original_id': row.get('original_variant_id', row['variant_id'])
            }
            variants_data.append(variant_data)
        
        # Batch create variant nodes
        query = """
        UNWIND $variants as variant
        MERGE (v:Variant {id: variant.id})
        ON CREATE SET 
            v.original_id = variant.original_id,
            v.created_at = datetime(),
            v.association_count = 0
        ON MATCH SET 
            v.updated_at = datetime()
        RETURN COUNT(v) as created_count
        """
        
        # Process in batches
        total_created = 0
        for i in range(0, len(variants_data), self.batch_size):
            batch = variants_data[i:i + self.batch_size]
            result = session.run(query, variants=batch)
            batch_count = result.single()['created_count']
            total_created += batch_count
        
        self.stats.variants_created = total_created
        logger.info(f"Created/updated {total_created} variant nodes")
    
    def _create_association_nodes(self, session, df: pd.DataFrame):
        """Create eQTL association nodes (reified relationships)"""
        # Prepare association data
        associations_data = []
        
        for _, row in df.iterrows():
            assoc_data = {
                'id': row['association_id'],
                'gene_id': row['gene_id'],
                'variant_id': row['variant_id'],
                'tissue': row['tissue'],
                'p_value': float(row['p_value']) if pd.notna(row['p_value']) and row['p_value'] != -1 else None,
                'effect_size': float(row['effect_size']) if pd.notna(row['effect_size']) else None,
                'dataset': row.get('dataset', 'Unknown'),
                'source_file': row.get('source_file', 'Unknown')
            }
            associations_data.append(assoc_data)
        
        # Batch create association nodes
        query = """
        UNWIND $associations as assoc
        MERGE (a:Association {id: assoc.id})
        ON CREATE SET 
            a.gene_id = assoc.gene_id,
            a.variant_id = assoc.variant_id,
            a.tissue = assoc.tissue,
            a.p_value = assoc.p_value,
            a.effect_size = assoc.effect_size,
            a.dataset = assoc.dataset,
            a.source_file = assoc.source_file,
            a.created_at = datetime()
        ON MATCH SET 
            a.updated_at = datetime(),
            a.p_value = assoc.p_value,
            a.effect_size = assoc.effect_size
        RETURN COUNT(a) as created_count
        """
        
        # Process in batches
        total_created = 0
        for i in range(0, len(associations_data), self.batch_size):
            batch = associations_data[i:i + self.batch_size]
            result = session.run(query, associations=batch)
            batch_count = result.single()['created_count']
            total_created += batch_count
        
        self.stats.associations_created = total_created
        logger.info(f"Created/updated {total_created} association nodes")
    
    def _create_contains_relationships(self, session, df: pd.DataFrame):
        """Create CONTAINS relationships between tissues and genes"""
        query = """
        MATCH (t:Tissue), (g:Gene), (a:Association)
        WHERE t.name = a.tissue AND g.id = a.gene_id
        MERGE (t)-[:CONTAINS]->(g)
        RETURN COUNT(*) as relationship_count
        """
        
        result = session.run(query)
        count = result.single()['relationship_count']
        
        self.stats.contains_relationships = count
        logger.info(f"Created {count} CONTAINS relationships")
    
    def _create_eqtl_relationships(self, session, df: pd.DataFrame):
        """Create eQTL relationships connecting genes, associations, and variants"""
        # Gene -> Association relationships
        gene_assoc_query = """
        MATCH (g:Gene), (a:Association)
        WHERE g.id = a.gene_id
        MERGE (g)-[:HAS_EQTL_ASSOCIATION]->(a)
        """
        
        # Association -> Variant relationships  
        assoc_variant_query = """
        MATCH (a:Association), (v:Variant)
        WHERE a.variant_id = v.id
        MERGE (a)-[:ASSOCIATED_WITH_VARIANT]->(v)
        """
        
        session.run(gene_assoc_query)
        session.run(assoc_variant_query)
        
        logger.info("Created eQTL association relationships")
    
    def _log_creation_stats(self):
        """Log graph creation statistics"""
        stats = self.stats
        
        logger.info("=" * 60)
        logger.info("KNOWLEDGE GRAPH CREATION SUMMARY")
        logger.info("=" * 60)
        logger.info(f"Tissues created/updated: {stats.tissues_created:,}")
        logger.info(f"Genes created/updated: {stats.genes_created:,}")
        logger.info(f"Variants created/updated: {stats.variants_created:,}")
        logger.info(f"Associations created/updated: {stats.associations_created:,}")
        logger.info(f"Contains relationships: {stats.contains_relationships:,}")
        logger.info(f"Total execution time: {stats.total_execution_time:.2f} seconds")
        logger.info("=" * 60)
    
    def get_graph_statistics(self) -> Dict[str, Any]:
        """Get comprehensive graph statistics"""
        logger.info("Skipping detailed graph statistics to avoid query timeout...")
        
        # Return minimal stats - these queries were hanging
        stats = {
            'nodes': {'message': 'Statistics queries disabled to avoid timeout'},
            'relationships': {'message': 'Statistics queries disabled to avoid timeout'},
            'tissues': []
        }
        
        logger.info("Graph statistics gathering skipped (queries were timing out)")
        return stats
        
        # COMMENTED OUT - These queries were causing the pipeline to hang
        # with self.session_scope() as session:
        #     queries = {
        #         'node_counts': """
        #         MATCH (t:Tissue), (g:Gene), (v:Variant), (a:Association)
        #         RETURN 
        #             count(DISTINCT t) as tissues,
        #             count(DISTINCT g) as genes, 
        #             count(DISTINCT v) as variants,
        #             count(DISTINCT a) as associations
        #         """,
        #         'relationship_counts': """
        #         MATCH ()-[r:CONTAINS]->()
        #         WITH count(r) as contains_relationships
        #         MATCH ()-[r2:HAS_EQTL_ASSOCIATION]->()
        #         WITH contains_relationships, count(r2) as gene_association_relationships
        #         MATCH ()-[r3:ASSOCIATED_WITH_VARIANT]->()
        #         RETURN 
        #             contains_relationships,
        #             gene_association_relationships,
        #             count(r3) as association_variant_relationships
        #         """,
        #         'tissue_stats': """
        #         MATCH (t:Tissue)-[:CONTAINS]->(g:Gene)-[:HAS_EQTL_ASSOCIATION]->(a:Association)
        #         RETURN t.name as tissue, COUNT(DISTINCT g) as genes, COUNT(a) as associations
        #         ORDER BY associations DESC
        #         """
        #     }
        #     
        #     stats = {}
        #     
        #     # Node counts
        #     logger.info("Querying node counts...")
        #     result = session.run(queries['node_counts'])
        #     stats['nodes'] = result.single().data()
        #     logger.info(f"Node counts retrieved: {stats['nodes']}")
        #     
        #     # Relationship counts
        #     logger.info("Querying relationship counts...")
        #     result = session.run(queries['relationship_counts'])
        #     stats['relationships'] = result.single().data()
        #     logger.info(f"Relationship counts retrieved: {stats['relationships']}")
        #     
        #     # Tissue statistics
        #     logger.info("Querying tissue statistics...")
        #     result = session.run(queries['tissue_stats'])
        #     stats['tissues'] = [record.data() for record in result]
        #     logger.info(f"Tissue statistics retrieved for {len(stats['tissues'])} tissues")
        #     
        #     return stats
    
    def query_eqtl_associations(self, tissue: Optional[str] = None, 
                              gene_id: Optional[str] = None,
                              variant_id: Optional[str] = None,
                              max_pvalue: Optional[float] = None) -> List[Dict]:
        """
        Query eQTL associations with optional filters
        
        Args:
            tissue: Filter by tissue name
            gene_id: Filter by gene ID
            variant_id: Filter by variant ID
            max_pvalue: Filter by maximum p-value threshold
            
        Returns:
            List of association records
        """
        # Build query with filters
        where_clauses = []
        params = {}
        
        if tissue:
            where_clauses.append("a.tissue = $tissue")
            params['tissue'] = tissue
        
        if gene_id:
            where_clauses.append("g.id = $gene_id")
            params['gene_id'] = gene_id
        
        if variant_id:
            where_clauses.append("v.id = $variant_id")
            params['variant_id'] = variant_id
        
        if max_pvalue is not None:
            where_clauses.append("a.p_value <= $max_pvalue")
            params['max_pvalue'] = max_pvalue
        
        where_clause = " AND ".join(where_clauses) if where_clauses else "1=1"
        
        query = f"""
        MATCH (t:Tissue)-[:CONTAINS]->(g:Gene)-[:HAS_EQTL_ASSOCIATION]->(a:Association)-[:ASSOCIATED_WITH_VARIANT]->(v:Variant)
        WHERE {where_clause}
        RETURN 
            t.name as tissue,
            g.id as gene_id,
            g.symbol as gene_symbol,
            v.id as variant_id,
            a.p_value as p_value,
            a.effect_size as effect_size,
            a.dataset as dataset
        ORDER BY a.p_value ASC
        """
        
        with self.session_scope() as session:
            result = session.run(query, params)
            return [record.data() for record in result]

def main():
    """Main function for testing Neo4j operations"""
    # This would normally be called from the pipeline
    manager = Neo4jManager()
    
    try:
        # Test connection
        manager.connect()
        
        # Create constraints and indexes
        manager.create_constraints_and_indexes()
        
        # Get initial statistics
        initial_stats = manager.get_graph_statistics()
        logger.info(f"Initial graph statistics: {initial_stats}")
        
    except Exception as e:
        logger.error(f"Neo4j test failed: {str(e)}")
        raise
    finally:
        manager.close()

if __name__ == "__main__":
    main()
