"""
Multi-Relationship Neo4j Loader Module

This module loads data for multiple relationship types into Neo4j:
- eQTL associations (Variant -> Gene relationships)
- TAD regions (Gene -> TAD relationships)
- Future relationship types

Each relationship type creates its own nodes and relationships in Neo4j.
"""

import pandas as pd
from typing import Dict, Optional, List
import logging
from neo4j import GraphDatabase
from config import config

logger = logging.getLogger(__name__)


class MultiRelationshipNeo4jLoader:
    """
    Loads multiple relationship types into Neo4j graph database
    
    This class manages Neo4j connections and provides relationship-specific
    loading logic while maintaining a unified graph structure.
    """
    
    def __init__(self, uri: Optional[str] = None, user: Optional[str] = None, password: Optional[str] = None):
        """
        Initialize Neo4j loader
        
        Args:
            uri: Neo4j connection URI (default from config)
            user: Neo4j username (default from config)
            password: Neo4j password (default from config)
        """
        self.uri = uri or config.neo4j_uri
        self.user = user or config.neo4j_username
        self.password = password or config.neo4j_password
        self.driver = None
        
        self.stats = {
            'nodes_created': {},
            'relationships_created': {},
        }
        
        logger.info(f"Initialized Neo4j loader for {self.uri}")
    
    def connect(self):
        """Establish connection to Neo4j"""
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1")
            logger.info("Successfully connected to Neo4j database")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def clear_database(self):
        """Clear all nodes and relationships from the database"""
        logger.warning("Clearing entire Neo4j database...")
        
        with self.driver.session() as session:
            # Delete all relationships first
            session.run("MATCH ()-[r]-() DELETE r")
            # Delete all nodes
            session.run("MATCH (n) DELETE n")
            
        logger.info("Database cleared successfully")
    
    def create_constraints_and_indexes(self):
        """Create constraints and indexes for all relationship types"""
        logger.info("Creating constraints and indexes...")
        
        with self.driver.session() as session:
            constraints = [
                "CREATE CONSTRAINT gene_id_unique IF NOT EXISTS FOR (g:Gene) REQUIRE g.id IS UNIQUE",
                "CREATE CONSTRAINT variant_id_unique IF NOT EXISTS FOR (v:Variant) REQUIRE v.id IS UNIQUE",
                "CREATE CONSTRAINT tad_id_unique IF NOT EXISTS FOR (t:TAD) REQUIRE t.id IS UNIQUE",
                "CREATE CONSTRAINT tissue_name_unique IF NOT EXISTS FOR (t:Tissue) REQUIRE t.name IS UNIQUE",
            ]
            
            for constraint in constraints:
                try:
                    session.run(constraint)
                except Exception as e:
                    logger.debug(f"Constraint may already exist: {e}")
            
            # Create indexes for performance
            indexes = [
                "CREATE INDEX gene_symbol_index IF NOT EXISTS FOR (g:Gene) ON (g.symbol)",
                "CREATE INDEX variant_rsid_index IF NOT EXISTS FOR (v:Variant) ON (v.id)",
                "CREATE INDEX tad_chr_index IF NOT EXISTS FOR (t:TAD) ON (t.chr)",
                "CREATE INDEX tissue_name_index IF NOT EXISTS FOR (t:Tissue) ON (t.name)",
            ]
            
            for index in indexes:
                try:
                    session.run(index)
                except Exception as e:
                    logger.debug(f"Index may already exist: {e}")
        
        logger.info("Constraints and indexes created successfully")
    
    def load_dataframe(self, df: pd.DataFrame, relationship_type: str, batch_size: int = 1000):
        """
        Load DataFrame into Neo4j based on relationship type
        
        Args:
            df: Cleaned DataFrame
            relationship_type: Type of relationship
            batch_size: Number of rows to process per batch
        """
        if df.empty:
            logger.warning(f"Empty DataFrame provided for {relationship_type}")
            return
        
        logger.info(f"Loading {len(df)} rows for {relationship_type}")
        
        # Route to appropriate loader
        if relationship_type == 'eqtl_association':
            self._load_eqtl_data(df, batch_size)
        elif relationship_type == 'in_tad_region':
            self._load_tad_data(df, batch_size)
        else:
            logger.error(f"Unknown relationship type: {relationship_type}")
    
    def _load_eqtl_data(self, df: pd.DataFrame, batch_size: int):
        """
        Load eQTL association data into Neo4j
        """
        logger.info("Loading eQTL associations into Neo4j")
        
        # Debug: Show all available columns
        logger.info(f"Available DataFrame columns: {df.columns.tolist()}")
        
        # Determine which columns to use
        gene_col = 'gene_id_normalized' if 'gene_id_normalized' in df.columns else 'gene_id'
        
        # Use the exact rsID column name directly - don't rename to variant_id
        if 'rs_id_dbSNP151_GRCh38p7' in df.columns:
            variant_col = 'rs_id_dbSNP151_GRCh38p7'
            logger.info(f"Using rsID column directly: {variant_col}")
        elif 'variant_id' in df.columns:
            variant_col = 'variant_id'
            logger.info(f"Using variant_id column: {variant_col}")
        else:
            raise KeyError(f"No suitable variant column found. Available columns: {df.columns.tolist()}")
        
        # Debug: Check what the actual variant values look like
        if variant_col in df.columns:
            sample_values = df[variant_col].dropna().head(3).tolist()
            logger.info(f"Sample values from {variant_col}: {sample_values}")
        
        # Rest of the method remains the same...
        # Create Tissue nodes
        tissues = df['tissue'].unique().tolist() if 'tissue' in df.columns else []
        self._create_tissue_nodes(tissues)
        
        # Create Gene nodes
        gene_data = df[[gene_col]].drop_duplicates().to_dict('records')
        self._create_gene_nodes(gene_data, gene_col, batch_size)
        
        # Create Variant nodes
        variant_data = df[[variant_col]].drop_duplicates().to_dict('records')
        self._create_variant_nodes(variant_data, variant_col, batch_size)
        
        # Create eQTL relationships
        self._create_eqtl_relationships(df, gene_col, variant_col, batch_size)
        
        logger.info("eQTL data loading completed")
    
    def _load_tad_data(self, df: pd.DataFrame, batch_size: int):
        """
        Load TAD region data into Neo4j
        
        Creates:
        - Gene nodes
        - TAD nodes
        - Tissue nodes
        - IN_TAD_REGION relationships (Gene -> TAD)
        - TAD_IN_TISSUE relationships (TAD -> Tissue)
        """
        logger.info("Loading TAD associations into Neo4j")
        
        # Determine which columns to use
        gene_col = 'gene_id_normalized' if 'gene_id_normalized' in df.columns else 'gene_id'
        tad_col = 'tad_region_normalized' if 'tad_region_normalized' in df.columns else 'tad_region'
        
        # Create Tissue nodes
        tissues = df['tissue'].unique().tolist() if 'tissue' in df.columns else []
        self._create_tissue_nodes(tissues)
        
        # Create Gene nodes (if not already created by eQTL)
        gene_data = df[[gene_col]].drop_duplicates().to_dict('records')
        self._create_gene_nodes(gene_data, gene_col, batch_size)
        
        # Create TAD nodes
        tad_columns = [tad_col]
        if 'chr' in df.columns:
            tad_columns.append('chr')
        if 'start' in df.columns:
            tad_columns.append('start')
        if 'end' in df.columns:
            tad_columns.append('end')
        
        tad_data = df[tad_columns].drop_duplicates().to_dict('records')
        self._create_tad_nodes(tad_data, tad_col, batch_size)
        
        # Create TAD relationships
        self._create_tad_relationships(df, gene_col, tad_col, batch_size)
        
        logger.info("TAD data loading completed")
    
    def _create_tissue_nodes(self, tissues: List[str]):
        """Create Tissue nodes"""
        if not tissues:
            return
        
        with self.driver.session() as session:
            for tissue in tissues:
                session.run(
                    "MERGE (t:Tissue {name: $name})",
                    name=tissue
                )
        
        self.stats['nodes_created']['Tissue'] = len(tissues)
        logger.info(f"Created/updated {len(tissues)} tissue nodes")
    
    def _create_gene_nodes(self, gene_data: List[Dict], gene_col: str, batch_size: int):
        """Create Gene nodes"""
        with self.driver.session() as session:
            for i in range(0, len(gene_data), batch_size):
                batch = gene_data[i:i + batch_size]
                
                session.run("""
                    UNWIND $batch AS row
                    MERGE (g:Gene {id: row.gene_id})
                    SET g.updated = timestamp()
                """, batch=[{**row, 'gene_id': row[gene_col]} for row in batch])
        
        self.stats['nodes_created']['Gene'] = len(gene_data)
        logger.info(f"Created/updated {len(gene_data)} gene nodes")
    
    def _create_variant_nodes(self, variant_data: List[Dict], variant_col: str, batch_size: int):
        """Create Variant nodes"""
        with self.driver.session() as session:
            for i in range(0, len(variant_data), batch_size):
                batch = variant_data[i:i + batch_size]
                
                # Prepare batch with rsID properties
                prepared_batch = []
                for row in batch:
                    variant_id = row[variant_col]
                    prepared_row = {'variant_id': variant_id}
                    
                    # If variant_id looks like an rsID, store it as rsid property
                    if str(variant_id).startswith('rs'):
                        prepared_row['rsid'] = variant_id
                        prepared_row['rs_id_dbSNP151_GRCh38p7'] = variant_id
                    
                    prepared_batch.append(prepared_row)
                
                session.run("""
                    UNWIND $batch AS row
                    MERGE (v:Variant {id: row.variant_id})
                    SET v.rsid = row.rsid,
                        v.rs_id_dbSNP151_GRCh38p7 = row.rs_id_dbSNP151_GRCh38p7,
                        v.updated = timestamp()
                """, batch=prepared_batch)
        
        self.stats['nodes_created']['Variant'] = len(variant_data)
        logger.info(f"Created/updated {len(variant_data)} variant nodes")
    
    def _create_tad_nodes(self, tad_data: List[Dict], tad_col: str, batch_size: int):
        """Create TAD nodes"""
        with self.driver.session() as session:
            for i in range(0, len(tad_data), batch_size):
                batch = tad_data[i:i + batch_size]
                
                # Prepare batch with proper field names
                prepared_batch = []
                for row in batch:
                    prepared_row = {'tad_id': row[tad_col]}
                    if 'chr' in row:
                        prepared_row['chr'] = row['chr']
                    if 'start' in row:
                        prepared_row['start'] = int(row['start'])
                    if 'end' in row:
                        prepared_row['end'] = int(row['end'])
                    prepared_batch.append(prepared_row)
                
                session.run("""
                    UNWIND $batch AS row
                    MERGE (t:TAD {id: row.tad_id})
                    SET t.chr = row.chr,
                        t.start = row.start,
                        t.end = row.end,
                        t.updated = timestamp()
                """, batch=prepared_batch)
        
        self.stats['nodes_created']['TAD'] = len(tad_data)
        logger.info(f"Created/updated {len(tad_data)} TAD nodes")
    
    def _create_eqtl_relationships(self, df: pd.DataFrame, gene_col: str, variant_col: str, batch_size: int):
        """Create eQTL association relationships"""
        relationship_data = df.to_dict('records')
        
        with self.driver.session() as session:
            for i in range(0, len(relationship_data), batch_size):
                batch = relationship_data[i:i + batch_size]
                
                # Prepare batch with proper field names
                prepared_batch = []
                for row in batch:
                    prepared_row = {
                        'variant_id': row[variant_col],
                        'gene_id': row[gene_col],
                        'tissue': row.get('tissue', 'unknown')
                    }
                    if 'p_value' in row:
                        prepared_row['p_value'] = float(row['p_value']) if pd.notna(row['p_value']) else None
                    if 'effect_size' in row:
                        prepared_row['effect_size'] = float(row['effect_size']) if pd.notna(row['effect_size']) else None
                    prepared_batch.append(prepared_row)
                
                # Create Variant -> Gene eQTL relationships
                session.run("""
                    UNWIND $batch AS row
                    MATCH (v:Variant {id: row.variant_id})
                    MATCH (g:Gene {id: row.gene_id})
                    MERGE (v)-[r:HAS_EQTL_ASSOCIATION {tissue: row.tissue}]->(g)
                    SET r.p_value = row.p_value,
                        r.effect_size = row.effect_size,
                        r.updated = timestamp()
                """, batch=prepared_batch)
                
                # Create tissue relationships
                session.run("""
                    UNWIND $batch AS row
                    MATCH (g:Gene {id: row.gene_id})
                    MATCH (t:Tissue {name: row.tissue})
                    MERGE (g)-[r:EXPRESSED_IN]->(t)
                    SET r.updated = timestamp()
                """, batch=prepared_batch)
                
                session.run("""
                    UNWIND $batch AS row
                    MATCH (v:Variant {id: row.variant_id})
                    MATCH (t:Tissue {name: row.tissue})
                    MERGE (v)-[r:EXPRESSED_IN]->(t)
                    SET r.updated = timestamp()
                """, batch=prepared_batch)
        
        self.stats['relationships_created']['HAS_EQTL_ASSOCIATION'] = len(relationship_data)
        logger.info(f"Created {len(relationship_data)} eQTL association relationships")
    
    def _create_tad_relationships(self, df: pd.DataFrame, gene_col: str, tad_col: str, batch_size: int):
        """Create TAD region relationships"""
        relationship_data = df.to_dict('records')
        
        with self.driver.session() as session:
            for i in range(0, len(relationship_data), batch_size):
                batch = relationship_data[i:i + batch_size]
                
                # Prepare batch
                prepared_batch = []
                for row in batch:
                    prepared_batch.append({
                        'gene_id': row[gene_col],
                        'tad_id': row[tad_col],
                        'tissue': row.get('tissue', 'unknown')
                    })
                
                # Create Gene -> TAD relationships
                session.run("""
                    UNWIND $batch AS row
                    MATCH (g:Gene {id: row.gene_id})
                    MATCH (t:TAD {id: row.tad_id})
                    MERGE (g)-[r:IN_TAD_REGION {tissue: row.tissue}]->(t)
                    SET r.updated = timestamp()
                """, batch=prepared_batch)
                
                # Create TAD -> Tissue relationships
                session.run("""
                    UNWIND $batch AS row
                    MATCH (t:TAD {id: row.tad_id})
                    MATCH (tissue:Tissue {name: row.tissue})
                    MERGE (t)-[r:TAD_IN_TISSUE]->(tissue)
                    SET r.updated = timestamp()
                """, batch=prepared_batch)
        
        self.stats['relationships_created']['IN_TAD_REGION'] = len(relationship_data)
        logger.info(f"Created {len(relationship_data)} TAD region relationships")
    
    def get_loading_summary(self) -> Dict:
        """Get summary of loading statistics"""
        return {
            'nodes_created': self.stats['nodes_created'],
            'relationships_created': self.stats['relationships_created'],
        }


# Convenience functions
def load_eqtl_to_neo4j(df: pd.DataFrame, batch_size: int = 1000):
    """Load eQTL data to Neo4j"""
    loader = MultiRelationshipNeo4jLoader()
    loader.connect()
    try:
        loader.create_constraints_and_indexes()
        loader.load_dataframe(df, 'eqtl_association', batch_size)
        return loader.get_loading_summary()
    finally:
        loader.close()


def load_tad_to_neo4j(df: pd.DataFrame, batch_size: int = 1000):
    """Load TAD data to Neo4j"""
    loader = MultiRelationshipNeo4jLoader()
    loader.connect()
    try:
        loader.create_constraints_and_indexes()
        loader.load_dataframe(df, 'in_tad_region', batch_size)
        return loader.get_loading_summary()
    finally:
        loader.close()
