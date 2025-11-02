"""
ID Normalization Module - Step 2 of eQTL KG Pipeline
Converts gene symbols/IDs to Ensembl Gene IDs and variant IDs to dbSNP rsIDs
"""

import pandas as pd
import numpy as np
import requests
import time
import re
from typing import Dict, List, Optional, Tuple, Any
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import mygene
from biothings_client import get_client
from config import config

logger = logging.getLogger(__name__)

class IDNormalizer:
    """Handles normalization of gene and variant identifiers"""
    
    def __init__(self):
        self.mg = mygene.MyGeneInfo()
        self.variant_client = get_client("variant")
        self.ensembl_base = config.ensembl_api_base
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json',
            'User-Agent': 'eQTL-KG-Pipeline/1.0'
        })
        
        # Cache for normalized IDs to avoid redundant API calls
        self.gene_cache = {}
        self.variant_cache = {}
        
    def normalize_genes(self, gene_ids: List[str], batch_size: int = 100) -> Dict[str, str]:
        """
        Normalize gene IDs to Ensembl Gene IDs
        
        Args:
            gene_ids: List of gene identifiers (symbols, Ensembl IDs, etc.)
            batch_size: Number of genes to process per batch
            
        Returns:
            Dictionary mapping original ID -> Ensembl Gene ID
        """
        logger.info(f"Normalizing {len(gene_ids)} gene identifiers")
        
        # Remove duplicates while preserving order
        unique_genes = list(dict.fromkeys(gene_ids))
        
        # Check if genes are already in Ensembl format (ENSG...)
        ensembl_count = sum(1 for g in unique_genes if pd.notna(g) and str(g).startswith('ENSG'))
        if ensembl_count > 0:
            logger.info(f"Found {ensembl_count}/{len(unique_genes)} genes already in Ensembl format")
            # Add already-valid Ensembl IDs directly to cache
            for gene_id in unique_genes:
                if pd.notna(gene_id) and str(gene_id).startswith('ENSG'):
                    # Strip version number if present (e.g., ENSG00000141510.2 -> ENSG00000141510.2)
                    clean_id = str(gene_id).split('.')[0] if '.' in str(gene_id) else str(gene_id)
                    self.gene_cache[gene_id] = str(gene_id)  # Keep original with version
        
        # Check cache first (now includes pre-validated Ensembl IDs)
        uncached_genes = [g for g in unique_genes if g not in self.gene_cache and pd.notna(g) and not str(g).startswith('ENSG')]
        
        if uncached_genes:
            logger.info(f"Processing {len(uncached_genes)} uncached genes (non-Ensembl IDs requiring normalization)")
            
            # Process in batches
            for i in range(0, len(uncached_genes), batch_size):
                batch = uncached_genes[i:i + batch_size]
                batch_results = self._normalize_gene_batch(batch)
                self.gene_cache.update(batch_results)
                
                # Rate limiting
                time.sleep(0.1)
        else:
            logger.info("All genes are already in Ensembl format or cached. Skipping API calls.")
        
        # Return results for all requested genes
        results = {}
        for gene_id in gene_ids:
            if pd.isna(gene_id):
                results[gene_id] = None
            else:
                results[gene_id] = self.gene_cache.get(gene_id)
        
        success_rate = sum(1 for v in results.values() if v is not None) / len(results)
        logger.info(f"Gene normalization success rate: {success_rate:.2%}")
        
        return results
    
    def _normalize_gene_batch(self, gene_batch: List[str]) -> Dict[str, Optional[str]]:
        """Normalize a batch of genes using MyGene.info"""
        results = {}
        
        try:
            # Query MyGene.info
            mg_results = self.mg.querymany(
                gene_batch,
                scopes='symbol,ensembl.gene,entrezgene,alias',
                fields='ensembl.gene',
                species='human',
                returnall=True
            )
            
            # Process results
            for i, gene_id in enumerate(gene_batch):
                ensembl_id = None
                
                if i < len(mg_results['out']) and mg_results['out'][i]:
                    result = mg_results['out'][i]
                    
                    if 'ensembl' in result and isinstance(result['ensembl'], dict):
                        ensembl_id = result['ensembl'].get('gene')
                    elif 'ensembl' in result and isinstance(result['ensembl'], list):
                        # Take first Ensembl ID if multiple
                        ensembl_id = result['ensembl'][0].get('gene') if result['ensembl'] else None
                
                # Validate Ensembl ID format
                if ensembl_id and self._is_valid_ensembl_gene_id(ensembl_id):
                    results[gene_id] = ensembl_id
                else:
                    results[gene_id] = None
                    logger.debug(f"Could not normalize gene: {gene_id}")
                    
        except Exception as e:
            logger.error(f"Error in gene batch normalization: {str(e)}")
            for gene_id in gene_batch:
                results[gene_id] = None
        
        return results
    
    def normalize_variants(self, variant_ids: List[str]) -> Dict[str, Optional[str]]:
        """
        Normalize variant IDs to dbSNP rsIDs
        
        Args:
            variant_ids: List of variant identifiers (rsIDs, chr:pos, etc.)
            
        Returns:
            Dictionary mapping original ID -> dbSNP rsID
        """
        logger.info(f"Normalizing {len(variant_ids)} variant identifiers")
        
        # Remove duplicates while preserving order
        unique_variants = list(dict.fromkeys(variant_ids))
        
        # Check if variants are already in rsID format
        rsid_count = sum(1 for v in unique_variants if pd.notna(v) and self._looks_like_rsid(str(v)))
        if rsid_count > 0:
            logger.info(f"Found {rsid_count}/{len(unique_variants)} variants already in rsID format")
            # Add already-valid rsIDs directly to cache
            for variant_id in unique_variants:
                if pd.notna(variant_id) and self._looks_like_rsid(str(variant_id)):
                    self.variant_cache[variant_id] = str(variant_id)
        
        # Check cache first (now includes pre-validated rsIDs)
        uncached_variants = [v for v in unique_variants if v not in self.variant_cache and pd.notna(v) and not self._looks_like_rsid(str(v))]
        
        if uncached_variants:
            logger.info(f"Processing {len(uncached_variants)} uncached variants (non-rsID formats requiring normalization)")
            
            # Separate by type for different processing strategies
            rsids, positions, others = self._categorize_variants(uncached_variants)
            
            # Process rsIDs (already normalized)
            for rsid in rsids:
                if self._is_valid_rsid(rsid):
                    self.variant_cache[rsid] = rsid
                else:
                    self.variant_cache[rsid] = None
            
            # Process chromosomal positions
            if positions:
                pos_results = self._normalize_positions(positions)
                self.variant_cache.update(pos_results)
            
            # Process other formats
            if others:
                other_results = self._normalize_other_variants(others)
                self.variant_cache.update(other_results)
        else:
            logger.info("All variants are already in rsID format or cached. Skipping API calls.")
        
        # Return results for all requested variants
        results = {}
        for variant_id in variant_ids:
            if pd.isna(variant_id):
                results[variant_id] = None
            else:
                results[variant_id] = self.variant_cache.get(variant_id)
        
        success_rate = sum(1 for v in results.values() if v is not None) / len(results)
        logger.info(f"Variant normalization success rate: {success_rate:.2%}")
        
        return results
    
    def _categorize_variants(self, variants: List[str]) -> Tuple[List[str], List[str], List[str]]:
        """Categorize variants by their format"""
        rsids = []
        positions = []
        others = []
        
        for variant in variants:
            variant_str = str(variant).strip()
            
            if self._looks_like_rsid(variant_str):
                rsids.append(variant)
            elif self._looks_like_position(variant_str):
                positions.append(variant)
            else:
                others.append(variant)
        
        return rsids, positions, others
    
    def _looks_like_rsid(self, variant: str) -> bool:
        """Check if variant looks like an rsID"""
        if pd.isna(variant):
            return False
        variant_str = str(variant).strip()
        # Match standard rsIDs (rs followed by digits)
        return bool(re.match(r'^rs\d+$', variant_str, re.IGNORECASE))
    
    def _looks_like_position(self, variant: str) -> bool:
        """Check if variant looks like a chromosomal position"""
        # Patterns: chr1:12345, 1:12345, 1_12345_A_T, etc.
        patterns = [
            r'^(chr)?(\d{1,2}|X|Y|MT)[:_]\d+',
            r'^(\d{1,2}|X|Y|MT)_\d+_[ATCG]+_[ATCG]+$'
        ]
        return any(re.match(pattern, variant, re.IGNORECASE) for pattern in patterns)
    
    def _normalize_positions(self, positions: List[str]) -> Dict[str, Optional[str]]:
        """Normalize chromosomal positions to rsIDs using Ensembl API"""
        results = {}
        
        for pos in positions:
            try:
                rsid = self._position_to_rsid(pos)
                results[pos] = rsid
                time.sleep(0.05)  # Rate limiting
            except Exception as e:
                logger.debug(f"Failed to normalize position {pos}: {str(e)}")
                results[pos] = None
        
        return results
    
    def _position_to_rsid(self, position: str) -> Optional[str]:
        """Convert chromosomal position to rsID using Ensembl API"""
        # Parse position
        chrom, pos = self._parse_position(position)
        if not chrom or not pos:
            return None
        
        # Query Ensembl API
        url = f"{self.ensembl_base}/variation/human/{chrom}:{pos}"
        
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            # Extract rsID from response
            if isinstance(data, list) and data:
                for variant in data:
                    if 'name' in variant and variant['name'].startswith('rs'):
                        return variant['name']
            elif isinstance(data, dict) and 'name' in data and data['name'].startswith('rs'):
                return data['name']
                
        except Exception as e:
            logger.debug(f"Ensembl API error for {position}: {str(e)}")
        
        return None
    
    def _parse_position(self, position: str) -> Tuple[Optional[str], Optional[str]]:
        """Parse chromosomal position string"""
        # Remove 'chr' prefix if present
        clean_pos = re.sub(r'^chr', '', position, flags=re.IGNORECASE)
        
        # Try different formats
        if ':' in clean_pos:
            parts = clean_pos.split(':')
            if len(parts) >= 2:
                return parts[0], parts[1]
        elif '_' in clean_pos:
            parts = clean_pos.split('_')
            if len(parts) >= 2:
                return parts[0], parts[1]
        
        return None, None
    
    def _normalize_other_variants(self, variants: List[str]) -> Dict[str, Optional[str]]:
        """Normalize variants that don't match standard patterns"""
        results = {}
        
        # Try to use biothings client for these
        for variant in variants:
            try:
                # Query biothings
                result = self.variant_client.query(variant, fields='dbsnp.rsid')
                
                rsid = None
                if 'hits' in result and result['hits']:
                    hit = result['hits'][0]
                    if 'dbsnp' in hit and 'rsid' in hit['dbsnp']:
                        rsid_candidate = hit['dbsnp']['rsid']
                        if isinstance(rsid_candidate, str):
                            rsid = rsid_candidate
                        elif isinstance(rsid_candidate, list):
                            rsid = rsid_candidate[0] if rsid_candidate else None
                
                results[variant] = rsid if rsid and rsid.startswith('rs') else None
                time.sleep(0.05)  # Rate limiting
                
            except Exception as e:
                logger.debug(f"Biothings query failed for {variant}: {str(e)}")
                results[variant] = None
        
        return results
    
    def _is_valid_ensembl_gene_id(self, gene_id: str) -> bool:
        """Check if gene ID is a valid Ensembl format"""
        return bool(re.match(r'^ENSG\d{11}(\.\d+)?$', gene_id))
    
    def _is_valid_rsid(self, rsid: str) -> bool:
        """Check if rsID is valid format"""
        return bool(re.match(r'^rs\d+$', rsid))
    
    def normalize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize gene and variant IDs in a DataFrame
        
        Args:
            df: DataFrame with 'gene_id' and 'variant_id' columns
            
        Returns:
            DataFrame with normalized IDs and normalization metadata
        """
        logger.info("Starting ID normalization for DataFrame")
        
        df_norm = df.copy()
        
        # Check for duplicate columns and fix them
        if df_norm.columns.duplicated().any():
            logger.warning("Found duplicate column names. Removing duplicates...")
            df_norm = df_norm.loc[:, ~df_norm.columns.duplicated()]
        
        # Check if rsID column is already present
        rsid_columns = [col for col in df_norm.columns if 'rs_id' in col.lower() or 'rsid' in col.lower()]
        has_rsid_column = len(rsid_columns) > 0
        
        if has_rsid_column:
            logger.info(f"Found explicit rsID column(s): {rsid_columns}")
            # Use the first rsID column found as our variant_id
            rsid_col = rsid_columns[0]
            if 'variant_id' not in df_norm.columns:
                logger.info(f"Using {rsid_col} as variant_id")
                df_norm['variant_id'] = df_norm[rsid_col]
            else:
                logger.info(f"Adding {rsid_col} as variant_id_rsid")
                df_norm['variant_id_rsid'] = df_norm[rsid_col]
                # Only use rsid column values that are not null
                mask = df_norm[rsid_col].notna() & df_norm[rsid_col].astype(str).str.match(r'^rs\d+$', na=False)
                if mask.any():
                    logger.info(f"Replacing {mask.sum()} variant_id values with rsIDs from {rsid_col}")
                    df_norm.loc[mask, 'variant_id'] = df_norm.loc[mask, rsid_col]
        
        # Normalize genes
        if 'gene_id' in df_norm.columns:
            # Ensure gene_id is a Series, not DataFrame
            gene_series = df_norm['gene_id']
            if isinstance(gene_series, pd.DataFrame):
                logger.warning("gene_id is a DataFrame, taking first column")
                gene_series = gene_series.iloc[:, 0]
            
            gene_ids = gene_series.dropna().unique().tolist()
            gene_mapping = self.normalize_genes(gene_ids)
            
            df_norm['original_gene_id'] = df_norm['gene_id']
            df_norm['gene_id'] = df_norm['gene_id'].map(gene_mapping) if isinstance(df_norm['gene_id'], pd.Series) else df_norm['gene_id'].iloc[:, 0].map(gene_mapping)
        
        # Normalize variants - only normalize non-rsID variants
        if 'variant_id' in df_norm.columns:
            # Ensure variant_id is a Series, not DataFrame
            variant_series = df_norm['variant_id']
            if isinstance(variant_series, pd.DataFrame):
                logger.warning("variant_id is a DataFrame, taking first column")
                variant_series = variant_series.iloc[:, 0]
            
            # Only normalize variants that don't look like rsIDs
            mask = ~variant_series.astype(str).str.match(r'^rs\d+$', na=False)
            variants_to_normalize = variant_series[mask].dropna().unique().tolist()
            
            if variants_to_normalize:
                logger.info(f"Normalizing {len(variants_to_normalize)} non-rsID variants")
                variant_mapping = self.normalize_variants(variants_to_normalize)
                
                df_norm['original_variant_id'] = df_norm['variant_id']
                
                # Only apply mapping to non-rsID variants
                for idx in df_norm[mask].index:
                    orig_id = df_norm.loc[idx, 'variant_id']
                    if pd.notna(orig_id) and orig_id in variant_mapping and variant_mapping[orig_id] is not None:
                        df_norm.loc[idx, 'variant_id'] = variant_mapping[orig_id]
            else:
                logger.info("All variant IDs are already in rsID format. Skipping normalization.")
                df_norm['original_variant_id'] = df_norm['variant_id']
        
        # Add normalization status flags
        df_norm['gene_normalized'] = df_norm['gene_id'].notna() & (df_norm['gene_id'] != df_norm['original_gene_id'])
        df_norm['variant_normalized'] = df_norm['variant_id'].notna() & (df_norm['variant_id'] != df_norm['original_variant_id'])
        
        # Log normalization statistics
        self._log_normalization_stats(df_norm)
        
        return df_norm
    
    def _log_normalization_stats(self, df: pd.DataFrame):
        """Log normalization statistics"""
        if 'gene_id' in df.columns:
            gene_success = df['gene_id'].notna().sum()
            gene_total = len(df)
            logger.info(f"Gene normalization: {gene_success}/{gene_total} ({gene_success/gene_total:.2%})")
        
        if 'variant_id' in df.columns:
            variant_success = df['variant_id'].notna().sum()
            variant_total = len(df)
            logger.info(f"Variant normalization: {variant_success}/{variant_total} ({variant_success/variant_total:.2%})")

def main():
    """Main function for testing ID normalization"""
    # This is a standalone test - normally called from pipeline
    normalizer = IDNormalizer()
    
    # Test data
    test_genes = ['BRCA1', 'TP53', 'ENSG00000141510', 'invalid_gene']
    test_variants = ['rs123456', '1:12345', 'chr2:67890', 'invalid_variant']
    
    # Test gene normalization
    gene_results = normalizer.normalize_genes(test_genes)
    logger.info(f"Gene normalization results: {gene_results}")
    
    # Test variant normalization
    variant_results = normalizer.normalize_variants(test_variants)
    logger.info(f"Variant normalization results: {variant_results}")

if __name__ == "__main__":
    main()
