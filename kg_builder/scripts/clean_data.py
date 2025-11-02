"""
Data Cleaning Module - Step 3 of eQTL KG Pipeline
Cleans normalized data, removes invalid rows, and prepares for graph insertion
"""

import pandas as pd
import numpy as np
import logging
from typing import Dict, List, Tuple, Any, Optional
from pathlib import Path
import json
from config import config

logger = logging.getLogger(__name__)

class DataCleaner:
    """Handles data cleaning and validation for eQTL associations"""
    
    def __init__(self):
        self.cleaning_stats = {
            'initial_rows': 0,
            'final_rows': 0,
            'dropped_missing_gene': 0,
            'dropped_missing_variant': 0,
            'dropped_invalid_pvalue': 0,
            'dropped_duplicates': 0,
            'rows_filled': 0
        }
    
    def clean_dataframe(self, df: pd.DataFrame, 
                       drop_missing_ids: bool = True,
                       validate_pvalues: bool = True,
                       remove_duplicates: bool = True,
                       fill_missing_values: bool = True) -> pd.DataFrame:
        """
        Clean the eQTL DataFrame
        
        Args:
            df: Input DataFrame with normalized IDs
            drop_missing_ids: Whether to drop rows with missing gene/variant IDs
            validate_pvalues: Whether to validate and clean p-values
            remove_duplicates: Whether to remove duplicate associations
            fill_missing_values: Whether to fill missing optional values
            
        Returns:
            Cleaned DataFrame
        """
        logger.info("Starting data cleaning process")
        
        # Initialize stats
        self.cleaning_stats['initial_rows'] = len(df)
        
        # Make a copy to avoid modifying original
        df_clean = df.copy()
        
        # Step 1: Drop rows with missing essential IDs
        if drop_missing_ids:
            df_clean = self._drop_missing_ids(df_clean)
        
        # Step 2: Validate and clean p-values
        if validate_pvalues and 'p_value' in df_clean.columns:
            df_clean = self._clean_pvalues(df_clean)
        
        # Step 3: Remove duplicates
        if remove_duplicates:
            df_clean = self._remove_duplicates(df_clean)
        
        # Step 4: Fill missing values for optional columns
        if fill_missing_values:
            df_clean = self._fill_missing_values(df_clean)
        
        # Step 5: Validate final data
        df_clean = self._validate_final_data(df_clean)
        
        # Update final stats
        self.cleaning_stats['final_rows'] = len(df_clean)
        
        # Log cleaning summary
        self._log_cleaning_summary()
        
        return df_clean
    
    def _drop_missing_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """Drop rows with missing gene_id or variant_id"""
        initial_count = len(df)
        
        # Drop rows with missing gene_id
        missing_gene_mask = df['gene_id'].isna()
        dropped_missing_gene = missing_gene_mask.sum()
        df = df[~missing_gene_mask]
        
        # Drop rows with missing variant_id
        missing_variant_mask = df['variant_id'].isna()
        dropped_missing_variant = missing_variant_mask.sum()
        df = df[~missing_variant_mask]
        
        self.cleaning_stats['dropped_missing_gene'] = dropped_missing_gene
        self.cleaning_stats['dropped_missing_variant'] = dropped_missing_variant
        
        logger.info(f"Dropped {dropped_missing_gene} rows with missing gene_id")
        logger.info(f"Dropped {dropped_missing_variant} rows with missing variant_id")
        
        return df
    
    def _clean_pvalues(self, df: pd.DataFrame) -> pd.DataFrame:
        """Clean and validate p-values"""
        initial_count = len(df)
        
        # Convert p-values to numeric
        df['p_value'] = pd.to_numeric(df['p_value'], errors='coerce')
        
        # Remove invalid p-values (negative, > 1, or NaN in critical analyses)
        invalid_pvalue_mask = (
            (df['p_value'] < 0) | 
            (df['p_value'] > 1) | 
            (df['p_value'].isna() & df['p_value'].notna())  # Keep rows where p_value was originally missing
        )
        
        dropped_invalid_pvalue = invalid_pvalue_mask.sum()
        df = df[~invalid_pvalue_mask]
        
        self.cleaning_stats['dropped_invalid_pvalue'] = dropped_invalid_pvalue
        
        logger.info(f"Dropped {dropped_invalid_pvalue} rows with invalid p-values")
        
        return df
    
    def _remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Remove duplicate associations"""
        initial_count = len(df)
        
        # Define key columns for duplicate detection
        key_cols = ['gene_id', 'variant_id', 'tissue']
        
        # For duplicates, keep the one with the smallest p-value (if available)
        if 'p_value' in df.columns and df['p_value'].notna().any():
            df_sorted = df.sort_values(['gene_id', 'variant_id', 'tissue', 'p_value'])
            df_dedup = df_sorted.drop_duplicates(subset=key_cols, keep='first')
        else:
            df_dedup = df.drop_duplicates(subset=key_cols, keep='first')
        
        dropped_duplicates = initial_count - len(df_dedup)
        self.cleaning_stats['dropped_duplicates'] = dropped_duplicates
        
        logger.info(f"Removed {dropped_duplicates} duplicate associations")
        
        return df_dedup
    
    def _fill_missing_values(self, df: pd.DataFrame) -> pd.DataFrame:
        """Fill missing values for optional columns"""
        rows_filled = 0
        
        # Fill missing p-values with a placeholder
        if 'p_value' in df.columns:
            missing_pvalue_count = df['p_value'].isna().sum()
            if missing_pvalue_count > 0:
                df['p_value'] = df['p_value'].fillna(-1)  # Use -1 as placeholder for missing
                rows_filled += missing_pvalue_count
                logger.info(f"Filled {missing_pvalue_count} missing p-values with placeholder (-1)")
        
        # Fill missing effect sizes
        if 'effect_size' in df.columns:
            missing_effect_count = df['effect_size'].isna().sum()
            if missing_effect_count > 0:
                df['effect_size'] = df['effect_size'].fillna(0)
                rows_filled += missing_effect_count
                logger.info(f"Filled {missing_effect_count} missing effect sizes with 0")
        
        # Ensure essential string columns are not null
        string_columns = ['tissue']
        for col in string_columns:
            if col in df.columns:
                missing_count = df[col].isna().sum()
                if missing_count > 0:
                    df[col] = df[col].fillna('Unknown')
                    rows_filled += missing_count
                    logger.info(f"Filled {missing_count} missing {col} values with 'Unknown'")
        
        # Add dataset source if not present
        if 'dataset' not in df.columns:
            df['dataset'] = 'GTEx_v8'  # Default dataset
            logger.info("Added default dataset column")
        
        self.cleaning_stats['rows_filled'] = rows_filled
        
        return df
    
    def _validate_final_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """Final validation of cleaned data"""
        # Ensure required columns are present
        required_columns = ['gene_id', 'variant_id', 'tissue']
        missing_cols = [col for col in required_columns if col not in df.columns]
        
        if missing_cols:
            raise ValueError(f"Missing required columns after cleaning: {missing_cols}")
        
        # Validate data types
        df = self._ensure_data_types(df)
        
        # Add unique association ID
        df = self._add_association_ids(df)
        
        return df
    
    def _ensure_data_types(self, df: pd.DataFrame) -> pd.DataFrame:
        """Ensure proper data types for all columns"""
        # String columns
        string_cols = ['gene_id', 'variant_id', 'tissue', 'dataset']
        for col in string_cols:
            if col in df.columns:
                df[col] = df[col].astype(str)
        
        # Numeric columns
        if 'p_value' in df.columns:
            df['p_value'] = pd.to_numeric(df['p_value'], errors='coerce')
        
        if 'effect_size' in df.columns:
            df['effect_size'] = pd.to_numeric(df['effect_size'], errors='coerce')
        
        return df
    
    def _add_association_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add unique association IDs for graph nodes"""
        # Create unique association ID based on gene, variant, and tissue
        df['association_id'] = (
            'eqtl_assoc_' + 
            df['gene_id'].str.replace('ENSG', '', regex=False) + '_' +
            df['variant_id'].str.replace('rs', '', regex=False) + '_' +
            df['tissue'].str.lower().str.replace(' ', '_', regex=False)
        )
        
        # Ensure uniqueness by adding suffix if needed
        df['association_id'] = self._ensure_unique_ids(df['association_id'])
        
        return df
    
    def _ensure_unique_ids(self, id_series: pd.Series) -> pd.Series:
        """Ensure all IDs in series are unique by adding suffixes"""
        seen = {}
        unique_ids = []
        
        for id_val in id_series:
            if id_val in seen:
                seen[id_val] += 1
                unique_id = f"{id_val}_{seen[id_val]}"
            else:
                seen[id_val] = 0
                unique_id = id_val
            unique_ids.append(unique_id)
        
        return pd.Series(unique_ids, index=id_series.index)
    
    def _log_cleaning_summary(self):
        """Log summary of cleaning operations"""
        stats = self.cleaning_stats
        
        logger.info("=" * 50)
        logger.info("DATA CLEANING SUMMARY")
        logger.info("=" * 50)
        logger.info(f"Initial rows: {stats['initial_rows']:,}")
        logger.info(f"Final rows: {stats['final_rows']:,}")
        logger.info(f"Rows dropped:")
        logger.info(f"  - Missing gene ID: {stats['dropped_missing_gene']:,}")
        logger.info(f"  - Missing variant ID: {stats['dropped_missing_variant']:,}")
        logger.info(f"  - Invalid p-values: {stats['dropped_invalid_pvalue']:,}")
        logger.info(f"  - Duplicates: {stats['dropped_duplicates']:,}")
        logger.info(f"Rows with filled values: {stats['rows_filled']:,}")
        
        total_dropped = (stats['dropped_missing_gene'] + stats['dropped_missing_variant'] + 
                        stats['dropped_invalid_pvalue'] + stats['dropped_duplicates'])
        retention_rate = (stats['final_rows'] / stats['initial_rows']) * 100 if stats['initial_rows'] > 0 else 0
        
        logger.info(f"Total dropped: {total_dropped:,}")
        logger.info(f"Retention rate: {retention_rate:.1f}%")
        logger.info("=" * 50)
    
    def save_cleaning_report(self, output_path: Path):
        """Save detailed cleaning report to file"""
        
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
        
        # Convert cleaning stats to JSON serializable format
        serializable_stats = convert_types(self.cleaning_stats)
        
        report = {
            'cleaning_statistics': serializable_stats,
            'timestamp': pd.Timestamp.now().isoformat(),
            'retention_rate': float((self.cleaning_stats['final_rows'] / self.cleaning_stats['initial_rows']) * 100)
        }
        
        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        logger.info(f"Cleaning report saved to {output_path}")
    
    def get_quality_metrics(self, df: pd.DataFrame) -> Dict[str, Any]:
        """Calculate data quality metrics for cleaned DataFrame"""
        metrics = {}
        
        # Basic counts
        metrics['total_associations'] = len(df)
        metrics['unique_genes'] = df['gene_id'].nunique()
        metrics['unique_variants'] = df['variant_id'].nunique()
        metrics['unique_tissues'] = df['tissue'].nunique()
        
        # Completeness metrics
        if 'p_value' in df.columns:
            metrics['pvalue_completeness'] = (df['p_value'] != -1).mean()
        
        if 'effect_size' in df.columns:
            metrics['effect_size_completeness'] = df['effect_size'].notna().mean()
        
        # Distribution metrics
        if 'p_value' in df.columns and (df['p_value'] != -1).any():
            valid_pvalues = df[df['p_value'] != -1]['p_value']
            metrics['median_pvalue'] = valid_pvalues.median()
            metrics['significant_associations'] = (valid_pvalues < 0.05).sum()
        
        # Tissue distribution
        tissue_counts = df['tissue'].value_counts()
        metrics['tissue_distribution'] = tissue_counts.to_dict()
        metrics['min_associations_per_tissue'] = tissue_counts.min()
        metrics['max_associations_per_tissue'] = tissue_counts.max()
        
        return metrics

def main():
    """Main function for testing data cleaning"""
    # This would normally be called from the pipeline
    # For testing, create some sample data
    
    sample_data = {
        'gene_id': ['ENSG00000141510', 'ENSG00000141510', None, 'ENSG00000123456'],
        'variant_id': ['rs123456', 'rs123456', 'rs789012', None],
        'tissue': ['Liver', 'Liver', 'Heart', 'Brain'],
        'p_value': [0.001, 0.001, 1.5, 0.05],  # One invalid p-value
        'effect_size': [0.5, 0.5, None, -0.3],
        'dataset': ['GTEx', 'GTEx', 'GTEx', 'GTEx']
    }
    
    df = pd.DataFrame(sample_data)
    logger.info(f"Sample input data:\n{df}")
    
    # Clean the data
    cleaner = DataCleaner()
    cleaned_df = cleaner.clean_dataframe(df)
    
    logger.info(f"Cleaned data:\n{cleaned_df}")
    
    # Get quality metrics
    metrics = cleaner.get_quality_metrics(cleaned_df)
    logger.info(f"Quality metrics: {metrics}")

if __name__ == "__main__":
    main()
