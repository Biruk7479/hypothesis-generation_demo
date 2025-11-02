"""
AMIE Integration for Knowledge Graph Rule Mining

This module provides integration with AMIE (Association Rule Mining under Incomplete Evidence)
for discovering logical rules from knowledge graph data.
"""

import pandas as pd
import subprocess
import re
from pathlib import Path
from typing import Dict, List, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class AMIEIntegration:
    """
    Integration layer for AMIE rule mining in the genomics pipeline
    
    AMIE mines Horn clause rules from knowledge graphs with statistical
    confidence guarantees using the Partial Completeness Assumption (PCA).
    """
    
    def __init__(self, 
                 amie_jar_path: str = "./tools/amie3.5.1.jar",
                 min_support: int = 10,
                 min_confidence: float = 0.1,
                 max_rule_length: int = 3):
        """
        Initialize AMIE integration
        
        Args:
            amie_jar_path: Path to AMIE jar file
            min_support: Minimum number of examples for a rule
            min_confidence: Minimum confidence threshold (0-1)
            max_rule_length: Maximum number of atoms in rule body
        """
        self.amie_jar = Path(amie_jar_path)
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.max_rule_length = max_rule_length
        
        if not self.amie_jar.exists():
            logger.warning(f"AMIE jar not found at {self.amie_jar}")
            logger.warning("Download from: https://github.com/lajus/amie")
    
    def export_facts_to_tsv(self, 
                            indexed_data: Dict[str, pd.DataFrame], 
                            output_file: Path) -> int:
        """
        Export indexed DataFrames to AMIE-compatible TSV format
        
        AMIE requires tab-separated files with three columns:
        subject    predicate    object
        
        Args:
            indexed_data: Dictionary of predicate -> DataFrame
            output_file: Output TSV file path
            
        Returns:
            Number of triples exported
        """
        logger.info(f"Exporting facts to TSV for AMIE: {output_file}")
        
        all_triples = []
        predicate_stats = {}
        
        for predicate, df in indexed_data.items():
            triples = self._dataframe_to_triples(predicate, df)
            all_triples.extend(triples)
            predicate_stats[predicate] = len(triples)
            logger.info(f"  {predicate}: {len(triples)} triples")
        
        # Write to TSV (tab-separated, no header)
        with open(output_file, 'w', encoding='utf-8') as f:
            for subject, pred, obj in all_triples:
                # Clean values for TSV format
                subject = self._clean_value(subject)
                pred = self._clean_value(pred)
                obj = self._clean_value(obj)
                f.write(f"{subject}\t{pred}\t{obj}\n")
        
        logger.info(f"✓ Exported {len(all_triples)} triples to {output_file}")
        
        return len(all_triples)
    
    def _dataframe_to_triples(self, 
                              predicate: str, 
                              df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """
        Convert a DataFrame to triples based on predicate type
        
        Args:
            predicate: Predicate name
            df: DataFrame with predicate data
            
        Returns:
            List of (subject, predicate, object) triples
        """
        triples = []
        
        try:
            if predicate == 'eqtl_association':
                triples = self._convert_eqtl(df)
            elif predicate == 'in_tad_region':
                triples = self._convert_tad(df)
            elif predicate == 'in_regulatory_region':
                triples = self._convert_regulatory(df)
            elif predicate == 'associated_with':
                triples = self._convert_associated_with(df)
            elif predicate == 'coding_effect':
                triples = self._convert_coding_effect(df)
            elif predicate == 'activity_by_contact':
                triples = self._convert_activity_by_contact(df)
            elif predicate == 'binds_to':
                triples = self._convert_binds_to(df)
            elif predicate == 'regulates':
                triples = self._convert_regulates(df)
            else:
                # Generic conversion: assumes first column is subject, second is object
                triples = self._convert_generic(predicate, df)
        
        except Exception as e:
            logger.warning(f"Failed to convert {predicate}: {e}")
        
        return triples
    
    def _convert_eqtl(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert eQTL associations to triples"""
        triples = []
        
        for _, row in df.iterrows():
            # Get IDs (check both normalized and original column names)
            variant_id = row.get('variant_id_normalized', row.get('variant_id', None))
            gene_id = row.get('gene_id_normalized', row.get('gene_id', None))
            
            if pd.notna(variant_id) and pd.notna(gene_id):
                # Main eQTL triple
                triples.append((
                    f"variant_{variant_id}",
                    "eqtl_association",
                    f"gene_{gene_id}"
                ))
                
                # Add tissue context if available
                if 'tissue' in row and pd.notna(row['tissue']):
                    tissue = str(row['tissue']).replace(' ', '_')
                    triples.append((
                        f"variant_{variant_id}",
                        "expressed_in",
                        f"tissue_{tissue}"
                    ))
                    triples.append((
                        f"gene_{gene_id}",
                        "expressed_in",
                        f"tissue_{tissue}"
                    ))
                
                # Add chromosome info
                if 'chr' in row and pd.notna(row['chr']):
                    triples.append((
                        f"variant_{variant_id}",
                        "on_chromosome",
                        f"chr{row['chr']}"
                    ))
        
        return triples
    
    def _convert_tad(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert TAD region associations to triples"""
        triples = []
        
        for _, row in df.iterrows():
            gene_id = row.get('gene_id_normalized', row.get('gene_id', None))
            tad_id = row.get('tad_id', None)
            
            if pd.notna(gene_id) and pd.notna(tad_id):
                triples.append((
                    f"gene_{gene_id}",
                    "in_tad_region",
                    f"tad_{tad_id}"
                ))
                
                # Add TAD chromosome info
                if 'chr' in row and pd.notna(row['chr']):
                    triples.append((
                        f"tad_{tad_id}",
                        "on_chromosome",
                        f"chr{row['chr']}"
                    ))
                    triples.append((
                        f"gene_{gene_id}",
                        "on_chromosome",
                        f"chr{row['chr']}"
                    ))
        
        return triples
    
    def _convert_regulatory(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert regulatory region associations to triples"""
        triples = []
        
        for _, row in df.iterrows():
            variant_id = row.get('variant_id', None)
            region_id = row.get('enhancer_id', row.get('region_id', None))
            
            if pd.notna(variant_id) and pd.notna(region_id):
                triples.append((
                    f"variant_{variant_id}",
                    "in_regulatory_region",
                    f"enhancer_{region_id}"
                ))
                
                # Add enhancer type if available
                if 'region_type' in row and pd.notna(row['region_type']):
                    region_type = str(row['region_type']).lower()
                    if 'super' in region_type:
                        triples.append((
                            f"enhancer_{region_id}",
                            "enhancer_type",
                            "super_enhancer"
                        ))
                    else:
                        triples.append((
                            f"enhancer_{region_id}",
                            "enhancer_type",
                            "typical_enhancer"
                        ))
                
                # Add chromosome info if available
                if 'chr' in row and pd.notna(row['chr']):
                    triples.append((
                        f"enhancer_{region_id}",
                        "on_chromosome",
                        f"chr{row['chr']}"
                    ))
        
        return triples
    
    def _convert_associated_with(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert enhancer-gene associations to triples"""
        triples = []
        
        for _, row in df.iterrows():
            enhancer_id = row.get('enhancer_id', row.get('region_id', None))
            gene_id = row.get('gene_id_normalized', row.get('gene_id', None))
            
            if pd.notna(enhancer_id) and pd.notna(gene_id):
                triples.append((
                    f"enhancer_{enhancer_id}",
                    "associated_with",
                    f"gene_{gene_id}"
                ))
                
                # Add distance category if available
                if 'distance' in row and pd.notna(row['distance']):
                    distance = int(row['distance'])
                    # Discretize distance for AMIE pattern mining
                    if distance < 10000:
                        dist_category = "very_close"
                    elif distance < 50000:
                        dist_category = "close"
                    elif distance < 100000:
                        dist_category = "medium"
                    else:
                        dist_category = "far"
                    
                    triples.append((
                        f"enhancer_{enhancer_id}",
                        f"distance_{dist_category}",
                        f"gene_{gene_id}"
                    ))
        
        return triples
    
    def _convert_coding_effect(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert coding effects to triples (reified n-ary predicate)"""
        triples = []
        
        for _, row in df.iterrows():
            variant_id = row.get('variant_id', None)
            gene_id = row.get('gene_id', None)
            
            if pd.notna(variant_id) and pd.notna(gene_id):
                # Create reified coding effect entity
                effect_id = f"effect_{variant_id}_{gene_id}"
                
                triples.append((
                    effect_id,
                    "type",
                    "coding_effect"
                ))
                triples.append((
                    effect_id,
                    "affects_gene",
                    f"gene_{gene_id}"
                ))
                triples.append((
                    effect_id,
                    "caused_by_variant",
                    f"variant_{variant_id}"
                ))
                
                # Add effect details if available
                if 'effect_type' in row and pd.notna(row['effect_type']):
                    triples.append((
                        effect_id,
                        "has_effect_type",
                        str(row['effect_type']).replace(' ', '_')
                    ))
                
                if 'ref' in row and 'alt' in row:
                    if pd.notna(row['ref']) and pd.notna(row['alt']):
                        triples.append((
                            effect_id,
                            "nucleotide_change",
                            f"{row['ref']}_to_{row['alt']}"
                        ))
        
        return triples
    
    def _convert_activity_by_contact(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert activity by contact to triples"""
        triples = []
        
        for _, row in df.iterrows():
            variant_id = row.get('variant_id', None)
            gene_id = row.get('gene_id', None)
            
            if pd.notna(variant_id) and pd.notna(gene_id):
                triples.append((
                    f"variant_{variant_id}",
                    "activity_by_contact",
                    f"gene_{gene_id}"
                ))
        
        return triples
    
    def _convert_binds_to(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert binding relationships to triples"""
        triples = []
        
        for _, row in df.iterrows():
            tf_id = row.get('tf_id', row.get('transcription_factor', None))
            target_id = row.get('target_id', row.get('tfbs_id', None))
            
            if pd.notna(tf_id) and pd.notna(target_id):
                triples.append((
                    f"tf_{tf_id}",
                    "binds_to",
                    f"tfbs_{target_id}"
                ))
        
        return triples
    
    def _convert_regulates(self, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Convert regulatory relationships to triples"""
        triples = []
        
        for _, row in df.iterrows():
            tf_id = row.get('tf_id', row.get('transcription_factor', None))
            gene_id = row.get('gene_id', None)
            
            if pd.notna(tf_id) and pd.notna(gene_id):
                triples.append((
                    f"tf_{tf_id}",
                    "regulates",
                    f"gene_{gene_id}"
                ))
        
        return triples
    
    def _convert_generic(self, predicate: str, df: pd.DataFrame) -> List[Tuple[str, str, str]]:
        """Generic conversion for unknown predicates"""
        triples = []
        
        if len(df.columns) >= 2:
            for _, row in df.iterrows():
                subject = row.iloc[0]
                obj = row.iloc[1]
                
                if pd.notna(subject) and pd.notna(obj):
                    triples.append((
                        str(subject),
                        predicate,
                        str(obj)
                    ))
        
        return triples
    
    def _clean_value(self, value: str) -> str:
        """Clean value for TSV format"""
        value = str(value).strip()
        # Replace tabs and newlines
        value = value.replace('\t', ' ').replace('\n', ' ')
        # Remove extra whitespace
        value = re.sub(r'\s+', '_', value)
        return value
    
    def run_amie(self, input_tsv: Path, output_dir: Path) -> Optional[Path]:
        """
        Run AMIE rule mining on the input TSV file
        
        Args:
            input_tsv: Path to input TSV file
            output_dir: Directory for AMIE outputs
            
        Returns:
            Path to AMIE output file, or None if failed
        """
        if not self.amie_jar.exists():
            logger.error(f"AMIE jar not found at {self.amie_jar}")
            logger.error("Download from: https://github.com/lajus/amie")
            logger.error("  git clone https://github.com/lajus/amie")
            logger.error("  cd amie && mvn clean package")
            return None
        
        output_dir.mkdir(parents=True, exist_ok=True)
        output_file = output_dir / "amie_rules.tsv"
        
        logger.info(f"Running AMIE rule mining...")
        logger.info(f"  Input file: {input_tsv}")
        logger.info(f"  Min support: {self.min_support}")
        logger.info(f"  Min confidence: {self.min_confidence}")
        logger.info(f"  Max rule length: {self.max_rule_length}")
        
        # Build AMIE command
        cmd = [
            'java',
            '-Xmx8G',  # 8GB heap
            '-jar', str(self.amie_jar),
            '-mins', str(self.min_support),
            '-minc', str(self.min_confidence),
            '-maxad', str(self.max_rule_length),
            '-bias', 'lazy',  # Use lazy evaluation (faster)
            str(input_tsv)
        ]
        
        try:
            logger.info(f"  Executing: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=3600  # 1 hour timeout
            )
            
            if result.returncode != 0:
                logger.error(f"AMIE failed with return code {result.returncode}")
                logger.error(f"STDERR: {result.stderr}")
                return None
            
            # Save output
            with open(output_file, 'w') as f:
                f.write(result.stdout)
            
            # Count rules
            rule_count = len([line for line in result.stdout.split('\n') 
                            if '?' in line and ('<==' in line or '<=' in line)])
            
            logger.info(f"✓ AMIE completed: {rule_count} rules discovered")
            logger.info(f"✓ Output saved to: {output_file}")
            
            return output_file
            
        except subprocess.TimeoutExpired:
            logger.error("AMIE execution timed out after 1 hour")
            return None
        except FileNotFoundError:
            logger.error("Java not found. Please install Java Runtime Environment (JRE)")
            logger.error("  Ubuntu/Debian: sudo apt-get install default-jre")
            logger.error("  macOS: brew install openjdk")
            return None
        except Exception as e:
            logger.error(f"AMIE execution failed: {str(e)}")
            return None
    
    def parse_amie_output(self, amie_output_file: Path) -> List[Dict]:
        """
        Parse AMIE output into structured format
        
        AMIE outputs rules in the format:
        ?a predicate ?b <= ?a pred1 ?c  ?c pred2 ?b    confidence    support
        
        Args:
            amie_output_file: Path to AMIE output file
            
        Returns:
            List of parsed rules with metadata
        """
        logger.info(f"Parsing AMIE output from {amie_output_file}...")
        
        rules = []
        
        with open(amie_output_file, 'r') as f:
            for line in f:
                # Skip empty lines and headers
                if not line.strip() or not ('?' in line and ('<=' in line or '<==' in line)):
                    continue
                
                parsed = self._parse_rule_line(line)
                if parsed:
                    rules.append(parsed)
        
        logger.info(f"✓ Parsed {len(rules)} rules")
        return rules
    
    def _parse_rule_line(self, line: str) -> Optional[Dict]:
        """Parse a single AMIE rule line"""
        try:
            # AMIE format: ?a pred ?b <= ?a pred1 ?c  ?c pred2 ?b    confidence    support
            
            # Split on <= or <==
            if '<==' in line:
                parts = line.split('<==')
            elif '<=' in line:
                parts = line.split('<=')
            else:
                return None
            
            if len(parts) != 2:
                return None
            
            head = parts[0].strip()
            rest = parts[1].strip()
            
            # Split body and statistics (separated by multiple spaces/tabs)
            rest_parts = re.split(r'\s{2,}|\t+', rest)
            body = rest_parts[0].strip()
            
            # Extract statistics
            confidence = float(rest_parts[1]) if len(rest_parts) > 1 else 0.0
            support = int(float(rest_parts[2])) if len(rest_parts) > 2 else 0
            
            return {
                'head': head,
                'body': body,
                'confidence': confidence,
                'support': support,
                'raw': line.strip()
            }
            
        except Exception as e:
            logger.debug(f"Failed to parse rule line: {line[:100]}... Error: {e}")
            return None
    
    def convert_to_prolog(self, parsed_rules: List[Dict], output_file: Path) -> int:
        """
        Convert parsed AMIE rules to Prolog format
        
        Args:
            parsed_rules: List of parsed rules
            output_file: Output Prolog file
            
        Returns:
            Number of rules converted
        """
        logger.info(f"Converting {len(parsed_rules)} rules to Prolog format...")
        
        prolog_rules = []
        
        for rule in parsed_rules:
            prolog = self._rule_to_prolog(rule)
            if prolog:
                prolog_rules.append(prolog)
        
        # Write to file
        with open(output_file, 'w') as f:
            f.write("% Rules discovered by AMIE\n")
            f.write(f"% Generated: {pd.Timestamp.now()}\n")
            f.write(f"% Total rules: {len(prolog_rules)}\n")
            f.write(f"% Min support: {self.min_support}\n")
            f.write(f"% Min confidence: {self.min_confidence}\n\n")
            
            for prolog in prolog_rules:
                f.write(f"{prolog}\n\n")
        
        logger.info(f"✓ Saved {len(prolog_rules)} Prolog rules to {output_file}")
        return len(prolog_rules)
    
    def _rule_to_prolog(self, rule: Dict) -> Optional[str]:
        """
        Convert single AMIE rule to Prolog format
        
        Example:
        AMIE: ?a eqtl_association ?b <= ?a in_tad_region ?c  ?c associated_with ?b
        Prolog: eqtl_association(A, B) :- in_tad_region(A, C), associated_with(C, B).
        """
        try:
            # Parse head: ?a predicate ?b
            head_parts = rule['head'].split()
            if len(head_parts) < 3:
                return None
            
            var1 = head_parts[0].replace('?', '').upper()
            pred = head_parts[1]
            var2 = head_parts[2].replace('?', '').upper()
            
            prolog_head = f"{pred}({var1}, {var2})"
            
            # Parse body: ?a pred1 ?c  ?c pred2 ?b
            body_atoms = []
            body_parts = rule['body'].split()
            
            i = 0
            while i < len(body_parts):
                if i + 2 < len(body_parts):
                    v1 = body_parts[i].replace('?', '').upper()
                    p = body_parts[i + 1]
                    v2 = body_parts[i + 2].replace('?', '').upper()
                    body_atoms.append(f"{p}({v1}, {v2})")
                    i += 3
                else:
                    break
            
            if not body_atoms:
                return None
            
            prolog_body = ", ".join(body_atoms)
            
            # Add metadata as comment
            confidence = rule['confidence']
            support = rule['support']
            
            prolog_rule = f"% Confidence: {confidence:.3f}, Support: {support}\n"
            prolog_rule += f"{prolog_head} :- {prolog_body}."
            
            return prolog_rule
            
        except Exception as e:
            logger.debug(f"Failed to convert rule to Prolog: {e}")
            return None
