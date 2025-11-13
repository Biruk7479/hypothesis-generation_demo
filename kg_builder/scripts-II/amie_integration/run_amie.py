#!/usr/bin/env python3
"""
Run AMIE rule mining on genomics facts

Usage:
    python run_amie.py input_facts.tsv output_dir/
"""

import sys
import subprocess
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def run_amie(input_tsv: Path, output_dir: Path, min_support: int = 10, min_confidence: float = 0.1, max_rule_length: int = 3):
    """
    Run AMIE rule mining
    
    Args:
        input_tsv: Input TSV file with facts
        output_dir: Output directory for results
        min_support: Minimum number of examples for a rule (default: 10)
        min_confidence: Minimum confidence threshold 0-1 (default: 0.1)
        max_rule_length: Maximum atoms in rule body (default: 3)
    """
    
    amie_jar = Path(__file__).parent / "tools" / "amie3.5.1.jar"
    
    if not amie_jar.exists():
        logging.error(f"AMIE jar not found at {amie_jar}")
        logging.error("Make sure AMIE is downloaded and placed in the tools/ directory")
        return None
    
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / "amie_rules.tsv"
    
    logging.info(f"Running AMIE rule mining...")
    logging.info(f"  Input: {input_tsv}")
    logging.info(f"  Min support: {min_support}")
    logging.info(f"  Min confidence: {min_confidence}")
    logging.info(f"  Max rule length: {max_rule_length}")
    
    # AMIE command
    cmd = [
        'java',
        '-Xmx8G',  # 8GB heap size
        '-jar', str(amie_jar),
        '-mins', str(min_support),      # Minimum support
        '-minc', str(min_confidence),   # Minimum confidence  
        '-maxad', str(max_rule_length), # Maximum rule atoms
        '-bias', 'lazy',                # Use lazy evaluation (faster)
        '-nc', '4',                     # No constants in rule bodies
        str(input_tsv)
    ]

    cmd.append(str(input_tsv))
    
    try:
        logging.info(f"  Executing: {' '.join(cmd)}")
        
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=3600  # 1 hour timeout
        )
        
        if result.returncode != 0:
            logging.error(f"AMIE failed with return code {result.returncode}")
            logging.error(f"STDERR: {result.stderr}")
            return None
        
        # Save output
        with open(output_file, 'w') as f:
            f.write(result.stdout)
        
        # Count rules discovered
        lines = result.stdout.split('\\n')
        rule_lines = [line for line in lines if '?' in line and ('<=' in line or '<==' in line)]
        rule_count = len(rule_lines)
        
        logging.info(f"✓ AMIE completed successfully!")
        logging.info(f"✓ Rules discovered: {rule_count}")
        logging.info(f"✓ Output saved to: {output_file}")
        
        return output_file
        
    except subprocess.TimeoutExpired:
        logging.error("AMIE execution timed out after 1 hour")
        return None
    except FileNotFoundError:
        logging.error("Java not found. Please install Java Runtime Environment:")
        logging.error("  Ubuntu/Debian: sudo apt-get install default-jre")
        logging.error("  macOS: brew install openjdk")
        return None
    except Exception as e:
        logging.error(f"AMIE execution failed: {e}")
        return None

def parse_amie_rules(amie_output_file: Path, output_prolog_file: Path):
    """Parse AMIE output and convert to readable Prolog rules"""
    
    rules = []
    
    with open(amie_output_file, 'r') as f:
        content = f.read()
    
    lines = content.split('\\n')
    
    for line in lines:
        if '?' in line and ('<=' in line or '<==' in line):
            # Parse rule line
            if '<==' in line:
                parts = line.split('<==')
            elif '<=' in line:
                parts = line.split('<=')
            else:
                continue
                
            if len(parts) == 2:
                head = parts[0].strip()
                rest = parts[1].strip()
                
                # Extract confidence and support (usually at the end)
                rule_parts = rest.split('\\t')
                body = rule_parts[0].strip()
                
                confidence = float(rule_parts[1]) if len(rule_parts) > 1 else 0.0
                support = int(float(rule_parts[2])) if len(rule_parts) > 2 else 0
                
                rules.append({
                    'head': head,
                    'body': body, 
                    'confidence': confidence,
                    'support': support
                })
    
    # Convert to Prolog format
    with open(output_prolog_file, 'w') as f:
        f.write("% AMIE-discovered rules\\n")
        f.write(f"% Total rules: {len(rules)}\\n\\n")
        
        for rule in rules:
            f.write(f"% Confidence: {rule['confidence']:.3f}, Support: {rule['support']}\\n")
            
            # Simple conversion (more sophisticated parsing could be added)
            head_clean = rule['head'].replace('?', '').replace(' ', '').lower()
            body_clean = rule['body'].replace('?', '').replace('  ', ', ').lower()
            
            f.write(f"% {rule['head']} <= {rule['body']}\\n")
            f.write(f"% Prolog equivalent would need variable mapping\\n\\n")
    
    logging.info(f"✓ Parsed {len(rules)} rules and saved to {output_prolog_file}")
    return len(rules)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python run_amie.py input_facts.tsv output_dir/ [min_support] [min_confidence] [max_rule_length]")
        print()
        print("Examples:")
        print("  python run_amie.py facts.tsv results/")
        print("  python run_amie.py facts.tsv results/ 5 0.05 2")
        sys.exit(1)
    
    input_tsv = Path(sys.argv[1])
    output_dir = Path(sys.argv[2])
    
    # Optional parameters
    min_support = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    min_confidence = float(sys.argv[4]) if len(sys.argv) > 4 else 0.1
    max_rule_length = int(sys.argv[5]) if len(sys.argv) > 5 else 3
    
    if not input_tsv.exists():
        logging.error(f"Input file {input_tsv} does not exist")
        sys.exit(1)
    
    # Run AMIE
    amie_output = run_amie(input_tsv, output_dir, min_support, min_confidence, max_rule_length)
    
    if amie_output:
        # Parse results
        prolog_output = output_dir / "amie_rules.pl"
        parse_amie_rules(amie_output, prolog_output)
