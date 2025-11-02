"""
Data Ingestion Module - Step 1 of eQTL KG Pipeline
Reads all tissue-specific eQTL files and creates a unified DataFrame
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import re
import logging
from config import config

logger = logging.getLogger(__name__)

class DataIngester:
    """Handles ingestion of eQTL data files from multiple tissues"""
    
    def __init__(self, data_directory: Optional[Path] = None):
        self.data_dir = data_directory or config.eqtl_data_dir
        self.supported_extensions = ['.txt', '.tsv', '.csv']
        
    def discover_files(self) -> List[Tuple[str, Path]]:
        """
        Discover all eQTL data files and extract tissue names
        
        Returns:
            List of tuples (tissue_name, file_path)
        """
        files = []
        
        for ext in self.supported_extensions:
            pattern = f"*{ext}"
            found_files = list(self.data_dir.glob(pattern))
            
            for file_path in found_files:
                tissue_name = self._extract_tissue_name(file_path.stem)
                files.append((tissue_name, file_path))
                logger.info(f"Discovered file: {file_path} -> Tissue: {tissue_name}")
        
        logger.info(f"Total files discovered: {len(files)}")
        return files
    
    def _extract_tissue_name(self, filename: str) -> str:
        """
        Extract tissue name from filename
        
        Examples:
        - "Adipose_Subcutaneous.v8.egenes.txt" -> "Adipose_Subcutaneous"
        - "liver_eqtl_data.tsv" -> "Liver"
        - "brain.txt" -> "Brain"
        """
        # Remove common suffixes
        clean_name = re.sub(r'\.(v\d+\.)?egenes$', '', filename, flags=re.IGNORECASE)
        clean_name = re.sub(r'_eqtl(_data)?$', '', clean_name, flags=re.IGNORECASE)
        
        # Convert to title case and replace underscores
        tissue_name = clean_name.replace('_', ' ').title().replace(' ', '_')
        
        return tissue_name
    
    def load_single_file(self, file_path: Path, tissue_name: str) -> pd.DataFrame:
        """
        Load a single eQTL file and standardize column names
        
        Args:
            file_path: Path to the data file
            tissue_name: Name of the tissue
            
        Returns:
            Standardized DataFrame
        """
        try:
            # Determine separator
            sep = '\t' if file_path.suffix in ['.txt', '.tsv'] else ','
            
            # Read file
            df = pd.read_csv(file_path, sep=sep, low_memory=False)
            logger.info(f"Loaded {file_path}: {len(df)} rows, {len(df.columns)} columns")
            
            # Standardize column names
            df = self._standardize_columns(df)
            
            # Add tissue information
            df['tissue'] = tissue_name
            df['source_file'] = str(file_path)
            
            logger.info(f"Standardized columns for {tissue_name}: {list(df.columns)}")
            return df
            
        except Exception as e:
            logger.error(f"Failed to load {file_path}: {str(e)}")
            raise
    
    def _standardize_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Standardize column names to common format
        
        Expected standard columns:
        - gene_id: Ensembl gene ID or gene symbol
        - variant_id: SNP ID (rsID or chromosomal position)
        - p_value: Association p-value
        - effect_size: Effect size (beta coefficient)
        """
        column_mapping = {}
        
        # Gene ID mappings
        gene_patterns = [
            r'gene.*id', r'gene.*symbol', r'gencode.*id', 
            r'ensembl.*gene', r'^gene$', r'gene_name'
        ]
        
        # P-value mappings
        pvalue_patterns = [
            r'p.*value', r'pval', r'^p$', r'nominal.*p', r'adj.*p'
        ]
        
        # Effect size mappings
        effect_patterns = [
            r'effect.*size', r'beta', r'slope', r'coefficient', r'log.*fc'
        ]
        
        # First pass: ALWAYS check for exact rs_id_dbSNP151_GRCh38p7 column (contains rsIDs like rs769952832)
        rsid_column_found = False
        rsid_column_name = None
        if 'rs_id_dbSNP151_GRCh38p7' in df.columns:
            column_mapping['rs_id_dbSNP151_GRCh38p7'] = 'variant_id'
            rsid_column_found = True
            rsid_column_name = 'rs_id_dbSNP151_GRCh38p7'
            logger.info(f"Using rs_id_dbSNP151_GRCh38p7 column as variant_id")
        else:
            # Second pass: Look for any rsID-like column
            for col in df.columns:
                if 'rs_id' in col.lower() or 'rsid' in col.lower() or 'dbsnp' in col.lower():
                    column_mapping[col] = 'variant_id'
                    rsid_column_found = True
                    rsid_column_name = col
                    logger.info(f"Using rsID column '{col}' as variant_id")
                    break  # Found rsID column, stop looking
        
        # Map remaining columns (skip variant mapping if rsID found)
        for col in df.columns:
            col_lower = col.lower().replace('_', '').replace('-', '')
            
            if self._matches_patterns(col_lower, gene_patterns) and 'gene_id' not in column_mapping.values():
                column_mapping[col] = 'gene_id'
            elif not rsid_column_found and 'variant' in col.lower() and 'id' in col.lower() and 'variant_id' not in column_mapping.values():
                # Only map generic variant columns if we didn't find an rsID column
                column_mapping[col] = 'variant_id'
            elif rsid_column_found and 'variant' in col.lower() and 'id' in col.lower():
                # If we found an rsID column, rename the positional variant column to avoid conflicts
                column_mapping[col] = 'variant_pos_id'
                logger.info(f"Renaming positional variant column '{col}' to 'variant_pos_id' to avoid conflict with rsID column")
            elif self._matches_patterns(col_lower, pvalue_patterns) and 'p_value' not in column_mapping.values():
                column_mapping[col] = 'p_value'
            elif self._matches_patterns(col_lower, effect_patterns) and 'effect_size' not in column_mapping.values():
                column_mapping[col] = 'effect_size'
        
        # Apply mappings
        logger.info(f"Column mappings: {column_mapping}")
        df = df.rename(columns=column_mapping)
        
        # Ensure required columns exist (fill with None if missing)
        required_cols = ['gene_id', 'variant_id']
        for col in required_cols:
            if col not in df.columns:
                logger.warning(f"Required column '{col}' not found. Adding empty column.")
                df[col] = None
        
        # Post-processing: If variant_id is not rsID-like, try to detect a better column automatically
        def _looks_like_rsid_value(val: str) -> bool:
            if pd.isna(val):
                return False
            s = str(val).strip()
            return bool(re.match(r'^rs\d+$', s, re.IGNORECASE))
        
        try:
            # Sanitize current variant_id if it exists
            if 'variant_id' in df.columns:
                # Handle potential duplicate columns by taking only the first
                if isinstance(df['variant_id'], pd.DataFrame):
                    logger.warning("variant_id column is duplicated, taking first occurrence")
                    df['variant_id'] = df['variant_id'].iloc[:, 0]
                
                df['variant_id'] = df['variant_id'].astype(str).str.strip()
            
            # Skip heuristic detection if we already found and mapped an rsID column
            if rsid_column_found:
                logger.info("Skipping heuristic rsID detection since rsID column was already mapped")
                return df
            
            # Check fraction of rsID-like values in current variant_id
            rs_fraction = 0.0
            if 'variant_id' in df.columns and len(df):
                sample = df['variant_id'].head(1000)
                rs_fraction = (sample.apply(_looks_like_rsid_value).sum()) / max(len(sample), 1)
            
            if rs_fraction < 0.5:
                # Try to find a better column that predominantly holds rsIDs
                candidate_col = None
                best_fraction = 0.0
                for col in df.columns:
                    if col == 'variant_id':
                        continue
                    
                    col_series = df[col]
                    if isinstance(col_series, pd.DataFrame):
                        col_series = col_series.iloc[:, 0]
                    
                    sample = col_series.head(1000)
                    frac = (sample.apply(_looks_like_rsid_value).sum()) / max(len(sample), 1)
                    if frac > best_fraction:
                        best_fraction = frac
                        candidate_col = col
                
                if candidate_col and best_fraction >= 0.8:
                    logger.info(f"Overriding variant_id: column '{candidate_col}' has {best_fraction:.0%} rsID-like values")
                    df['variant_id'] = df[candidate_col].astype(str).str.strip()
        except Exception as e:
            logger.warning(f"Heuristic rsID detection skipped due to error: {e}")
        
        return df
    
    def _matches_patterns(self, text: str, patterns: List[str]) -> bool:
        """Check if text matches any of the regex patterns"""
        return any(re.search(pattern, text) for pattern in patterns)
    
    def load_all_files(self) -> pd.DataFrame:
        """
        Load all eQTL files and combine into single DataFrame
        
        Returns:
            Combined DataFrame with all eQTL associations
        """
        files = self.discover_files()
        
        if not files:
            raise ValueError(f"No eQTL data files found in {self.data_dir}")
        
        dataframes = []
        
        for tissue_name, file_path in files:
            try:
                df = self.load_single_file(file_path, tissue_name)
                dataframes.append(df)
            except Exception as e:
                logger.error(f"Skipping {file_path} due to error: {str(e)}")
                continue
        
        if not dataframes:
            raise ValueError("No files were successfully loaded")
        
        # Combine all DataFrames
        combined_df = pd.concat(dataframes, ignore_index=True, sort=False)
        
        logger.info(f"Combined dataset: {len(combined_df)} total associations across {len(files)} tissues")
        logger.info(f"Tissues included: {sorted(combined_df['tissue'].unique())}")
        
        return combined_df
    
    def get_summary_stats(self, df: pd.DataFrame) -> Dict:
        """Get summary statistics of the loaded data"""
        stats = {
            'total_associations': len(df),
            'unique_genes': df['gene_id'].nunique() if 'gene_id' in df.columns else 0,
            'unique_variants': df['variant_id'].nunique() if 'variant_id' in df.columns else 0,
            'tissues': sorted(df['tissue'].unique()) if 'tissue' in df.columns else [],
            'missing_gene_id': df['gene_id'].isnull().sum() if 'gene_id' in df.columns else 0,
            'missing_variant_id': df['variant_id'].isnull().sum() if 'variant_id' in df.columns else 0,
            'columns': list(df.columns)
        }
        
        logger.info(f"Dataset summary: {stats}")
        return stats

def main():
    """Main function for testing data ingestion"""
    ingester = DataIngester()
    
    try:
        # Load all data
        df = ingester.load_all_files()
        
        # Get summary
        stats = ingester.get_summary_stats(df)
        
        # Save combined data
        output_file = config.output_dir / "raw_eqtl_data.csv"
        df.to_csv(output_file, index=False)
        logger.info(f"Saved combined data to {output_file}")
        
        return df, stats
        
    except Exception as e:
        logger.error(f"Data ingestion failed: {str(e)}")
        raise

if __name__ == "__main__":
    main()
