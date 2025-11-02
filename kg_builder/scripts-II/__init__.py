"""
scripts-II: Modular data processing system for multiple relationship types

This module provides extensible tools for building knowledge graphs from multiple
genomic relationship types (eQTL, TAD, and future additions).

Key components:
- data_ingestion: Load and standardize data from various formats
- normalize_ids: Normalize gene/variant/TAD identifiers
- clean_data: Quality control and data cleaning
- load_to_neo4j: Load data into Neo4j graph database
- export_prolog: Export graph data to Prolog facts
- amie_integration: Mine association rules with AMIE
"""

# Core data processing modules
from .data_ingestion import (
    MultiRelationshipIngester,
    create_eqtl_ingester,
    create_tad_ingester
)

from .normalize_ids import (
    MultiRelationshipNormalizer,
    create_eqtl_normalizer,
    create_tad_normalizer
)

from .clean_data import (
    MultiRelationshipCleaner,
    create_eqtl_cleaner,
    create_tad_cleaner
)

from .load_to_neo4j import (
    MultiRelationshipNeo4jLoader,
    load_eqtl_to_neo4j,
    load_tad_to_neo4j
)

from .export_prolog import (
    MultiRelationshipPrologExporter,
    export_eqtl_facts,
    export_tad_facts,
    export_all_relationships
)

__all__ = [
    # Main classes
    'MultiRelationshipIngester',
    'MultiRelationshipNormalizer',
    'MultiRelationshipCleaner',
    'MultiRelationshipNeo4jLoader',
    'MultiRelationshipPrologExporter',
    
    # Convenience functions
    'create_eqtl_ingester',
    'create_tad_ingester',
    'create_eqtl_normalizer',
    'create_tad_normalizer',
    'create_eqtl_cleaner',
    'create_tad_cleaner',
    'load_eqtl_to_neo4j',
    'load_tad_to_neo4j',
    'export_eqtl_facts',
    'export_tad_facts',
    'export_all_relationships',
]

__version__ = '2.0.0'
__author__ = 'KG Builder Team'
