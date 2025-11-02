"""
Multi-Relationship ID Normalization Module

This module normalizes identifiers for multiple relationship types:
- Gene IDs to Ensembl format
- Variant IDs to rsID format (for eQTL)
- TAD region identifiers (for TAD data)

Uses external APIs (MyGene.info, MyVariant.info) with intelligent caching.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Set
import logging
import time
from pathlib import Path
import pickle
from config import config

logger = logging.getLogger(__name__)

# Import API clients
try:
    import mygene
    import myvariant
    APIS_AVAILABLE = True
except ImportError:
    APIS_AVAILABLE = False
    logger.warning("mygene and/or myvariant not available. ID normalization will be limited.")


class MultiRelationshipNormalizer:
    """
    Normalizes identifiers for multiple relationship types
    
    This class handles:
    - Gene ID normalization (all relationship types)
    - Variant ID normalization (eQTL only)
    - TAD region normalization (TAD only)
    """
    
    def __init__(self, relationship_type: str, cache_dir: Optional[Path] = None):
        """
        Initialize normalizer for a specific relationship type
        
        Args:
            relationship_type: Type of relationship
            cache_dir: Directory for caching normalized IDs
        """
        self.relationship_type = relationship_type
        self.cache_dir = cache_dir or (config.data_dir / '.id_cache')
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize API clients if available
        if APIS_AVAILABLE:
            self.mg = mygene.MyGeneInfo()
            self.mv = myvariant.MyVariantInfo()
        else:
            self.mg = None
            self.mv = None
        
        # Load caches
        self.gene_cache = self._load_cache('gene_cache.pkl')
        self.variant_cache = self._load_cache('variant_cache.pkl')
        
        logger.info(f"Initialized normalizer for {relationship_type}")
        logger.info(f"Gene cache: {len(self.gene_cache)} entries")
        logger.info(f"Variant cache: {len(self.variant_cache)} entries")
    
    def _load_cache(self, filename: str) -> Dict:
        """Load cache from disk"""
        cache_file = self.cache_dir / filename
        if cache_file.exists():
            try:
                with open(cache_file, 'rb') as f:
                    return pickle.load(f)
            except Exception as e:
                logger.warning(f"Failed to load cache {filename}: {e}")
                return {}
        return {}
    
    def _save_cache(self, cache: Dict, filename: str):
        """Save cache to disk"""
        cache_file = self.cache_dir / filename
        try:
            with open(cache_file, 'wb') as f:
                pickle.dump(cache, f)
            logger.info(f"Saved cache {filename}: {len(cache)} entries")
        except Exception as e:
            logger.error(f"Failed to save cache {filename}: {e}")
    
    def normalize_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize all IDs in a DataFrame based on relationship type
        
        Args:
            df: Input DataFrame
            
        Returns:
            DataFrame with normalized IDs
        """
        if df.empty:
            return df
        
        logger.info(f"Starting ID normalization for {len(df)} rows")
        
        # Always normalize gene IDs
        if 'gene_id' in df.columns:
            df = self._normalize_gene_ids(df)
        
        # Relationship-specific normalizations
        if self.relationship_type == 'eqtl_association':
            if 'variant_id' in df.columns:
                df = self._normalize_variant_ids(df)
        elif self.relationship_type == 'in_tad_region':
            if 'tad_region' in df.columns:
                df = self._normalize_tad_regions(df)
        
        # Save caches
        self._save_cache(self.gene_cache, 'gene_cache.pkl')
        if self.relationship_type == 'eqtl_association':
            self._save_cache(self.variant_cache, 'variant_cache.pkl')
        
        return df
    
    def _normalize_gene_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize gene IDs to Ensembl format
        
        Args:
            df: DataFrame with gene_id column
            
        Returns:
            DataFrame with normalized gene IDs
        """
        # Handle duplicate columns if they exist
        if isinstance(df['gene_id'], pd.DataFrame):
            logger.warning("Multiple gene_id columns detected, using first one")
            df = df.loc[:, ~df.columns.duplicated()]
        
        logger.info(f"Normalizing {df['gene_id'].nunique()} unique gene identifiers")
        
        # Get unique gene IDs
        unique_genes = df['gene_id'].dropna().unique()
        
        # Check which are already in Ensembl format (ENSG*)
        ensembl_genes = [g for g in unique_genes if str(g).startswith('ENSG')]
        logger.info(f"Found {len(ensembl_genes)}/{len(unique_genes)} genes already in Ensembl format")
        
        # Add to cache
        for gene in ensembl_genes:
            if gene not in self.gene_cache:
                self.gene_cache[gene] = gene
        
        # Find genes that need normalization
        genes_to_normalize = [g for g in unique_genes if g not in self.gene_cache]
        
        if genes_to_normalize and self.mg:
            logger.info(f"Querying MyGene.info for {len(genes_to_normalize)} genes")
            self._query_mygene(genes_to_normalize)
        elif genes_to_normalize:
            logger.warning(f"Cannot normalize {len(genes_to_normalize)} genes (API not available)")
        else:
            logger.info("All genes are already in Ensembl format or cached. Skipping API calls.")
        
        # Apply normalization
        df['gene_id_original'] = df['gene_id']
        df['gene_id_normalized'] = df['gene_id'].map(lambda x: self.gene_cache.get(x, x))
        df['gene_id'] = df['gene_id_normalized']  # Update gene_id with normalized values
        
        # Calculate success rate
        normalized_count = df['gene_id_normalized'].notna().sum()
        total_count = len(df)
        success_rate = (normalized_count / total_count * 100) if total_count > 0 else 0
        
        logger.info(f"Gene normalization success rate: {success_rate:.2f}%")
        
        return df
    
    def _query_mygene(self, gene_ids: List[str], batch_size: int = 1000):
        """Query MyGene.info API for gene normalization"""
        for i in range(0, len(gene_ids), batch_size):
            batch = gene_ids[i:i + batch_size]
            
            try:
                results = self.mg.querymany(
                    batch,
                    scopes='symbol,alias,ensembl.gene',
                    fields='ensembl.gene',
                    species='human',
                    returnall=True
                )
                
                # Process results
                for result in results['out']:
                    query = result['query']
                    
                    if 'ensembl' in result and 'gene' in result['ensembl']:
                        ensembl_id = result['ensembl']['gene']
                        # Handle multiple Ensembl IDs
                        if isinstance(ensembl_id, list):
                            ensembl_id = ensembl_id[0]
                        self.gene_cache[query] = ensembl_id
                    else:
                        # Keep original if not found
                        self.gene_cache[query] = query
                
                # Rate limiting
                time.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Error querying MyGene.info: {e}")
                # Cache as-is to avoid repeated failures
                for gene in batch:
                    if gene not in self.gene_cache:
                        self.gene_cache[gene] = gene
    
    def _normalize_variant_ids(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize variant IDs to rsID format
        
        Args:
            df: DataFrame with variant_id column
            
        Returns:
            DataFrame with normalized variant IDs
        """
        logger.info("Starting variant ID normalization.")
        logger.debug(f"Columns before variant normalization: {df.columns.tolist()}")
        logger.debug(f"Sample of variant_id column before normalization:\n{df['variant_id'].head()}")

        # Handle duplicate columns if they exist
        if isinstance(df['variant_id'], pd.DataFrame):
            logger.warning("Multiple variant_id columns detected, using first one")
            df = df.loc[:, ~df.columns.duplicated()]
        
        logger.info(f"Normalizing {df['variant_id'].nunique()} unique variant identifiers")
        
        # Get unique variant IDs
        unique_variants = df['variant_id'].dropna().unique()
        
        # Check which are already rsIDs
        rs_variants = [v for v in unique_variants if str(v).startswith('rs')]
        logger.info(f"Found {len(rs_variants)}/{len(unique_variants)} variants already in rsID format")
        
        # Add to cache
        for variant in rs_variants:
            if variant not in self.variant_cache:
                self.variant_cache[variant] = variant
        
        # Find variants that need normalization
        variants_to_normalize = [v for v in unique_variants if v not in self.variant_cache and not str(v).startswith('rs')]
        
        if variants_to_normalize and self.mv:
            logger.info(f"Querying MyVariant.info for {len(variants_to_normalize)} variants")
            self._query_myvariant(variants_to_normalize)
        elif variants_to_normalize:
            logger.warning(f"Cannot normalize {len(variants_to_normalize)} variants (API not available)")
        
        # Apply normalization
        df['variant_id_original'] = df['variant_id']
        df['variant_id_normalized'] = df['variant_id'].map(lambda x: self.variant_cache.get(x, x))
        df['variant_id'] = df['variant_id_normalized']  # Update variant_id with normalized values
        
        # Calculate success rate
        normalized_count = df['variant_id_normalized'].notna().sum()
        total_count = len(df)
        success_rate = (normalized_count / total_count * 100) if total_count > 0 else 0
        
        logger.info(f"Variant normalization success rate: {success_rate:.2f}%")
        
        logger.debug(f"Sample of variant_id column after normalization:\n{df['variant_id'].head()}")
        logger.info("Finished variant ID normalization.")
        return df
    
    def _query_myvariant(self, variant_ids: List[str], batch_size: int = 1000):
        """Query MyVariant.info API for variant normalization"""
        for i in range(0, len(variant_ids), batch_size):
            batch = variant_ids[i:i + batch_size]
            
            try:
                results = self.mv.querymany(
                    batch,
                    scopes='_id,dbsnp.rsid,clinvar.rsid',
                    fields='dbsnp.rsid',
                    returnall=True
                )
                
                # Process results
                for result in results['out']:
                    query = result['query']
                    
                    if 'dbsnp' in result and 'rsid' in result['dbsnp']:
                        rsid = result['dbsnp']['rsid']
                        # Handle multiple rsIDs
                        if isinstance(rsid, list):
                            rsid = rsid[0]
                        # Ensure it has 'rs' prefix
                        if not str(rsid).startswith('rs'):
                            rsid = f'rs{rsid}'
                        self.variant_cache[query] = rsid
                    else:
                        # Keep original if not found
                        self.variant_cache[query] = query
                
                # Rate limiting
                time.sleep(0.1)
                
            except Exception as e:
                logger.error(f"Error querying MyVariant.info: {e}")
                # Cache as-is to avoid repeated failures
                for variant in batch:
                    if variant not in self.variant_cache:
                        self.variant_cache[variant] = variant
    
    def _normalize_tad_regions(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Normalize TAD region identifiers
        
        For TAD regions, we create standardized identifiers based on genomic coordinates:
        Format: TAD_chr{chromosome}_{start}_{end}
        
        Args:
            df: DataFrame with tad_region column
            
        Returns:
            DataFrame with normalized TAD region IDs
        """
        logger.info(f"Normalizing {df['tad_region'].nunique()} unique TAD region identifiers")
        
        # If we have chr, start, end columns, create standardized TAD IDs
        if all(col in df.columns for col in ['chr', 'start', 'end']):
            df['tad_region_original'] = df['tad_region']
            df['tad_region_normalized'] = df.apply(
                lambda row: f"TAD_{row['chr']}_{int(row['start'])}_{int(row['end'])}",
                axis=1
            )
            logger.info("Created standardized TAD region identifiers from coordinates")
        else:
            # Just clean up existing identifiers
            df['tad_region_original'] = df['tad_region']
            df['tad_region_normalized'] = df['tad_region'].str.replace(r'[^a-zA-Z0-9_]', '_', regex=True)
            logger.info("Cleaned existing TAD region identifiers")
        
        return df
    
    def get_normalization_summary(self, df: pd.DataFrame) -> Dict[str, any]:
        """
        Get summary statistics for ID normalization
        
        Args:
            df: Normalized DataFrame
            
        Returns:
            Dictionary of normalization statistics
        """
        summary = {
            'relationship_type': self.relationship_type,
            'total_rows': len(df),
        }
        
        # Gene normalization stats
        if 'gene_id_normalized' in df.columns:
            original_genes = df['gene_id_original'].nunique()
            normalized_genes = df['gene_id_normalized'].nunique()
            genes_changed = (df['gene_id_original'] != df['gene_id_normalized']).sum()
            
            summary['gene_normalization'] = {
                'original_unique': original_genes,
                'normalized_unique': normalized_genes,
                'rows_changed': genes_changed,
                'success_rate': f"{(df['gene_id_normalized'].notna().sum() / len(df) * 100):.2f}%"
            }
        
        # Variant normalization stats (eQTL only)
        if self.relationship_type == 'eqtl_association' and 'variant_id_normalized' in df.columns:
            original_variants = df['variant_id_original'].nunique()
            normalized_variants = df['variant_id_normalized'].nunique()
            variants_changed = (df['variant_id_original'] != df['variant_id_normalized']).sum()
            
            summary['variant_normalization'] = {
                'original_unique': original_variants,
                'normalized_unique': normalized_variants,
                'rows_changed': variants_changed,
                'success_rate': f"{(df['variant_id_normalized'].notna().sum() / len(df) * 100):.2f}%"
            }
        
        # TAD normalization stats (TAD only)
        if self.relationship_type == 'in_tad_region' and 'tad_region_normalized' in df.columns:
            original_tads = df['tad_region_original'].nunique()
            normalized_tads = df['tad_region_normalized'].nunique()
            tads_changed = (df['tad_region_original'] != df['tad_region_normalized']).sum()
            
            summary['tad_normalization'] = {
                'original_unique': original_tads,
                'normalized_unique': normalized_tads,
                'rows_changed': tads_changed,
            }
        
        return summary


# Convenience functions
def create_eqtl_normalizer(cache_dir: Optional[Path] = None) -> MultiRelationshipNormalizer:
    """Create a normalizer for eQTL associations"""
    return MultiRelationshipNormalizer('eqtl_association', cache_dir)


def create_tad_normalizer(cache_dir: Optional[Path] = None) -> MultiRelationshipNormalizer:
    """Create a normalizer for TAD regions"""
    return MultiRelationshipNormalizer('in_tad_region', cache_dir)
