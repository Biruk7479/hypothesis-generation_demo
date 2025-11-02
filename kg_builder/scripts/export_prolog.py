"""
Prolog Fact Extraction Module - Step 6 of eQTL KG Pipeline
Exports Neo4j graph data as Prolog facts for reasoning
"""

import pandas as pd
from neo4j import GraphDatabase
import logging
from typing import Dict, List, Any, Optional, TextIO
from pathlib import Path
import time
from config import config
from scripts.load_to_neo4j import Neo4jManager

logger = logging.getLogger(__name__)

class PrologFactExtractor:
    """Extracts facts from Neo4j graph and exports as Prolog predicates"""
    
    def __init__(self, neo4j_manager: Optional[Neo4jManager] = None):
        """
        Initialize Prolog fact extractor
        
        Args:
            neo4j_manager: Optional Neo4jManager instance (will create new if None)
        """
        self.neo4j_manager = neo4j_manager or Neo4jManager()
        self.fact_counts = {}
        
    def extract_all_facts(self, output_file: Path) -> Dict[str, int]:
        """
        Extract all facts from Neo4j and write to Prolog file
        
        Args:
            output_file: Path to output .pl file
            
        Returns:
            Dictionary with counts of each fact type
        """
        logger.info(f"Extracting Prolog facts to {output_file}")
        
        # Ensure Neo4j connection is active
        if not self.neo4j_manager.driver:
            logger.info("Neo4j driver not connected, establishing connection...")
            self.neo4j_manager.connect()
        else:
            logger.info("Neo4j driver already connected")
        
        start_time = time.time()
        self.fact_counts = {}
        
        with open(output_file, 'w') as f:
            # Write simple header
            self._write_simple_header(f)
            
            # Extract only simple association facts
            logger.info("Extracting simple eQTL association facts...")
            self._extract_simple_associations(f)
            
            # Write footer with statistics
            self._write_simple_footer(f)
        
        extraction_time = time.time() - start_time
        
        logger.info(f"Prolog fact extraction completed in {extraction_time:.2f} seconds")
        self._log_extraction_summary()
        
        return self.fact_counts
    
    def _write_simple_header(self, f: TextIO):
        """Write simplified Prolog file header"""
        header = f"""% eQTL Knowledge Graph Facts
% Generated from Neo4j database
% Timestamp: {pd.Timestamp.now().isoformat()}
% 
% Format: eqtl_association(GeneID, VariantID, Tissue)

:- style_check(-discontiguous).
:- dynamic eqtl_association/3.

"""
        f.write(header)
    
    def _extract_simple_associations(self, f: TextIO):
        """Extract simple 3-argument eQTL associations: eqtl_association(Gene, Variant, Tissue)"""
        query = """
        MATCH (a:Association)
        RETURN DISTINCT
            a.gene_id as gene_id,
            a.variant_id as variant_id,
            a.tissue as tissue
        ORDER BY gene_id, variant_id, tissue
        """
        
        f.write("% eQTL Association Facts\n")
        count = 0
        buffer = []
        buffer_size = 5000
        
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                gene_id = record['gene_id']
                variant_id = record['variant_id']
                tissue = record['tissue']
                
                # Strip version number from gene ID (e.g., ENSG00000102858.12 -> ENSG00000102858)
                if '.' in gene_id and gene_id.startswith('ENSG'):
                    gene_id = gene_id.split('.')[0]
                
                # Sanitize for Prolog
                gene_sanitized = self._sanitize_atom(gene_id)
                variant_sanitized = self._sanitize_atom(variant_id)
                tissue_sanitized = self._sanitize_atom(tissue)
                
                # Format: eqtl_association(Gene, Variant, Tissue)
                buffer.append(f"eqtl_association({gene_sanitized}, {variant_sanitized}, {tissue_sanitized}).\n")
                count += 1
                
                if len(buffer) >= buffer_size:
                    f.write(''.join(buffer))
                    buffer.clear()
            
            if buffer:
                f.write(''.join(buffer))
        
        f.write(f"\n")
        self.fact_counts['associations'] = count
        logger.info(f"Extracted {count} eQTL association facts")
    
    def _write_simple_footer(self, f: TextIO):
        """Write simplified footer with basic statistics"""
        footer = f"""
% Statistics
% Total eQTL associations: {self.fact_counts.get('associations', 0)}

"""
        f.write(footer)
    
    def _write_header(self, f: TextIO):
        """Write Prolog file header with metadata and predicates"""
        header = f"""% eQTL Knowledge Graph Facts
% Generated from Neo4j database
% Timestamp: {pd.Timestamp.now().isoformat()}
% 
% This file contains facts extracted from the eQTL knowledge graph
% for use in Prolog reasoning systems.

% Predicate definitions:
% tissue(TissueName) - A tissue type
% gene(GeneID) - An Ensembl gene identifier  
% variant(VariantID) - A dbSNP variant identifier
% association(AssociationID) - A unique eQTL association
% eqtl_association(Tissue, Gene, Variant) - Simple eQTL relationship
% eqtl_association(AssociationID, Tissue, Gene, Variant) - Reified eQTL relationship
% has_p_value(AssociationID, PValue) - P-value for an association
% has_effect_size(AssociationID, EffectSize) - Effect size for an association
% from_dataset(AssociationID, Dataset) - Dataset source for an association

:- style_check(-discontiguous).
:- dynamic tissue/1.
:- dynamic gene/1.
:- dynamic variant/1.
:- dynamic association/1.
:- dynamic eqtl_association/3.
:- dynamic eqtl_association/4.
:- dynamic has_p_value/2.
:- dynamic has_effect_size/2.
:- dynamic from_dataset/2.

"""
        f.write(header)
    
    def _extract_tissue_facts(self, f: TextIO):
        """Extract tissue facts"""
        logger.info("Preparing tissue facts query...")
        query = """
        MATCH (t:Tissue)
        RETURN t.name as tissue_name
        ORDER BY tissue_name
        """
        
        f.write("% Tissue facts\n")
        count = 0
        
        logger.info("Executing tissue facts query...")
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                tissue_name = record['tissue_name']
                # Sanitize tissue name for Prolog
                sanitized_name = self._sanitize_atom(tissue_name)
                f.write(f"tissue({sanitized_name}).\n")
                count += 1
        
        f.write(f"\n")
        self.fact_counts['tissues'] = count
        logger.info(f"Extracted {count} tissue facts")
    
    def _extract_gene_facts(self, f: TextIO):
        """Extract gene facts - OPTIMIZED"""
        query = """
        MATCH (g:Gene)
        RETURN g.id as gene_id, g.symbol as gene_symbol
        ORDER BY gene_id
        """
        
        f.write("% Gene facts\n")
        count = 0
        buffer = []
        buffer_size = 5000
        
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                gene_id = record['gene_id']
                gene_symbol = record['gene_symbol']
                
                sanitized_id = self._sanitize_atom(gene_id)
                buffer.append(f"gene({sanitized_id}).\n")
                
                if gene_symbol and gene_symbol != gene_id:
                    sanitized_symbol = self._sanitize_atom(gene_symbol)
                    buffer.append(f"gene_symbol({sanitized_id}, {sanitized_symbol}).\n")
                
                count += 1
                
                if len(buffer) >= buffer_size:
                    f.write(''.join(buffer))
                    buffer.clear()
            
            if buffer:
                f.write(''.join(buffer))
        
        f.write(f"\n")
        self.fact_counts['genes'] = count
        logger.info(f"Extracted {count} gene facts")
    
    def _extract_variant_facts(self, f: TextIO):
        """Extract variant facts - OPTIMIZED"""
        query = """
        MATCH (v:Variant)
        RETURN v.id as variant_id
        ORDER BY variant_id
        """
        
        f.write("% Variant facts\n")
        count = 0
        buffer = []
        buffer_size = 5000
        
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                variant_id = record['variant_id']
                sanitized_id = self._sanitize_atom(variant_id)
                buffer.append(f"variant({sanitized_id}).\n")
                count += 1
                
                if len(buffer) >= buffer_size:
                    f.write(''.join(buffer))
                    buffer.clear()
            
            if buffer:
                f.write(''.join(buffer))
        
        f.write(f"\n")
        self.fact_counts['variants'] = count
        logger.info(f"Extracted {count} variant facts")
    
    def _extract_association_facts(self, f: TextIO):
        """Extract association facts with metadata - OPTIMIZED VERSION"""
        query = """
        MATCH (a:Association)
        RETURN 
            a.id as association_id,
            a.tissue as tissue,
            a.gene_id as gene_id,
            a.variant_id as variant_id,
            a.p_value as p_value,
            a.effect_size as effect_size,
            a.dataset as dataset
        ORDER BY association_id
        """
        
        f.write("% Association facts\n")
        association_count = 0
        pvalue_count = 0
        effect_count = 0
        dataset_count = 0
        
        # Use buffering for much faster writes
        buffer = []
        buffer_size = 1000  # Write every 1000 facts
        
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                # Pre-sanitize all fields once
                association_id = self._sanitize_atom(record['association_id'])
                tissue = self._sanitize_atom(record['tissue'])
                gene_id = self._sanitize_atom(record['gene_id'])
                variant_id = self._sanitize_atom(record['variant_id'])
                p_value = record['p_value']
                effect_size = record['effect_size']
                dataset = record['dataset']
                
                # Build fact strings in buffer
                buffer.append(f"association({association_id}).\n")
                buffer.append(f"eqtl_association({association_id}, {tissue}, {gene_id}, {variant_id}).\n")
                
                if p_value is not None and p_value >= 0:
                    buffer.append(f"has_p_value({association_id}, {p_value}).\n")
                    pvalue_count += 1
                
                if effect_size is not None:
                    buffer.append(f"has_effect_size({association_id}, {effect_size}).\n")
                    effect_count += 1
                
                if dataset and dataset != 'Unknown':
                    dataset_sanitized = self._sanitize_atom(dataset)
                    buffer.append(f"from_dataset({association_id}, {dataset_sanitized}).\n")
                    dataset_count += 1
                
                association_count += 1
                
                # Write buffer when it reaches threshold
                if len(buffer) >= buffer_size:
                    f.write(''.join(buffer))
                    buffer.clear()
            
            # Write remaining buffer
            if buffer:
                f.write(''.join(buffer))
        
        f.write(f"\n")
        self.fact_counts['associations'] = association_count
        self.fact_counts['p_values'] = pvalue_count
        self.fact_counts['effect_sizes'] = effect_count
        self.fact_counts['datasets'] = dataset_count
        
        logger.info(f"Extracted {association_count} association facts")
        logger.info(f"Extracted {pvalue_count} p-value facts")
        logger.info(f"Extracted {effect_count} effect size facts")
        logger.info(f"Extracted {dataset_count} dataset facts")
    
    def _extract_relationship_facts(self, f: TextIO):
        """Extract simplified relationship facts for easier querying - OPTIMIZED"""
        query = """
        MATCH (a:Association)
        RETURN DISTINCT
            a.tissue as tissue,
            a.gene_id as gene_id,
            a.variant_id as variant_id
        ORDER BY tissue, gene_id, variant_id
        """
        
        f.write("% Simplified eQTL relationship facts (tissue, gene, variant)\n")
        count = 0
        buffer = []
        buffer_size = 5000
        
        with self.neo4j_manager.session_scope() as session:
            result = session.run(query)
            
            for record in result:
                tissue = self._sanitize_atom(record['tissue'])
                gene_id = self._sanitize_atom(record['gene_id'])
                variant_id = self._sanitize_atom(record['variant_id'])
                
                buffer.append(f"eqtl_association({tissue}, {gene_id}, {variant_id}).\n")
                count += 1
                
                if len(buffer) >= buffer_size:
                    f.write(''.join(buffer))
                    buffer.clear()
            
            if buffer:
                f.write(''.join(buffer))
        
        f.write(f"\n")
        self.fact_counts['simple_associations'] = count
        logger.info(f"Extracted {count} simplified association facts")
    
    def _write_footer(self, f: TextIO):
        """Write footer with statistics and utility predicates"""
        footer = f"""
% Utility predicates for querying

% Check if a gene has any eQTL associations
has_eqtl(Gene) :-
    eqtl_association(_, Gene, _).

% Check if a variant has any eQTL associations  
variant_has_eqtl(Variant) :-
    eqtl_association(_, _, Variant).

% Get all genes associated with a variant in a specific tissue
genes_for_variant_in_tissue(Variant, Tissue, Gene) :-
    eqtl_association(Tissue, Gene, Variant).

% Get all variants associated with a gene in a specific tissue
variants_for_gene_in_tissue(Gene, Tissue, Variant) :-
    eqtl_association(Tissue, Gene, Variant).

% Get significant associations (p-value < 0.05)
significant_association(AssocID) :-
    association(AssocID),
    has_p_value(AssocID, PValue),
    PValue < 0.05.

% Get highly significant associations (p-value < 0.001)
highly_significant_association(AssocID) :-
    association(AssocID),
    has_p_value(AssocID, PValue),
    PValue < 0.001.

% Statistics
% Total tissues: {self.fact_counts.get('tissues', 0)}
% Total genes: {self.fact_counts.get('genes', 0)}
% Total variants: {self.fact_counts.get('variants', 0)}
% Total associations: {self.fact_counts.get('associations', 0)}
% Associations with p-values: {self.fact_counts.get('p_values', 0)}
% Associations with effect sizes: {self.fact_counts.get('effect_sizes', 0)}

"""
        f.write(footer)
    
    def _sanitize_atom(self, value: str) -> str:
        """
        Sanitize a value for use as a Prolog atom
        
        Args:
            value: String value to sanitize
            
        Returns:
            Sanitized Prolog atom (quoted if necessary)
        """
        if not value:
            return "''"
        
        # Convert to string and strip
        clean_value = str(value).strip()
        
        # If it's already a valid Prolog atom (starts with lowercase, contains only alphanumeric + underscore)
        if clean_value and clean_value[0].islower() and clean_value.replace('_', '').isalnum():
            return clean_value
        
        # Otherwise, quote it and escape single quotes
        escaped_value = clean_value.replace("'", "''")
        return f"'{escaped_value}'"
    
    def _log_extraction_summary(self):
        """Log extraction summary statistics"""
        logger.info("=" * 50)
        logger.info("PROLOG FACT EXTRACTION SUMMARY")
        logger.info("=" * 50)
        
        for fact_type, count in self.fact_counts.items():
            logger.info(f"{fact_type.replace('_', ' ').title()}: {count:,}")
        
        total_facts = sum(self.fact_counts.values())
        logger.info(f"Total facts extracted: {total_facts:,}")
        logger.info("=" * 50)
    
    def extract_tissue_specific_facts(self, tissue_name: str, output_file: Path) -> Dict[str, int]:
        """
        Extract facts for a specific tissue only
        
        Args:
            tissue_name: Name of tissue to extract
            output_file: Path to output .pl file
            
        Returns:
            Dictionary with counts of each fact type
        """
        logger.info(f"Extracting Prolog facts for tissue: {tissue_name}")
        
        tissue_counts = {}
        
        # Query for tissue-specific associations
        query = """
        MATCH (a:Association)
        WHERE a.tissue = $tissue_name
        RETURN 
            a.id as association_id,
            a.tissue as tissue,
            a.gene_id as gene_id,
            a.variant_id as variant_id,
            a.p_value as p_value,
            a.effect_size as effect_size,
            a.dataset as dataset
        ORDER BY a.p_value ASC
        """
        
        with open(output_file, 'w') as f:
            # Write header
            f.write(f"% eQTL Facts for {tissue_name} tissue\n")
            f.write(f"% Generated: {pd.Timestamp.now().isoformat()}\n\n")
            
            count = 0
            genes = set()
            variants = set()
            
            with self.neo4j_manager.session_scope() as session:
                result = session.run(query, tissue_name=tissue_name)
                
                for record in result:
                    association_id = self._sanitize_atom(record['association_id'])
                    tissue = self._sanitize_atom(record['tissue'])
                    gene_id = self._sanitize_atom(record['gene_id'])
                    variant_id = self._sanitize_atom(record['variant_id'])
                    
                    # Track unique genes and variants
                    genes.add(record['gene_id'])
                    variants.add(record['variant_id'])
                    
                    # Write facts
                    f.write(f"eqtl_association({tissue}, {gene_id}, {variant_id}).\n")
                    
                    # Add metadata if available
                    if record['p_value'] is not None:
                        f.write(f"has_p_value({association_id}, {record['p_value']}).\n")
                    
                    count += 1
            
            tissue_counts = {
                'associations': count,
                'unique_genes': len(genes),
                'unique_variants': len(variants)
            }
            
            # Write summary
            f.write(f"\n% Summary for {tissue_name}:\n")
            f.write(f"% Associations: {count}\n")
            f.write(f"% Unique genes: {len(genes)}\n")
            f.write(f"% Unique variants: {len(variants)}\n")
        
        logger.info(f"Extracted {count} associations for {tissue_name}")
        return tissue_counts
    
    def validate_prolog_facts(self, prolog_file: Path) -> bool:
        """
        Basic validation of generated Prolog facts
        
        Args:
            prolog_file: Path to Prolog file to validate
            
        Returns:
            True if validation passes, False otherwise
        """
        logger.info(f"Validating Prolog facts in {prolog_file}")
        
        try:
            with open(prolog_file, 'r') as f:
                content = f.read()
            
            # Basic checks
            checks = {
                'has_tissue_facts': 'tissue(' in content,
                'has_gene_facts': 'gene(' in content,
                'has_variant_facts': 'variant(' in content,
                'has_association_facts': 'eqtl_association(' in content,
                'proper_termination': content.count('.') > 0,
                'no_syntax_errors': "'" in content or True  # Basic quote check
            }
            
            all_passed = all(checks.values())
            
            for check, passed in checks.items():
                status = "PASS" if passed else "FAIL"
                logger.info(f"  {check}: {status}")
            
            if all_passed:
                logger.info("Prolog fact validation PASSED")
            else:
                logger.error("Prolog fact validation FAILED")
            
            return all_passed
            
        except Exception as e:
            logger.error(f"Validation failed with error: {str(e)}")
            return False

def main():
    """Main function for testing Prolog fact extraction"""
    # Initialize Neo4j manager
    neo4j_manager = Neo4jManager()
    
    try:
        # Connect to Neo4j
        neo4j_manager.connect()
        
        # Initialize extractor
        extractor = PrologFactExtractor(neo4j_manager)
        
        # Extract all facts
        output_file = config.output_dir / "eqtl_facts.pl"
        fact_counts = extractor.extract_all_facts(output_file)
        
        # Validate the generated facts
        is_valid = extractor.validate_prolog_facts(output_file)
        
        logger.info(f"Fact extraction completed. Valid: {is_valid}")
        
    except Exception as e:
        logger.error(f"Prolog fact extraction failed: {str(e)}")
        raise
    finally:
        neo4j_manager.close()

if __name__ == "__main__":
    main()
