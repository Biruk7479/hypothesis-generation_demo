"""
Multi-Relationship Data Cleaning Module

This module cleans and validates data for multiple relationship types:
- Removes rows with missing critical IDs
- Validates data formats
- Removes duplicates
- Applies relationship-specific quality filters

Each relationship type has its own validation rules.
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional, Tuple
from pathlib import Path
import logging
from config import config

logger = logging.getLogger(__name__)


class MultiRelationshipCleaner:
    """
    Cleans and validates data for multiple relationship types
    
    This class applies both common and relationship-specific cleaning rules.
    """
    
    def __init__(self, relationship_type: str):
        """
        Initialize cleaner for a specific relationship type
        
        Args:
            relationship_type: Type of relationship
        """
        self.relationship_type = relationship_type
        self.cleaning_report = {
            'initial_rows': 0,
            'final_rows': 0,
            'rows_dropped': {},
            'relationship_type': relationship_type,
        }
        
        logger.info(f"Initialized cleaner for {relationship_type}")
    
    def clean_dataframe(self, df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict]:
        """
        Clean DataFrame based on relationship type
        
        Args:
            df: Input DataFrame
            
        Returns:
            Tuple of (cleaned DataFrame, cleaning report)
        """
        if df.empty:
            logger.warning("Empty DataFrame provided for cleaning")
            return df, self.cleaning_report
        
        self.cleaning_report['initial_rows'] = len(df)
        logger.info(f"Starting data cleaning: {len(df)} rows")
        
        # Apply common cleaning steps
        df = self._remove_missing_critical_ids(df)
        df = self._remove_duplicates(df)
        
        # Apply relationship-specific cleaning
        if self.relationship_type == 'eqtl_association':
            df = self._clean_eqtl_data(df)
        elif self.relationship_type == 'in_tad_region':
            df = self._clean_tad_data(df)
        
        # Add dataset identifier if not present
        if 'dataset' not in df.columns:
            df['dataset'] = 'default'
            logger.info("Added default dataset column")
        
        self.cleaning_report['final_rows'] = len(df)
        self.cleaning_report['total_dropped'] = self.cleaning_report['initial_rows'] - self.cleaning_report['final_rows']
        
        retention_rate = (self.cleaning_report['final_rows'] / self.cleaning_report['initial_rows'] * 100) if self.cleaning_report['initial_rows'] > 0 else 0
        self.cleaning_report['retention_rate'] = retention_rate
        
        self._log_cleaning_summary()
        
        return df, self.cleaning_report
    
    def _remove_missing_critical_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove rows with missing critical identifiers"""
        initial_count = len(df)
        
        # Check for gene_id (required for all relationships)
        if 'gene_id_normalized' in df.columns:
            gene_col = 'gene_id_normalized'
        elif 'gene_id' in df.columns:
            gene_col = 'gene_id'
        else:
            logger.warning("No gene_id column found")
            return df
        
        df = df[df[gene_col].notna()]
        dropped = initial_count - len(df)
        self.cleaning_report['rows_dropped']['missing_gene_id'] = dropped
        logger.info(f"Dropped {dropped} rows with missing gene_id")
        
        # Relationship-specific critical IDs
        if self.relationship_type == 'eqtl_association':
            # Variant ID is critical for eQTL
            if 'variant_id_normalized' in df.columns:
                variant_col = 'variant_id_normalized'
            elif 'variant_id' in df.columns:
                variant_col = 'variant_id'
            else:
                logger.warning("No variant_id column found for eQTL data")
                return df
            
            initial_count = len(df)
            df = df[df[variant_col].notna()]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['missing_variant_id'] = dropped
            logger.info(f"Dropped {dropped} rows with missing variant_id")
        
        elif self.relationship_type == 'in_tad_region':
            # TAD region is critical for TAD data
            if 'tad_region_normalized' in df.columns:
                tad_col = 'tad_region_normalized'
            elif 'tad_region' in df.columns:
                tad_col = 'tad_region'
            else:
                logger.warning("No tad_region column found for TAD data")
                return df
            
            initial_count = len(df)
            df = df[df[tad_col].notna()]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['missing_tad_region'] = dropped
            logger.info(f"Dropped {dropped} rows with missing tad_region")
        
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate rows based on relationship-specific keys"""
        initial_count = len(df)
        
        if self.relationship_type == 'eqtl_association':
            # For eQTL: duplicate is same variant-gene-tissue combination
            subset_cols = []
            if 'variant_id_normalized' in df.columns:
                subset_cols.append('variant_id_normalized')
            elif 'variant_id' in df.columns:
                subset_cols.append('variant_id')
            
            if 'gene_id_normalized' in df.columns:
                subset_cols.append('gene_id_normalized')
            elif 'gene_id' in df.columns:
                subset_cols.append('gene_id')
            
            if 'tissue' in df.columns:
                subset_cols.append('tissue')
            
            if subset_cols:
                df = df.drop_duplicates(subset=subset_cols)
        
        elif self.relationship_type == 'in_tad_region':
            # For TAD: duplicate is same gene-TAD-tissue combination
            subset_cols = []
            if 'gene_id_normalized' in df.columns:
                subset_cols.append('gene_id_normalized')
            elif 'gene_id' in df.columns:
                subset_cols.append('gene_id')
            
            if 'tad_region_normalized' in df.columns:
                subset_cols.append('tad_region_normalized')
            elif 'tad_region' in df.columns:
                subset_cols.append('tad_region')
            
            if 'tissue' in df.columns:
                subset_cols.append('tissue')
            
            if subset_cols:
                df = df.drop_duplicates(subset=subset_cols)
        else:
            # Generic deduplication
            df = df.drop_duplicates()
        
        dropped = initial_count - len(df)
        self.cleaning_report['rows_dropped']['duplicates'] = dropped
        logger.info(f"Removed {dropped} duplicate associations")
        
        return df
    
    def _clean_eqtl_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply eQTL-specific cleaning rules
        
        Quality filters:
        - Valid p-values (0 < p <= 1)
        - Valid effect sizes (finite numbers)
        - Valid tissue names
        """
        initial_count = len(df)
        
        # Clean p-values
        if 'p_value' in df.columns:
            # Remove invalid p-values
            valid_pval_mask = (df['p_value'] > 0) & (df['p_value'] <= 1) & df['p_value'].notna()
            df = df[valid_pval_mask]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['invalid_p_values'] = dropped
            logger.info(f"Dropped {dropped} rows with invalid p-values")
            initial_count = len(df)
        
        # Clean effect sizes
        if 'effect_size' in df.columns:
            # Remove infinite or NaN effect sizes
            valid_effect_mask = np.isfinite(df['effect_size'])
            df = df[valid_effect_mask]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['invalid_effect_sizes'] = dropped
            logger.info(f"Dropped {dropped} rows with invalid effect sizes")
            initial_count = len(df)
        
        # Clean tissue names
        if 'tissue' in df.columns:
            df = df[df['tissue'].notna() & (df['tissue'] != '')]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['missing_tissue'] = dropped
            logger.info(f"Dropped {dropped} rows with missing tissue")
        
        return df
    
    def _clean_tad_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Apply TAD-specific cleaning rules
        
        Quality filters:
        - Valid genomic coordinates (start < end)
        - Valid chromosome names
        - Valid tissue names
        """
        initial_count = len(df)
        
        # Ensure gene_id column exists (critical for Neo4j loading)
        if 'gene_id' not in df.columns:
            logger.error("gene_id column missing in TAD data!")
            self.cleaning_report['errors'] = self.cleaning_report.get('errors', [])
            self.cleaning_report['errors'].append('gene_id column missing')
            return df
        
        # Clean genomic coordinates
        if all(col in df.columns for col in ['start', 'end']):
            # Remove rows where start >= end
            valid_coords_mask = df['start'] < df['end']
            df = df[valid_coords_mask]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['invalid_coordinates'] = dropped
            logger.info(f"Dropped {dropped} rows with invalid genomic coordinates")
            initial_count = len(df)
            
            # Remove rows with negative coordinates
            valid_positive_mask = (df['start'] >= 0) & (df['end'] >= 0)
            df = df[valid_positive_mask]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['negative_coordinates'] = dropped
            logger.info(f"Dropped {dropped} rows with negative coordinates")
            initial_count = len(df)
        
        # Clean chromosome names
        if 'chr' in df.columns:
            # Remove invalid chromosome names
            valid_chr_pattern = df['chr'].str.match(r'^(chr)?([0-9]{1,2}|[XYM]|MT)$', case=False, na=False)
            df = df[valid_chr_pattern]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['invalid_chromosomes'] = dropped
            logger.info(f"Dropped {dropped} rows with invalid chromosome names")
            initial_count = len(df)
        
        # Clean tissue names
        if 'tissue' in df.columns:
            df = df[df['tissue'].notna() & (df['tissue'] != '')]
            dropped = initial_count - len(df)
            self.cleaning_report['rows_dropped']['missing_tissue'] = dropped
            logger.info(f"Dropped {dropped} rows with missing tissue")
        
        return df
    
    def _log_cleaning_summary(self):
        """Log a summary of the cleaning process"""
        logger.info("=" * 50)
        logger.info("DATA CLEANING SUMMARY")
        logger.info("=" * 50)
        logger.info(f"Relationship type: {self.relationship_type}")
        logger.info(f"Initial rows: {self.cleaning_report['initial_rows']:,}")
        logger.info(f"Final rows: {self.cleaning_report['final_rows']:,}")
        logger.info(f"Retention rate: {self.cleaning_report['retention_rate']:.1f}%")
        logger.info("Rows dropped:")
        for reason, count in self.cleaning_report['rows_dropped'].items():
            logger.info(f"  - {reason}: {count}")
        logger.info(f"Total dropped: {self.cleaning_report['total_dropped']}")
        logger.info("=" * 50)
    
    def save_cleaning_report(self, output_path: Optional[Path] = None):
        """
        Save cleaning report to JSON file
        
        Args:
            output_path: Path to save report (defaults to logs directory)
        """
        if output_path is None:
            output_path = config.logs_dir / f'cleaning_report_{self.relationship_type}.json'
        
        import json
        with open(output_path, 'w') as f:
            json.dump(self.cleaning_report, f, indent=2)
        
        logger.info(f"Cleaning report saved to {output_path}")


# Convenience functions
def create_eqtl_cleaner() -> MultiRelationshipCleaner:
    """Create a cleaner for eQTL associations"""
    return MultiRelationshipCleaner('eqtl_association')


def create_tad_cleaner() -> MultiRelationshipCleaner:
    """Create a cleaner for TAD regions"""
    return MultiRelationshipCleaner('in_tad_region')
