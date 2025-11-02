# #!/usr/bin/env python3
# """
# Convert Prolog facts to AMIE TSV format

# Usage:
#     python convert_facts_to_amie.py input.pl output.tsv
# """

# import sys
# import re
# from pathlib import Path

# def convert_prolog_to_tsv(input_file: Path, output_file: Path):
#     """Convert Prolog facts to AMIE TSV format"""
    
#     triples = []
    
#     with open(input_file, 'r') as f:
#         for line in f:
#             line = line.strip()
            
#             # Skip comments and empty lines
#             if not line or line.startswith('%'):
#                 continue
            
#             # Match Prolog facts: predicate(arg1, arg2, ...).
#             match = re.match(r'(\w+)\((.*?)\)\.', line)
#             if match:
#                 predicate = match.group(1)
#                 args_str = match.group(2)
                
#                 # Parse arguments (handle simple comma-separated args)
#                 args = [arg.strip() for arg in args_str.split(',')]
                
#                 if len(args) == 2:
#                     # Binary predicate: predicate(subject, object)
#                     subject = args[0]
#                     obj = args[1]
#                     triples.append((subject, predicate, obj))
#                 elif len(args) == 3:
#                     # For ternary predicates like eqtl_association(variant, gene, tissue)
#                     # Create the main binary relationship: variant -> gene
#                     subject = args[0]  # variant (e.g., rs4246500)
#                     obj = args[1]      # gene (e.g., ENSG00000237094)  
#                     tissue = args[2]   # tissue (e.g., tissue_Adipose_Subcutaneous)
                    
#                     # Main eQTL relationship
#                     triples.append((subject, predicate, obj))
                    
#                     # Optional: Add tissue context as separate relationships
#                     # triples.append((subject, "expressed_in", tissue))
#                     # triples.append((obj, "expressed_in", tissue))
    
#     # Write TSV format
#     with open(output_file, 'w') as f:
#         for subject, predicate, obj in triples:
#             f.write(f"{subject}\t{predicate}\t{obj}\n")
    
#     print(f"✓ Converted {len(triples)} facts from {input_file} to {output_file}")
#     return len(triples)

# if __name__ == "__main__":
#     if len(sys.argv) != 3:
#         print("Usage: python convert_facts_to_amie.py input.pl output.tsv")
#         sys.exit(1)
    
#     input_file = Path(sys.argv[1])
#     output_file = Path(sys.argv[2])
    
#     if not input_file.exists():
#         print(f"Error: Input file {input_file} does not exist")
#         sys.exit(1)
    
#     convert_prolog_to_tsv(input_file, output_file)
#!/usr/bin/env python3
"""
Convert Prolog facts to AMIE TSV format

Usage:
    python convert_facts_to_amie.py input.pl output.tsv
"""

import sys
import re
from pathlib import Path

def convert_prolog_to_tsv(input_file: Path, output_file: Path):
    """Convert Prolog facts to AMIE TSV format"""
    
    triples = []
    
    with open(input_file, 'r') as f:
        for line in f:
            line = line.strip()
            
            # Skip comments and empty lines
            if not line or line.startswith('%'):
                continue
            
            # Match Prolog facts: predicate(arg1, arg2, ...).
            match = re.match(r'(\w+)\((.*?)\)\.', line)
            if match:
                predicate = match.group(1)
                args_str = match.group(2)
                
                # Parse arguments (handle simple comma-separated args)
                args = [arg.strip() for arg in args_str.split(',')]
                
                if len(args) == 2:
                    # Binary predicate: predicate(subject, object)
                    subject = args[0].strip("'")  # Remove quotes
                    obj = args[1].strip("'")      # Remove quotes
                    
                    # Special handling for TAD regions: remove the ID prefix (e.g., "2038_")
                    if predicate == 'in_tad_region' and '_' in obj:
                        # Split by '_' and remove the first part (the ID)
                        parts = obj.split('_', 1)  # Split only on first '_'
                        if len(parts) > 1:
                            obj = parts[1]  # Keep everything after the first '_'
                    
                    triples.append((subject, predicate, obj))
                elif len(args) == 3:
                    # For ternary predicates like eqtl_association(variant, gene, tissue)
                    # Create the main binary relationship: variant -> gene
                    subject = args[0].strip("'")  # Remove quotes
                    obj = args[1].strip("'")      # Remove quotes
                    tissue = args[2].strip("'")   # Remove quotes (though not used in triple)
                    
                    # Main eQTL relationship
                    triples.append((subject, predicate, obj))
                    
                    # Optional: Add tissue context as separate relationships
                    # triples.append((subject, "expressed_in", tissue))
                    # triples.append((obj, "expressed_in", tissue))
    
    # Write TSV format
    with open(output_file, 'w') as f:
        for subject, predicate, obj in triples:
            f.write(f"{subject}\t{predicate}\t{obj}\n")
    
    print(f"✓ Converted {len(triples)} facts from {input_file} to {output_file}")
    return len(triples)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print("Usage: python convert_facts_to_amie.py input.pl output.tsv")
        sys.exit(1)
    
    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2])
    
    if not input_file.exists():
        print(f"Error: Input file {input_file} does not exist")
        sys.exit(1)
    
    convert_prolog_to_tsv(input_file, output_file)