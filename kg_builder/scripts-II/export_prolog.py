"""
Multi-Relationship Prolog Fact Exporter

This module exports Neo4j graph data to Prolog facts for multiple relationship types:
- eQTL associations
- TAD regions
- Future relationship types

Each relationship type generates appropriate Prolog predicates.
"""

import logging
from typing import Dict, Optional, List
from pathlib import Path
from neo4j import GraphDatabase
from config import config
import re

logger = logging.getLogger(__name__)


class MultiRelationshipPrologExporter:
    """
    Exports Neo4j graph data to Prolog facts for multiple relationship types
    
    This class queries Neo4j and generates Prolog predicates suitable for
    logical inference and rule mining.
    """
    
    def __init__(self, relationship_types: List[str], 
                 uri: Optional[str] = None, 
                 user: Optional[str] = None, 
                 password: Optional[str] = None):
        """
        Initialize Prolog exporter
        
        Args:
            relationship_types: List of relationship types to export
            uri: Neo4j URI (default from config)
            user: Neo4j username (default from config)
            password: Neo4j password (default from config)
        """
        self.relationship_types = relationship_types
        self.uri = uri or config.neo4j_uri
        self.user = user or config.neo4j_username
        self.password = password or config.neo4j_password
        self.driver = None
        
        self.fact_counts = {}
        
        logger.info(f"Initialized Prolog exporter for: {', '.join(relationship_types)}")
    
    def connect(self):
        """Connect to Neo4j"""
        try:
            self.driver = GraphDatabase.driver(self.uri, auth=(self.user, self.password))
            with self.driver.session() as session:
                session.run("RETURN 1")
            logger.info("Connected to Neo4j for Prolog export")
        except Exception as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise
    
    def close(self):
        """Close Neo4j connection"""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    def export_all_facts(self, output_file: Path) -> Dict[str, int]:
        """
        Export all facts for configured relationship types
        
        Args:
            output_file: Path to output Prolog file
            
        Returns:
            Dictionary with fact counts per relationship type
        """
        logger.info(f"Exporting Prolog facts to {output_file}")
        
        with open(output_file, 'w', encoding='utf-8') as f:
            # Write header
            f.write("% Prolog Facts Generated from Knowledge Graph\n")
            f.write(f"% Relationship types: {', '.join(self.relationship_types)}\n")
            f.write("% Format: predicate(subject, object, [properties]).\n\n")
            
            # Export facts for each relationship type
            for rel_type in self.relationship_types:
                f.write(f"\n% {rel_type.upper()} FACTS\n")
                f.write(f"% {'=' * 60}\n\n")
                
                if rel_type == 'eqtl_association':
                    count = self._export_eqtl_facts(f)
                    self.fact_counts['eqtl_association'] = count
                elif rel_type == 'in_tad_region':
                    count = self._export_tad_facts(f)
                    self.fact_counts['in_tad_region'] = count
                else:
                    logger.warning(f"Unknown relationship type: {rel_type}")
            
            # Write footer
            f.write("\n% End of facts\n")
        
        self._log_export_summary()
        
        return self.fact_counts
    
    def _export_eqtl_facts(self, file_handle) -> int:
        """
        Export eQTL association facts
        
        Generates predicates like:
        - eqtl_association(variant_rs12345, gene_ENSG00000001, tissue_Adipose).
        """
        logger.info("Exporting eQTL association facts...")
        
        count = 0
        exported_facts = set()  # Track exported facts to prevent duplicates
        
        with self.driver.session() as session:
            # Prefer rsIDs if available, fallback to v.id
            query = """
            MATCH (v:Variant)-[r:HAS_EQTL_ASSOCIATION]->(g:Gene)
            RETURN DISTINCT coalesce(v.rsid, v.rs_id_dbSNP151_GRCh38p7, v.rs_id, v.dbsnp, v.dbSNP, v.id) AS variant_preferred,
                   g.id as gene_id,
                   r.tissue as tissue,
                   r.p_value as p_value,
                   r.effect_size as effect_size
            """
            
            results = session.run(query)
            
            for record in results:
                # Use rsID when available
                raw_variant = record['variant_preferred']
                variant_id = self._sanitize_id(raw_variant)
                # Ensure gene ID has no version suffix
                gene_core = self._format_gene_id(record['gene_id'])
                gene_id = self._sanitize_id(gene_core)
                tissue = self._sanitize_id(record['tissue'])
                
                # Create unique fact key
                fact_key = (variant_id, gene_id, tissue)
                
                # Only export if not already exported
                if fact_key not in exported_facts:
                    # Don't add variant_ prefix for rsIDs
                    variant_output = variant_id if variant_id.startswith('rs') else f"variant_{variant_id}"
                    # Don't add gene_ prefix for Ensembl IDs
                    gene_output = gene_id if gene_id.startswith('ENSG') else f"gene_{gene_id}"
                    file_handle.write(
                        f"eqtl_association({variant_output}, {gene_output}, tissue_{tissue}).\n"
                    )
                    exported_facts.add(fact_key)
                    count += 1
                    
                    if count % 1000 == 0:
                        logger.info(f"Exported {count} eQTL facts...")
        
        logger.info(f"Exported {count} unique eQTL association facts")
        return count

    def _export_tad_facts(self, file_handle) -> int:
        """
        Export TAD region facts
        
        Desired predicate format:
        - in_tad_region('ENSG00000001', '1000|chr16|9200000|11000000').
        """
        logger.info("Exporting TAD region facts...")
        
        count = 0
        exported_facts = set()  # Track exported facts to prevent duplicates
        
        with self.driver.session() as session:
            query = """
            MATCH (g:Gene)-[r:IN_TAD_REGION]->(t:TAD)
            RETURN DISTINCT g.id as gene_id, t.id as tad_id, r.tissue as tissue,
                   t.chr as chr, t.start as start, t.end as end
            """
            
            results = session.run(query)
            
            for record in results:
                # Gene without version suffix
                gene_core = self._format_gene_id(record['gene_id'])
                # TAD id should preserve pipes and range; write as quoted string
                tad_id_raw = record['tad_id'] if record['tad_id'] is not None else 'unknown'
                
                # Create unique fact key
                fact_key = (gene_core, tad_id_raw)
                
                # Only export if not already exported
                if fact_key not in exported_facts:
                    file_handle.write(
                        f"in_tad_region('{gene_core}', '{tad_id_raw}').\n"
                    )
                    exported_facts.add(fact_key)
                    count += 1
                    
                    if count % 1000 == 0:
                        logger.info(f"Exported {count} TAD facts...")
        
        logger.info(f"Exported {count} unique TAD region facts")
        return count

    def _sanitize_id(self, id_string: str) -> str:
        """
        Sanitize identifier for Prolog
        
        Replaces characters that are problematic in Prolog predicates
        """
        if id_string is None:
            return 'unknown'
        
        sanitized = str(id_string).replace('-', '_').replace('.', '_').replace(' ', '_')
        sanitized = ''.join(c for c in sanitized if c.isalnum() or c == '_')
        return sanitized

    def _format_gene_id(self, gene_id: str) -> str:
        """Return Ensembl gene ID without version (handles '.' or '_' suffix)."""
        if not gene_id:
            return 'unknown'
        s = str(gene_id)
        # If sanitized previously, version may be with underscore; handle both
        m = re.match(r'^(ENSG\d+)(?:[._]\d+)?$', s)
        if m:
            return m.group(1)
        # Try to find ENSG pattern anywhere in string
        m2 = re.search(r'(ENSG\d+)', s)
        return m2.group(1) if m2 else s
    
    def _log_export_summary(self):
        """Log summary of export"""
        logger.info("=" * 60)
        logger.info("PROLOG FACT EXPORT SUMMARY")
        logger.info("=" * 60)
        
        total = sum(self.fact_counts.values())
        
        for rel_type, count in self.fact_counts.items():
            logger.info(f"{rel_type}: {count:,} facts")
        
        logger.info(f"Total facts exported: {total:,}")
        logger.info("=" * 60)
    
    def validate_prolog_file(self, prolog_file: Path) -> bool:
        """
        Validate generated Prolog file
        
        Args:
            prolog_file: Path to Prolog file
            
        Returns:
            True if file is valid
        """
        logger.info(f"Validating Prolog facts in {prolog_file}")
        
        if not prolog_file.exists():
            logger.error(f"Prolog file does not exist: {prolog_file}")
            return False
        
        try:
            with open(prolog_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Basic validation checks
            checks = {
                'has_facts': len(content.strip()) > 0,
                'has_predicates': '(' in content and ')' in content,
                'proper_termination': '.' in content,
                'no_syntax_errors': content.count('(') == content.count(')'),
            }
            
            # Check for expected relationship types
            for rel_type in self.relationship_types:
                if rel_type == 'eqtl_association':
                    checks['has_eqtl_facts'] = 'eqtl_association(' in content
                elif rel_type == 'in_tad_region':
                    checks['has_tad_facts'] = 'in_tad_region(' in content
            
            # Log check results
            all_passed = all(checks.values())
            
            for check_name, passed in checks.items():
                status = "PASS" if passed else "FAIL"
                logger.info(f"  {check_name}: {status}")
            
            if all_passed:
                logger.info("Prolog fact validation PASSED")
            else:
                logger.error("Prolog fact validation FAILED")
            
            return all_passed
            
        except Exception as e:
            logger.error(f"Error validating Prolog file: {e}")
            return False


# Convenience functions
def export_eqtl_facts(output_file: Path):
    """Export only eQTL facts to Prolog"""
    exporter = MultiRelationshipPrologExporter(['eqtl_association'])
    exporter.connect()
    try:
        return exporter.export_all_facts(output_file)
    finally:
        exporter.close()


def export_tad_facts(output_file: Path):
    """Export only TAD facts to Prolog"""
    exporter = MultiRelationshipPrologExporter(['in_tad_region'])
    exporter.connect()
    try:
        return exporter.export_all_facts(output_file)
    finally:
        exporter.close()


def export_all_relationships(output_file: Path):
    """Export all relationship types to Prolog"""
    exporter = MultiRelationshipPrologExporter(['eqtl_association', 'in_tad_region'])
    exporter.connect()
    try:
        return exporter.export_all_facts(output_file)
    finally:
        exporter.close()
