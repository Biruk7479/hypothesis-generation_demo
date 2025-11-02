"""
Main eQTL Knowledge Graph Pipeline
Orchestrates the complete pipeline from data ingestion to Prolog fact extraction
"""

import argparse
import sys
from pathlib import Path
import logging
import json
import time
from datetime import datetime
from typing import Dict, Any, Optional
import pandas as pd

# Import pipeline modules
from config import config, logger
from scripts.data_ingestion import DataIngester
from scripts.normalize_ids import IDNormalizer
from scripts.clean_data import DataCleaner
from scripts.load_to_neo4j import Neo4jManager
from scripts.export_prolog import PrologFactExtractor
import sys
sys.path.append(str(Path(__file__).parent / "scripts-II" / "amie_integration"))
from amie_integration import AMIEIntegration

class EQTLPipeline:
    """Main pipeline orchestrator for eQTL Knowledge Graph construction"""
    
    def __init__(self, config_override: Optional[Dict] = None):
        """
        Initialize the pipeline
        
        Args:
            config_override: Optional configuration overrides
        """
        self.start_time = None
        self.pipeline_stats = {}
        
        # Initialize components
        self.data_ingester = DataIngester()
        self.id_normalizer = IDNormalizer()
        self.data_cleaner = DataCleaner()
        self.neo4j_manager = Neo4jManager()
        self.prolog_extractor = None  # Will be initialized when needed
        
        logger.info("eQTL Knowledge Graph Pipeline initialized")
    
    def run_full_pipeline(self, 
                         clear_database: bool = False,
                         skip_normalization: bool = False,
                         skip_neo4j: bool = False,
                         skip_prolog: bool = False) -> Dict[str, Any]:
        """
        Run the complete pipeline from start to finish
        
        Args:
            clear_database: Whether to clear Neo4j database before loading
            skip_normalization: Skip ID normalization (use if already done)
            skip_neo4j: Skip Neo4j loading (for testing)
            skip_prolog: Skip Prolog fact extraction
            
        Returns:
            Dictionary with pipeline execution statistics
        """
        logger.info("Starting full eQTL Knowledge Graph Pipeline")
        self.start_time = time.time()
        
        try:
            # Step 1: Data Ingestion
            logger.info("=" * 60)
            logger.info("STEP 1: DATA INGESTION")
            logger.info("=" * 60)
            
            raw_df = self.data_ingester.load_all_files()
            ingestion_stats = self.data_ingester.get_summary_stats(raw_df)
            self.pipeline_stats['ingestion'] = ingestion_stats
            
            # Save raw data
            raw_output_path = config.output_dir / "01_raw_eqtl_data.csv"
            raw_df.to_csv(raw_output_path, index=False)
            logger.info(f"Raw data saved to {raw_output_path}")
            
            # Step 2: ID Normalization
            if not skip_normalization:
                logger.info("=" * 60)
                logger.info("STEP 2: ID NORMALIZATION")
                logger.info("=" * 60)
                
                normalized_df = self.id_normalizer.normalize_dataframe(raw_df)
                
                # Save normalized data
                norm_output_path = config.output_dir / "02_normalized_eqtl_data.csv"
                normalized_df.to_csv(norm_output_path, index=False)
                logger.info(f"Normalized data saved to {norm_output_path}")
                
                self.pipeline_stats['normalization'] = {
                    'genes_normalized': normalized_df['gene_normalized'].sum(),
                    'variants_normalized': normalized_df['variant_normalized'].sum(),
                    'total_rows': len(normalized_df)
                }
            else:
                logger.info("Skipping ID normalization as requested")
                normalized_df = raw_df
            
            # Step 3: Data Cleaning
            logger.info("=" * 60)
            logger.info("STEP 3: DATA CLEANING")
            logger.info("=" * 60)
            
            cleaned_df = self.data_cleaner.clean_dataframe(normalized_df)
            
            # Save cleaned data
            clean_output_path = config.output_dir / "03_cleaned_eqtl_data.csv"
            cleaned_df.to_csv(clean_output_path, index=False)
            logger.info(f"Cleaned data saved to {clean_output_path}")
            
            # Save cleaning report
            cleaning_report_path = config.logs_dir / "cleaning_report.json"
            self.data_cleaner.save_cleaning_report(cleaning_report_path)
            
            self.pipeline_stats['cleaning'] = self.data_cleaner.cleaning_stats
            
            # Get quality metrics
            quality_metrics = self.data_cleaner.get_quality_metrics(cleaned_df)
            self.pipeline_stats['quality_metrics'] = quality_metrics
            
            # Step 4: Neo4j Graph Creation
            if not skip_neo4j:
                logger.info("=" * 60)
                logger.info("STEP 4: NEO4J GRAPH CREATION")
                logger.info("=" * 60)
                
                # Connect to Neo4j
                self.neo4j_manager.connect()
                
                # Clear database if requested
                if clear_database:
                    logger.warning("Clearing Neo4j database as requested")
                    self.neo4j_manager.clear_database(confirm=True)
                
                # Create constraints and indexes
                self.neo4j_manager.create_constraints_and_indexes()
                
                # Create the graph
                graph_stats = self.neo4j_manager.create_graph_from_dataframe(cleaned_df)
                self.pipeline_stats['neo4j_creation'] = graph_stats.__dict__
                
                # Get final graph statistics
                final_graph_stats = self.neo4j_manager.get_graph_statistics()
                self.pipeline_stats['neo4j_final_stats'] = final_graph_stats
                
                logger.info("Neo4j graph creation completed successfully")
            else:
                logger.info("Skipping Neo4j graph creation as requested")
            
            # Step 5: Prolog Fact Extraction
            if not skip_prolog and not skip_neo4j:
                logger.info("=" * 60)
                logger.info("STEP 5: PROLOG FACT EXTRACTION")
                logger.info("=" * 60)
                
                self.prolog_extractor = PrologFactExtractor(self.neo4j_manager)
                
                # Extract all facts
                prolog_output_path = config.output_dir / "eqtl_facts.pl"
                fact_counts = self.prolog_extractor.extract_all_facts(prolog_output_path)
                self.pipeline_stats['prolog_extraction'] = fact_counts
                
                # Validate the generated facts
                is_valid = self.prolog_extractor.validate_prolog_facts(prolog_output_path)
                self.pipeline_stats['prolog_validation'] = is_valid
                
                logger.info(f"Prolog facts extracted to {prolog_output_path}")
                logger.info(f"Prolog facts validation: {'PASSED' if is_valid else 'FAILED'}")
                
                # Step 6: AMIE Rule Mining
                logger.info("=" * 60)
                logger.info("STEP 6: AMIE RULE MINING")
                logger.info("=" * 60)
                
                try:
                    amie = AMIEIntegration(
                        amie_jar_path="scripts-II/amie_integration/tools/amie3.5.1.jar",
                        output_dir=config.output_dir / "amie_rules",
                        neo4j_config={
                            'uri': config.neo4j_uri,
                            'user': config.neo4j_username, 
                            'password': config.neo4j_password
                        }
                    )
                    
                    # Export facts to TSV
                    logger.info("  Step 6.1: Exporting facts to TSV format...")
                    tsv_path = amie.export_facts_to_tsv()
                    
                    # Run AMIE rule mining
                    logger.info("  Step 6.2: Running AMIE rule mining...")
                    rules_path = amie.run_amie(
                        min_support=10,  # Minimum support for biological significance
                        min_confidence=0.1,  # 10% confidence threshold
                        max_rule_length=3  # Allow more complex rules
                    )
                    
                    # Parse AMIE output
                    logger.info("  Step 6.3: Parsing AMIE rules...")
                    parsed_rules = amie.parse_amie_output(rules_path)
                    
                    # Convert to Prolog
                    logger.info("  Step 6.4: Converting rules to Prolog...")
                    prolog_rules_path = amie.convert_to_prolog(parsed_rules)
                    
                    self.pipeline_stats['amie_rule_mining'] = {
                        'total_rules_discovered': len(parsed_rules),
                        'tsv_export_path': str(tsv_path),
                        'amie_rules_path': str(rules_path),
                        'prolog_rules_path': str(prolog_rules_path)
                    }
                    
                    logger.info(f"AMIE rule mining completed: {len(parsed_rules)} rules discovered")
                    logger.info(f"Prolog rules saved to: {prolog_rules_path}")
                    
                except Exception as e:
                    logger.error(f"AMIE rule mining failed: {str(e)}")
                    logger.info("Continuing pipeline without rule mining...")
                    self.pipeline_stats['amie_rule_mining'] = {'error': str(e)}
                    
            else:
                logger.info("Skipping Prolog fact extraction")
            
            # Pipeline completion
            total_time = time.time() - self.start_time
            self.pipeline_stats['total_execution_time'] = total_time
            
            logger.info("=" * 60)
            logger.info("PIPELINE COMPLETED SUCCESSFULLY")
            logger.info("=" * 60)
            logger.info(f"Total execution time: {total_time:.2f} seconds")
            
            # Save pipeline statistics
            self._save_pipeline_stats()
            
            return self.pipeline_stats
            
        except Exception as e:
            logger.error(f"Pipeline failed: {str(e)}")
            raise
        finally:
            # Clean up connections
            if hasattr(self, 'neo4j_manager') and self.neo4j_manager.driver:
                self.neo4j_manager.close()
    
    def run_data_only_pipeline(self) -> Dict[str, Any]:
        """
        Run only data processing steps (no Neo4j or Prolog)
        Useful for data validation and testing
        """
        logger.info("Starting data-only pipeline (ingestion + normalization + cleaning)")
        
        # Step 1: Data Ingestion
        raw_df = self.data_ingester.load_all_files()
        
        # Step 2: ID Normalization
        normalized_df = self.id_normalizer.normalize_dataframe(raw_df)
        
        # Step 3: Data Cleaning
        cleaned_df = self.data_cleaner.clean_dataframe(normalized_df)
        
        # Save final processed data
        output_path = config.output_dir / "processed_eqtl_data.csv"
        cleaned_df.to_csv(output_path, index=False)
        logger.info(f"Processed data saved to {output_path}")
        
        return {
            'raw_associations': len(raw_df),
            'cleaned_associations': len(cleaned_df),
            'unique_genes': cleaned_df['gene_id'].nunique(),
            'unique_variants': cleaned_df['variant_id'].nunique(),
            'unique_tissues': cleaned_df['tissue'].nunique()
        }
    
    def create_tissue_specific_graph(self, tissue_name: str) -> Dict[str, Any]:
        """
        Create a graph for a specific tissue only
        
        Args:
            tissue_name: Name of tissue to process
            
        Returns:
            Statistics for the tissue-specific graph
        """
        logger.info(f"Creating tissue-specific graph for: {tissue_name}")
        
        # Run data processing pipeline
        stats = self.run_data_only_pipeline()
        
        # Load cleaned data and filter by tissue
        processed_data_path = config.output_dir / "processed_eqtl_data.csv"
        df = pd.read_csv(processed_data_path)
        
        tissue_df = df[df['tissue'] == tissue_name].copy()
        
        if len(tissue_df) == 0:
            raise ValueError(f"No data found for tissue: {tissue_name}")
        
        logger.info(f"Found {len(tissue_df)} associations for {tissue_name}")
        
        # Create Neo4j graph
        self.neo4j_manager.connect()
        self.neo4j_manager.clear_database(confirm=True)
        self.neo4j_manager.create_constraints_and_indexes()
        
        graph_stats = self.neo4j_manager.create_graph_from_dataframe(tissue_df)
        
        # Extract Prolog facts
        self.prolog_extractor = PrologFactExtractor(self.neo4j_manager)
        
        prolog_output_path = config.output_dir / f"{tissue_name.lower()}_eqtl_facts.pl"
        fact_counts = self.prolog_extractor.extract_tissue_specific_facts(
            tissue_name, prolog_output_path
        )
        
        self.neo4j_manager.close()
        
        return {
            'tissue': tissue_name,
            'associations': len(tissue_df),
            'graph_stats': graph_stats.__dict__,
            'fact_counts': fact_counts
        }
    
    def _save_pipeline_stats(self):
        """Save pipeline statistics to JSON file"""
        stats_file = config.logs_dir / f"pipeline_stats_{int(time.time())}.json"
        
        # Add pipeline metadata
        self.pipeline_stats['pipeline_metadata'] = {
            'execution_date': datetime.now().isoformat(),
            'pipeline_version': '1.0',
            'config': {
                'data_directory': str(config.eqtl_data_dir),
                'neo4j_uri': config.neo4j_uri
            }
        }
        
        # Convert numpy/pandas types to JSON serializable types
        def convert_types(obj):
            """Convert numpy/pandas types to JSON serializable types"""
            import numpy as np
            if isinstance(obj, (np.integer, np.int64, np.int32)):
                return int(obj)
            elif isinstance(obj, (np.floating, np.float64, np.float32)):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, dict):
                return {key: convert_types(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_types(item) for item in obj]
            else:
                return obj
        
        # Convert all stats to JSON serializable format
        json_serializable_stats = convert_types(self.pipeline_stats)
        
        with open(stats_file, 'w') as f:
            json.dump(json_serializable_stats, f, indent=2, default=str)
        
        logger.info(f"Pipeline statistics saved to {stats_file}")
    
    def get_pipeline_summary(self) -> str:
        """Get a human-readable summary of pipeline execution"""
        if not self.pipeline_stats:
            return "Pipeline has not been executed yet"
        
        summary_lines = [
            "eQTL Knowledge Graph Pipeline Summary",
            "=" * 50,
            ""
        ]
        
        # Data processing summary
        if 'ingestion' in self.pipeline_stats:
            ingestion = self.pipeline_stats['ingestion']
            summary_lines.extend([
                "Data Ingestion:",
                f"  Total associations: {ingestion.get('total_associations', 'N/A'):,}",
                f"  Unique genes: {ingestion.get('unique_genes', 'N/A'):,}",
                f"  Unique variants: {ingestion.get('unique_variants', 'N/A'):,}",
                f"  Tissues: {len(ingestion.get('tissues', []))}",
                ""
            ])
        
        # Cleaning summary
        if 'cleaning' in self.pipeline_stats:
            cleaning = self.pipeline_stats['cleaning']
            summary_lines.extend([
                "Data Cleaning:",
                f"  Initial rows: {cleaning.get('initial_rows', 'N/A'):,}",
                f"  Final rows: {cleaning.get('final_rows', 'N/A'):,}",
                f"  Retention rate: {(cleaning.get('final_rows', 0) / max(cleaning.get('initial_rows', 1), 1) * 100):.1f}%",
                ""
            ])
        
        # Neo4j summary
        if 'neo4j_creation' in self.pipeline_stats:
            neo4j = self.pipeline_stats['neo4j_creation']
            summary_lines.extend([
                "Neo4j Graph Creation:",
                f"  Tissues: {neo4j.get('tissues_created', 'N/A'):,}",
                f"  Genes: {neo4j.get('genes_created', 'N/A'):,}",
                f"  Variants: {neo4j.get('variants_created', 'N/A'):,}",
                f"  Associations: {neo4j.get('associations_created', 'N/A'):,}",
                ""
            ])
        
        # Prolog summary
        if 'prolog_extraction' in self.pipeline_stats:
            prolog = self.pipeline_stats['prolog_extraction']
            total_facts = sum(prolog.values())
            summary_lines.extend([
                "Prolog Fact Extraction:",
                f"  Total facts: {total_facts:,}",
                f"  Validation: {'PASSED' if self.pipeline_stats.get('prolog_validation', False) else 'FAILED'}",
                ""
            ])
        
        # AMIE Rule Mining summary
        if 'amie_rule_mining' in self.pipeline_stats:
            amie = self.pipeline_stats['amie_rule_mining']
            if 'error' in amie:
                summary_lines.extend([
                    "AMIE Rule Mining:",
                    f"  Status: FAILED ({amie['error']})",
                    ""
                ])
            else:
                summary_lines.extend([
                    "AMIE Rule Mining:",
                    f"  Rules discovered: {amie.get('total_rules_discovered', 'N/A'):,}",
                    f"  Prolog rules: {Path(amie.get('prolog_rules_path', 'N/A')).name if amie.get('prolog_rules_path') else 'N/A'}",
                    ""
                ])
        
        # Execution time
        if 'total_execution_time' in self.pipeline_stats:
            exec_time = self.pipeline_stats['total_execution_time']
            summary_lines.append(f"Total execution time: {exec_time:.2f} seconds")
        
        return "\n".join(summary_lines)

def main():
    """Main function with command-line interface"""
    parser = argparse.ArgumentParser(
        description="eQTL Knowledge Graph Pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Run full pipeline
  python main_pipeline.py --full
  
  # Run data processing only
  python main_pipeline.py --data-only
  
  # Run full pipeline with database clearing
  python main_pipeline.py --full --clear-db
  
  # Create tissue-specific graph
  python main_pipeline.py --tissue Liver
  
  # Skip certain steps
  python main_pipeline.py --full --skip-normalization --skip-prolog
        """
    )
    
    # Pipeline mode arguments
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument('--full', action='store_true', 
                           help='Run the complete pipeline')
    mode_group.add_argument('--data-only', action='store_true',
                           help='Run data processing only (no Neo4j/Prolog)')
    mode_group.add_argument('--tissue', type=str,
                           help='Create graph for specific tissue only')
    
    # Pipeline options
    parser.add_argument('--clear-db', action='store_true',
                       help='Clear Neo4j database before loading')
    parser.add_argument('--skip-normalization', action='store_true',
                       help='Skip ID normalization step')
    parser.add_argument('--skip-neo4j', action='store_true',
                       help='Skip Neo4j graph creation')
    parser.add_argument('--skip-prolog', action='store_true',
                       help='Skip Prolog fact extraction')
    
    # Utility arguments
    parser.add_argument('--verbose', '-v', action='store_true',
                       help='Enable verbose logging')
    parser.add_argument('--data-dir', type=Path,
                       help='Override data directory path')
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.setLevel(logging.DEBUG)
    
    # Override data directory if specified
    if args.data_dir:
        config.eqtl_data_dir = args.data_dir
        logger.info(f"Using custom data directory: {args.data_dir}")
    
    try:
        # Initialize pipeline
        pipeline = EQTLPipeline()
        
        # Execute based on mode
        if args.full:
            stats = pipeline.run_full_pipeline(
                clear_database=args.clear_db,
                skip_normalization=args.skip_normalization,
                skip_neo4j=args.skip_neo4j,
                skip_prolog=args.skip_prolog
            )
            
            # Print summary
            print("\n" + pipeline.get_pipeline_summary())
            
        elif args.data_only:
            stats = pipeline.run_data_only_pipeline()
            
            print(f"\nData processing completed:")
            print(f"  Raw associations: {stats['raw_associations']:,}")
            print(f"  Cleaned associations: {stats['cleaned_associations']:,}")
            print(f"  Unique genes: {stats['unique_genes']:,}")
            print(f"  Unique variants: {stats['unique_variants']:,}")
            print(f"  Unique tissues: {stats['unique_tissues']:,}")
            
        elif args.tissue:
            stats = pipeline.create_tissue_specific_graph(args.tissue)
            
            print(f"\nTissue-specific graph created for: {args.tissue}")
            print(f"  Associations: {stats['associations']:,}")
            print(f"  Nodes created: {sum(stats['graph_stats'].values()):,}")
            print(f"  Prolog facts: {sum(stats['fact_counts'].values()):,}")
        
        logger.info("Pipeline execution completed successfully")
        sys.exit(0)
        
    except Exception as e:
        logger.error(f"Pipeline execution failed: {str(e)}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
