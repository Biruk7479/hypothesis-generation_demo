"""
Multi-Relationship Data Ingestion Module

This module handles data ingestion for multiple relationship types:
- eQTL associations (variant-gene relationships)
- TAD regions (gene-TAD spatial relationships)
- Future relationship types can be added easily

Each relationship type has its own data format and ingestion logic.
"""

import pandas as pd
import numpy as np
from pathlib import Path
from typing import List, Dict, Optional, Tuple, Literal
import re
import logging
from config import config

logger = logging.getLogger(__name__)

RelationshipType = Literal['eqtl_association', 'in_tad_region']


class MultiRelationshipIngester:
    """
    Handles ingestion of data files for multiple relationship types
    
    This class provides a unified interface for ingesting different types of
    genomic relationships while maintaining relationship-specific logic.
    """
    
    def __init__(self, relationship_type: RelationshipType, data_directory: Optional[Path] = None):
        """
        Initialize ingester for a specific relationship type
        
        Args:
            relationship_type: Type of relationship ('eqtl_association' or 'in_tad_region')
            data_directory: Directory containing data files (auto-detected if None)
        """
        self.relationship_type = relationship_type
        self.data_dir = self._get_data_directory(data_directory)
        self.supported_extensions = ['.txt', '.tsv', '.csv', '.bed']
        
        logger.info(f"Initialized {relationship_type} ingester with data dir: {self.data_dir}")
    
    def _get_data_directory(self, data_directory: Optional[Path]) -> Path:
        """Get the appropriate data directory for the relationship type"""
        if data_directory:
            return data_directory
        
        # Map relationship types to their data directories
        if self.relationship_type == 'eqtl_association':
            return config.data_dir / 'eqtl_association'
        elif self.relationship_type == 'in_tad_region':
            return config.data_dir / 'in_tad_region'
        else:
            raise ValueError(f"Unknown relationship type: {self.relationship_type}")
    
    def discover_files(self) -> List[Tuple[str, Path]]:
        """
        Discover all data files for this relationship type
        
        Returns:
            List of tuples (identifier, file_path)
            - For eQTL: (tissue_name, file_path)
            - For TAD: (tissue_name, file_path)
        """
        if not self.data_dir.exists():
            logger.warning(f"Data directory does not exist: {self.data_dir}")
            return []
        
        files = []
        
        for ext in self.supported_extensions:
            pattern = f"*{ext}"
            found_files = list(self.data_dir.glob(pattern))
            
            for file_path in found_files:
                identifier = self._extract_identifier(file_path.stem)
                files.append((identifier, file_path))
                logger.info(f"Discovered file: {file_path} -> {identifier}")
        
        logger.info(f"Total files discovered for {self.relationship_type}: {len(files)}")
        return files
    
    def _extract_identifier(self, filename: str) -> str:
        """
        Extract identifier (usually tissue name) from filename
        
        Examples:
        - eQTL: "Adipose_Subcutaneous.v8.egenes.txt" -> "Adipose_Subcutaneous"
        - TAD: "Adipose_tad_regions.bed" -> "Adipose"
        """
        # Remove common suffixes
        clean_name = re.sub(r'\.(v\d+\.)?egenes$', '', filename, flags=re.IGNORECASE)
        clean_name = re.sub(r'_eqtl(_data)?$', '', clean_name, flags=re.IGNORECASE)
        clean_name = re.sub(r'_tad(_regions?)?$', '', clean_name, flags=re.IGNORECASE)
        
        # Convert to title case and standardize
        identifier = clean_name.replace('_', ' ').title().replace(' ', '_')
        
        return identifier
    
    def load_all_files(self) -> pd.DataFrame:
        """
        Load and combine all files for this relationship type
        
        Returns:
            Combined DataFrame with standardized columns
        """
        files = self.discover_files()
        
        if not files:
            logger.warning(f"No files found for {self.relationship_type}")
            return pd.DataFrame()
        
        all_dataframes = []
        
        for identifier, file_path in files:
            try:
                df = self.load_single_file(file_path, identifier)
                all_dataframes.append(df)
            except Exception as e:
                logger.error(f"Failed to load {file_path}: {e}")
                continue
        
        if not all_dataframes:
            logger.warning(f"No data loaded for {self.relationship_type}")
            return pd.DataFrame()
        
        # Combine all dataframes
        combined_df = pd.concat(all_dataframes, ignore_index=True)
        
        logger.info(f"Combined {len(all_dataframes)} files into {len(combined_df)} rows")
        
        return combined_df
    
    def load_single_file(self, file_path: Path, identifier: str) -> pd.DataFrame:
        """
        Load a single file and standardize based on relationship type
        
        Args:
            file_path: Path to data file
            identifier: Tissue name or other identifier
            
        Returns:
            Standardized DataFrame
        """
        # Determine separator
        sep = self._detect_separator(file_path)
        
        # Read file
        df = pd.read_csv(file_path, sep=sep, low_memory=False)
        logger.info(f"Loaded {file_path}: {len(df)} rows, {len(df.columns)} columns")
        
        # Apply relationship-specific standardization
        if self.relationship_type == 'eqtl_association':
            df = self._standardize_eqtl_data(df, identifier)
        elif self.relationship_type == 'in_tad_region':
            df = self._standardize_tad_data(df, identifier)
        
        return df
    
    def _detect_separator(self, file_path: Path) -> str:
        """Detect file separator based on extension"""
        if file_path.suffix in ['.txt', '.tsv', '.bed']:
            return '\t'
        elif file_path.suffix == '.csv':
            return ','
        else:
            # Try to auto-detect
            with open(file_path, 'r') as f:
                first_line = f.readline()
                if '\t' in first_line:
                    return '\t'
                else:
                    return ','
    
    def _standardize_eqtl_data(self, df: pd.DataFrame, tissue_name: str) -> pd.DataFrame:
        """
        Standardize eQTL association data
        
        Expected columns (flexible):
        - variant_id or rs_id_* (rsID)
        - gene_id (Ensembl ID)
        - p_value or pval_*
        - effect_size or slope or beta_*
        - tissue (added)
        """
        # Map common column names to standard names
        column_mapping = self._detect_eqtl_columns(df)
        
        # Rename columns
        df = df.rename(columns=column_mapping)
        
        # Add tissue information
        df['tissue'] = tissue_name
        df['source_file'] = tissue_name
        
        # Add relationship type
        df['relationship_type'] = 'eqtl_association'
        
        logger.info(f"Standardized eQTL data for {tissue_name}: {len(df)} associations")
        
        return df
    
    def _detect_eqtl_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Detect eQTL-specific columns and create mapping"""
        mapping = {}
        
        # Keep the original rsID column name - don't rename it
        if 'rs_id_dbSNP151_GRCh38p7' in df.columns:
            # Don't add to mapping - keep original column name
            logger.info("Using rs_id_dbSNP151_GRCh38p7 column with original name")
        elif 'variant_id' in df.columns:
            mapping['variant_id'] = 'variant_id'
            logger.info("Using existing variant_id column")
        
        # Find other columns
        self._find_other_eqtl_columns(df, mapping)
        
        return mapping

    def _find_other_eqtl_columns(self, df: pd.DataFrame, mapping: Dict[str, str]):
        """Helper to find non-variant columns for eQTL data"""
        # Find gene ID column
        for col in df.columns:
            if col.lower() in ['gene_id', 'ensembl_id', 'gene']:
                if 'gene_id' not in mapping.values():
                    mapping[col] = 'gene_id'
                    break
        
        # Find p-value columns
        for col in df.columns:
            if 'pval' in col.lower() or 'p_value' in col.lower():
                if 'p_value' not in mapping.values():  # Use first p-value column
                    mapping[col] = 'p_value'

        # Find effect size columns
        for col in df.columns:
            if any(term in col.lower() for term in ['slope', 'beta', 'effect']):
                if 'effect_size' not in mapping.values():  # Use first effect column
                    mapping[col] = 'effect_size'

    def _matches_patterns(self, text: str, patterns: List[str]) -> bool:
        """Check if text matches any of the regex patterns"""
        import re
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False
    
    def _standardize_tad_data(self, df: pd.DataFrame, tissue_name: str) -> pd.DataFrame:
        """
        Standardize TAD region data
        
        Expected columns (flexible):
        - gene_id (Ensembl ID)
        - tad_id or tad_region (TAD identifier)
        - chr or chromosome
        - start, end (genomic coordinates)
        - tissue (added)
        
        TAD files may be in BED format or custom formats
        """
        # Detect column format
        if len(df.columns) <= 6 and all(df.columns[i].startswith('Unnamed') or df.columns[i].isdigit() for i in range(min(3, len(df.columns)))):
            # Likely BED format without header
            df = self._parse_bed_format(df)
        else:
            # Has header - map columns
            column_mapping = self._detect_tad_columns(df)
            df = df.rename(columns=column_mapping)
        
        # Handle TADMap format: expand multiple genes into separate rows
        if 'gene_id' in df.columns and df['gene_id'].dtype == 'object':
            # Check if gene_id contains multiple genes (semicolon-separated)
            sample_gene = df['gene_id'].dropna().iloc[0] if len(df) > 0 else ""
            if isinstance(sample_gene, str) and ';' in sample_gene and 'Ensembl:' in sample_gene:
                logger.info("Detected TADMap format with multiple genes per row. Expanding...")
                df = self._expand_tad_genes(df)
        
        # Add tissue information
        df['tissue'] = tissue_name
        df['source_file'] = tissue_name
        
        # Add relationship type
        df['relationship_type'] = 'in_tad_region'
        
        # Create TAD ID if not present
        if 'tad_region' not in df.columns and 'chr' in df.columns and 'start' in df.columns:
            df['tad_region'] = df.apply(
                lambda row: f"TAD_{row['chr']}_{int(row['start'])}", axis=1
            )
        
        logger.info(f"Standardized TAD data for {tissue_name}: {len(df)} gene-TAD associations")
        
        return df
    
    def _expand_tad_genes(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Expand TAD data where multiple genes are in one row (TADMap format)
        
        Input format: GENE1|Ensembl:ENSG00000001|HGNC:GENE1;GENE2|Ensembl:ENSG00000002|HGNC:GENE2
        Output: Separate row for each gene with Ensembl ID extracted
        """
        import re
        
        expanded_rows = []
        
        for _, row in df.iterrows():
            gene_list_raw = row['gene_id']
            
            # Skip rows with null/nan gene_id
            if pd.isna(gene_list_raw) or gene_list_raw is None:
                logger.debug("Skipping row with null/nan gene_id")
                continue
                
            gene_list_str = str(gene_list_raw).strip()
            
            # Skip rows with 'nan' string or empty strings
            if gene_list_str.lower() in ['nan', '', 'none']:
                logger.debug(f"Skipping row with invalid gene_id: {gene_list_str}")
                continue
            
            tad_region = row.get('tad_region', '')
            
            # Split by semicolon to get individual genes
            genes = gene_list_str.split(';')
            
            for gene_entry in genes:
                gene_entry = gene_entry.strip()
                if not gene_entry or gene_entry.lower() in ['nan', '', 'none']:
                    continue
                
                # Extract Ensembl ID using regex: looks for Ensembl:ENSG pattern
                ensembl_match = re.search(r'Ensembl:(ENSG\d+)', gene_entry)
                
                if ensembl_match:
                    ensembl_id = ensembl_match.group(1)
                    
                    # Create new row with extracted Ensembl ID
                    new_row = row.copy()
                    new_row['gene_id'] = ensembl_id
                    expanded_rows.append(new_row)
                    
                else:
                    # Only warn if it's not just empty/null
                    if gene_entry.strip():
                        logger.warning(f"Could not extract Ensembl ID from: {gene_entry}")
        
        if expanded_rows:
            expanded_df = pd.DataFrame(expanded_rows)
            logger.info(f"Expanded {len(df)} TAD rows into {len(expanded_df)} gene-TAD associations")
            return expanded_df
        else:
            logger.warning("No genes could be expanded from TAD data")
            return df
    
    def _parse_bed_format(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Parse BED format TAD file
        
        BED format columns:
        1. chr
        2. start
        3. end
        4. gene_id (if present)
        5. score (optional)
        6. strand (optional)
        """
        # Rename columns based on BED standard
        new_columns = ['chr', 'start', 'end']
        
        if len(df.columns) > 3:
            new_columns.append('gene_id')
        if len(df.columns) > 4:
            new_columns.append('score')
        if len(df.columns) > 5:
            new_columns.append('strand')
        
        # Add remaining columns as extra1, extra2, etc.
        for i in range(len(new_columns), len(df.columns)):
            new_columns.append(f'extra{i-5}')
        
        df.columns = new_columns[:len(df.columns)]
        
        return df
    
    def _detect_tad_columns(self, df: pd.DataFrame) -> Dict[str, str]:
        """Detect and map TAD column names to standard names"""
        mapping = {}
        
        # Handle TADMap format specifically (tad + genelist columns)
        if 'tad' in df.columns and 'genelist' in df.columns:
            mapping['tad'] = 'tad_region'
            mapping['genelist'] = 'gene_id'
            logger.info("Detected TADMap format: tad -> tad_region, genelist -> gene_id")
            return mapping
        
        # Find gene ID column
        for col in df.columns:
            if col.lower() in ['gene_id', 'ensembl_id', 'gene', 'gene_name', 'genelist']:
                mapping[col] = 'gene_id'
                break
        
        # Find TAD region column
        for col in df.columns:
            if col.lower() in ['tad_id', 'tad_region', 'tad', 'region_id']:
                mapping[col] = 'tad_region'
                break
        
        # Find chromosome column
        for col in df.columns:
            if col.lower() in ['chr', 'chromosome', 'chrom']:
                mapping[col] = 'chr'
                break
        
        # Find coordinate columns
        for col in df.columns:
            if col.lower() in ['start', 'start_pos', 'begin']:
                mapping[col] = 'start'
            elif col.lower() in ['end', 'end_pos', 'stop']:
                mapping[col] = 'end'
        
        return mapping
    
    def get_summary_statistics(self, df: pd.DataFrame) -> Dict[str, any]:
        """
        Get summary statistics for the loaded data
        
        Args:
            df: Loaded DataFrame
            
        Returns:
            Dictionary of summary statistics
        """
        if df.empty:
            return {'error': 'No data loaded'}
        
        summary = {
            'relationship_type': self.relationship_type,
            'total_rows': len(df),
            'columns': list(df.columns),
        }
        
        if self.relationship_type == 'eqtl_association':
            summary.update({
                'unique_variants': df['variant_id'].nunique() if 'variant_id' in df.columns else 0,
                'unique_genes': df['gene_id'].nunique() if 'gene_id' in df.columns else 0,
                'tissues': df['tissue'].unique().tolist() if 'tissue' in df.columns else [],
                'missing_variant_id': df['variant_id'].isna().sum() if 'variant_id' in df.columns else 0,
                'missing_gene_id': df['gene_id'].isna().sum() if 'gene_id' in df.columns else 0,
            })
        elif self.relationship_type == 'in_tad_region':
            summary.update({
                'unique_genes': df['gene_id'].nunique() if 'gene_id' in df.columns else 0,
                'unique_tads': df['tad_region'].nunique() if 'tad_region' in df.columns else 0,
                'tissues': df['tissue'].unique().tolist() if 'tissue' in df.columns else [],
                'missing_gene_id': df['gene_id'].isna().sum() if 'gene_id' in df.columns else 0,
                'missing_tad': df['tad_region'].isna().sum() if 'tad_region' in df.columns else 0,
            })
        
        return summary


# Convenience functions for creating ingesters
def create_eqtl_ingester(data_dir: Optional[Path] = None) -> MultiRelationshipIngester:
    """Create an ingester for eQTL associations"""
    return MultiRelationshipIngester('eqtl_association', data_dir)


def create_tad_ingester(data_dir: Optional[Path] = None) -> MultiRelationshipIngester:
    """Create an ingester for TAD regions"""
    return MultiRelationshipIngester('in_tad_region', data_dir)
