#!/usr/bin/env python3
"""
Quick script to run the complete pipeline for eQTL and TAD data
Run from kg_builder directory: python3 scripts-II/run_pipeline.py
"""
import sys
from pathlib import Path

# Add both scripts-II and parent kg_builder directory to Python path
script_dir = Path(__file__).parent
parent_dir = script_dir.parent
sys.path.insert(0, str(script_dir))
sys.path.insert(0, str(parent_dir))

# Now import from the current directory
from data_ingestion import MultiRelationshipIngester
from normalize_ids import MultiRelationshipNormalizer
from clean_data import MultiRelationshipCleaner
from load_to_neo4j import MultiRelationshipNeo4jLoader
from export_prolog import MultiRelationshipPrologExporter

def create_eqtl_ingester():
    return MultiRelationshipIngester('eqtl_association')

def create_eqtl_normalizer():
    return MultiRelationshipNormalizer('eqtl_association')

def create_eqtl_cleaner():
    return MultiRelationshipCleaner('eqtl_association')

def create_tad_ingester():
    return MultiRelationshipIngester('in_tad_region')

def create_tad_normalizer():
    return MultiRelationshipNormalizer('in_tad_region')

def create_tad_cleaner():
    return MultiRelationshipCleaner('in_tad_region')

def main():
    # Process eQTL
    print("=" * 60)
    print("PROCESSING eQTL DATA")
    print("=" * 60)
    
    eqtl_df = create_eqtl_ingester().load_all_files()
    print(f"✓ Loaded {len(eqtl_df)} eQTL associations")
    
    eqtl_df = create_eqtl_normalizer().normalize_dataframe(eqtl_df)
    print("✓ Normalized eQTL IDs")
    
    eqtl_df, eqtl_report = create_eqtl_cleaner().clean_dataframe(eqtl_df)
    print(f"✓ Cleaned eQTL data: {eqtl_report['retention_rate']:.1f}% retained")
    
    # Process TAD
    print("\n" + "=" * 60)
    print("PROCESSING TAD DATA")
    print("=" * 60)
    
    tad_df = create_tad_ingester().load_all_files()
    print(f"✓ Loaded {len(tad_df)} TAD associations")
    
    tad_df = create_tad_normalizer().normalize_dataframe(tad_df)
    print("✓ Normalized TAD IDs")
    
    tad_df, tad_report = create_tad_cleaner().clean_dataframe(tad_df)
    print(f"✓ Cleaned TAD data: {tad_report['retention_rate']:.1f}% retained")
    
    # Load to Neo4j
    print("\n" + "=" * 60)
    print("LOADING TO NEO4J")
    print("=" * 60)
    
    loader = MultiRelationshipNeo4jLoader()
    loader.connect()
    # loader.clear_database() 
    loader.create_constraints_and_indexes()
    
    loader.load_dataframe(eqtl_df, 'eqtl_association')
    print("✓ Loaded eQTL data to Neo4j")
    
    loader.load_dataframe(tad_df, 'in_tad_region')
    print("✓ Loaded TAD data to Neo4j")
    
    summary = loader.get_loading_summary()
    print(f"  Total nodes: {sum(summary['nodes_created'].values())}")
    print(f"  Total relationships: {sum(summary['relationships_created'].values())}")
    
    loader.close()
    
    # Export to Prolog
    print("\n" + "=" * 60)
    print("EXPORTING TO PROLOG")
    print("=" * 60)
    
    output_file = Path('../output/all_facts.pl')
    exporter = MultiRelationshipPrologExporter(['eqtl_association', 'in_tad_region'])
    exporter.connect()
    facts = exporter.export_all_facts(output_file)
    exporter.close()
    
    print(f"✓ Exported to {output_file}")
    print(f"  Total facts: {sum(facts.values())}")
    
    print("\n" + "=" * 60)
    print("PIPELINE COMPLETE!")
    print("=" * 60)

if __name__ == '__main__':
    main()
