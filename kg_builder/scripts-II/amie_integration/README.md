# AMIE Integration Module

This module integrates AMIE (Association Rule Mining under Incomplete Evidence) for discovering logical rules from your knowledge graph data.

## What is AMIE?

AMIE is a rule mining system that discovers Horn clause rules from knowledge graphs with statistical confidence guarantees. It uses the Partial Completeness Assumption (PCA) to handle incomplete data.

Example discovered rule:
```prolog
% Confidence: 0.84, Support: 1204
eqtl_association(V, G) :- 
    in_tad_region(G, T), 
    located_in(V, T).
```

## Installation

### 1. Install Java (if not already installed)

```bash
# Ubuntu/Debian
sudo apt-get install default-jre

# macOS
brew install openjdk

# Verify installation
java -version
```

### 2. Download AMIE

```bash
# Create tools directory
mkdir -p /home/aj7479/Desktop/hypothesis-generation_demo/eqtl_kg_project/tools

# Option 1: Download pre-built JAR
cd /home/aj7479/Desktop/hypothesis-generation_demo/eqtl_kg_project/tools
wget https://github.com/dig-team/AMIE/releases/download/v3.5.1/amie3.5.1.jar

# Option 2: Build from source
git clone https://github.com/lajus/amie.git
cd amie
mvn clean package
cp target/amie-3.0-SNAPSHOT.jar ../amie_plus.jar
```

### 3. Verify AMIE Installation

```bash
java -jar ./tools/amie3.5.1.jar --help
```

## Usage

### Running the Complete Pipeline with AMIE

```bash
cd /home/aj7479/Desktop/hypothesis-generation_demo/eqtl_kg_project/scripts-II
python main_pipeline.py --predicates eqtl_association in_tad_region
```

The pipeline will automatically:
1. Load and process your data
2. Generate Prolog facts
3. Export facts to TSV format for AMIE
4. Run AMIE rule mining
5. Convert discovered rules to Prolog format

### Output Files

After running, you'll find:

```
pipeline_output/
├── processed_data/
│   └── kg_facts.tsv              # TSV export for AMIE
├── prolog_facts/
│   ├── all_facts.pl              # Your original Prolog facts
│   └── mined_rules.pl            # Discovered rules from AMIE
└── amie_output/
    └── amie_rules.tsv            # Raw AMIE output
```

## Configuration

You can customize AMIE parameters by modifying the initialization in `main_pipeline.py`:

```python
amie = AMIEIntegration(
    amie_jar_path="./tools/amie_plus.jar",
    min_support=10,        # Minimum number of examples (lower = more rules)
    min_confidence=0.1,    # Minimum confidence 0-1 (higher = higher quality)
    max_rule_length=3      # Maximum atoms in rule body (higher = more complex rules)
)
```

### Parameter Guidelines

- **min_support**: Start with 10, increase if too many rules
- **min_confidence**: 
  - 0.1 for exploratory mining
  - 0.5 for moderate quality
  - 0.7+ for high-quality rules only
- **max_rule_length**: 
  - 2-3 for simple patterns
  - 4-5 for complex multi-hop reasoning

## Example Output

### Input Facts (kg_facts.tsv)
```tsv
variant_rs12345	eqtl_association	gene_ENSG00000123
gene_ENSG00000123	in_tad_region	tad_chr1_1000000
variant_rs12345	on_chromosome	chr1
```

### Discovered Rules (mined_rules.pl)
```prolog
% Rules discovered by AMIE
% Generated: 2025-10-24 14:30:00
% Total rules: 15

% Confidence: 0.842, Support: 1204
eqtl_association(V, G) :- in_tad_region(G, T), on_chromosome(V, C), on_chromosome(T, C).

% Confidence: 0.756, Support: 892
in_regulatory_region(V, E) :- eqtl_association(V, G), associated_with(E, G).

% Confidence: 0.891, Support: 2341
regulatory_effect(V, G) :- in_regulatory_region(V, E), associated_with(E, G).
```

## Troubleshooting

### AMIE jar not found
```
ERROR: AMIE jar not found at ./tools/amie_plus.jar
```
**Solution**: Download AMIE following the installation instructions above.

### Java not found
```
ERROR: Java not found. Please install Java Runtime Environment (JRE)
```
**Solution**: Install Java as shown in the installation section.

### AMIE timeout
```
ERROR: AMIE execution timed out after 1 hour
```
**Solution**: 
- Reduce your dataset size
- Increase min_support parameter
- Reduce max_rule_length

### Out of memory
```
ERROR: Java heap space
```
**Solution**: Increase heap size in `amie_integration.py`:
```python
cmd = [
    'java',
    '-Xmx16G',  # Increase from 8G to 16G
    '-jar', str(self.amie_jar),
    ...
]
```

## Using Discovered Rules

Load both facts and discovered rules in your Prolog system:

```prolog
% Load original facts
:- [all_facts].

% Load discovered rules
:- [mined_rules].

% Query using discovered rules
?- eqtl_association(V, G), in_tad_region(G, T).

% Find all regulatory effects
?- regulatory_effect(V, G).
```

## References

- AMIE Paper: https://www.mpi-inf.mpg.de/~jlajus/amie
- AMIE GitHub: https://github.com/lajus/amie
- Documentation: https://github.com/lajus/amie/wiki
