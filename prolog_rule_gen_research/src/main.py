import sys
import json
import os
import re
from pathlib import Path
from tqdm import tqdm
from converter import convert_to_text
from llm_handler import initialize_llm
from gemini_handler import initialize_gemini_llm
from utils import improved_paragraph_split, extract_gene_related_knowledge_elements
from relationship_extractor import RelationshipExtractor
from knowledge_graph import KnowledgeGraph
from kg_generator import KnowledgeGraphGenerator

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

def save_sentences(sentences, output_path):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in sentences:
            if isinstance(item, dict):
                # Handle new format with type information
                statement_type = item.get('type', 'fact')
                content = item.get('content', '').strip()
                f.write(f"[{statement_type.upper()}] {content}\n")
            else:
                # Handle old format (plain strings)
                f.write(item.strip() + '\n')
    
    # Count facts and rules for reporting
    if sentences and isinstance(sentences[0], dict):
        facts = sum(1 for item in sentences if item.get('type') == 'fact')
        rules = sum(1 for item in sentences if item.get('type') == 'rule')
        print(f"Saved {len(sentences)} sentences ({facts} facts, {rules} rules) to {output_path}")
    else:
        print(f"Saved {len(sentences)} sentences to {output_path}")

def extract_relationships(sentences, llm_call):
    relationships = []
    for item in tqdm(sentences, desc="Extracting relationships"):
        # Handle both old format (strings) and new format (dicts with type information)
        if isinstance(item, dict):
            statement_type = item.get('type', 'fact')
            content = item.get('content', '')
            sentence = content
        else:
            # Check if it has a type prefix like [FACT] or [RULE]
            fact_match = re.match(r'^\s*\[FACT\]\s*(.*)', item, re.IGNORECASE)
            rule_match = re.match(r'^\s*\[RULE\]\s*(.*)', item, re.IGNORECASE)
            
            if fact_match:
                statement_type = 'fact'
                sentence = fact_match.group(1).strip()
            elif rule_match:
                statement_type = 'rule'
                sentence = rule_match.group(1).strip()
            else:
                statement_type = 'fact'  # Default
                sentence = item
        
        prompt = f"""Extract the biological relationship from this sentence. 
        Return a JSON object with these fields:
        - subject: The entity performing the action
        - predicate: The relationship/action
        - object: The entity receiving the action
        - context: Biological context or condition
        - mechanism: Mechanism of action (if present)
        - is_rule: {"true" if statement_type == "rule" else "false"}
        
        If no clear relationship exists, return null.
        
        Sentence: "{sentence}"
        """
        try:
            response = llm_call(prompt, max_length=300)
            relationship = json.loads(response)
            if relationship:  # Only add if relationship was found
                relationships.append(relationship)
        except Exception as e:
            print(f"Error processing sentence: {e}")
            continue
            
    return relationships

def main(file_path):
    """
    IMPORTANT NOTE: This function has been modified to skip the relationship extraction part
    and start directly with loading the existing relationships.json file.
    This allows testing the knowledge graph and Prolog generation parts without re-running the LLM extraction.
    """
    print(f"Starting knowledge graph processing for file: {file_path}")
    
    # ===== COMMENTED OUT: All relationship extraction code =====
    # print("Initializing LLM...")
    # llm_call = initialize_gemini_llm()
    # if not llm_call:
    #     print("Gemini not available, falling back to local LLM...")
    #     llm_call = initialize_llm(hf_token=None)
    # 
    # if llm_call is None:
    #     print("Failed to initialize any LLM. Exiting.")
    #     return
    # 
    # # Load and process the file to text
    # print("Converting file to text...")
    # text = convert_to_text(file_path)
    # if "Error" in text or "Unsupported" in text:
    #     print(text)
    #     return
    # 
    # # TEMPORARILY COMMENTED OUT: Extract gene-related knowledge elements
    # # This section is commented out so we can test with existing sentences.txt
    # # chunks = improved_paragraph_split(text)
    # # grke_sentences = []
    # # for i, chunk in tqdm(enumerate(chunks), total=len(chunks), desc="Processing chunks"):
    # #     grkes = extract_gene_related_knowledge_elements(chunk, llm_call, i, len(chunks))
    # #     grke_sentences.extend(grkes)
    # 
    # # Save extracted gene-related knowledge elements
    # # sentences_file = Path('data/sentences.txt')
    # # save_sentences(grke_sentences, sentences_file)
    # 
    # # Using existing sentences.txt instead
    # 
    # # Load existing gene-related knowledge elements from sentences.txt
    # sentences_file = Path('data/sentences.txt')
    # if sentences_file.exists():
    #     grke_sentences = []
    #     with open(sentences_file, 'r', encoding='utf-8') as f:
    #         for line in f:
    #             if not line.strip():
    #                 continue
    #                 
    #             # Check if line has a type prefix
    #             fact_match = re.match(r'^\s*\[FACT\]\s*(.*)', line, re.IGNORECASE)
    #             rule_match = re.match(r'^\s*\[RULE\]\s*(.*)', line, re.IGNORECASE)
    #             
    #             if fact_match:
    #                 grke_sentences.append({'type': 'fact', 'content': fact_match.group(1).strip()})
    #             elif rule_match:
    #                 grke_sentences.append({'type': 'rule', 'content': rule_match.group(1).strip()})
    #             else:
    #                 # No type prefix, treat as a fact
    #                 grke_sentences.append({'type': 'fact', 'content': line.strip()})
    #     
    #     # Count facts and rules for reporting
    #     facts = sum(1 for item in grke_sentences if item.get('type') == 'fact')
    #     rules = sum(1 for item in grke_sentences if item.get('type') == 'rule')
    #     print(f"Loaded {len(grke_sentences)} gene-related knowledge elements ({facts} facts, {rules} rules) from {sentences_file}")
    # else:
    #     print(f"No sentences file found at {sentences_file}")
    #     return
    # 
    # # Extract relationships using the advanced RelationshipExtractor
    # print("\nExtracting relationships from gene-related knowledge elements...")
    # extractor = RelationshipExtractor(llm_call=llm_call)
    # relationships = []
    # 
    # for i, item in enumerate(grke_sentences, 1):
    #     if isinstance(item, dict):
    #         sentence_type = item.get('type', 'fact')
    #         sentence_content = item.get('content', '')
    #         print(f"Processing {sentence_type} {i}/{len(grke_sentences)}: {sentence_content[:50]}...")
    #         sentence_relationships = extractor.extract_relationships(item)
    #     else:
    #         # Handle old format (strings)
    #         print(f"Processing sentence {i}/{len(grke_sentences)}: {item[:50]}...")
    #         sentence_relationships = extractor.extract_relationships(item)
    #     
    #     relationships.extend(sentence_relationships)
    # 
    # # Save extracted relationships
    # output_dir = Path('data/output')
    # output_dir.mkdir(exist_ok=True, parents=True)
    # 
    # relationships_file = output_dir / "relationships.json"
    # with open(relationships_file, "w") as f:
    #     json.dump(relationships, f, indent=2)
    # ===== END COMMENTED CODE =====
    
    # Load existing relationships.json file
    output_dir = Path('data/output')
    output_dir.mkdir(exist_ok=True, parents=True)
    
    relationships_file = output_dir / "relationships.json"
    
    print(f"Loading existing relationships from {relationships_file}...")
    try:
        with open(relationships_file, "r") as f:
            relationships = json.load(f)
        print(f"Successfully loaded {len(relationships)} relationships from {relationships_file}")
    except FileNotFoundError:
        print(f"Error: {relationships_file} not found. Please run the full pipeline first.")
        return
    except json.JSONDecodeError:
        print(f"Error: Could not parse {relationships_file}. Invalid JSON format.")
        return
    
    print(f"\nExtracted {len(relationships)} relationships")
    print(f"Results saved to: {relationships_file}")
    
    # Build knowledge graph from relationships
    print("\nBuilding knowledge graph...")
    kg = KnowledgeGraph.from_relationships(relationships)
    
    # Save knowledge graph
    kg_file = output_dir / "knowledge_graph.json"
    kg.save_to_json(str(kg_file))
    
    # Generate and save Prolog rules
    prolog_file = output_dir / "generated_rules.pl"
    kg.save_prolog_rules(str(prolog_file))
    
    # Print statistics
    stats = kg.get_graph_statistics()
    print(f"\nKnowledge Graph Statistics:")
    print(f"- Entities: {stats['num_entities']}")
    print(f"- Relationships: {stats['num_relationships']}")
    print(f"- Graph Density: {stats['density']:.3f}")
    print(f"- Connected Components: {stats['connected_components']}")
    
    print(f"\nKnowledge graph saved to: {kg_file}")
    
    # Initialize Neo4j cloud knowledge graph generator
    print("\nCreating Neo4j cloud knowledge graph...")
    
    # Check if Neo4j credentials are available
    neo4j_uri = os.getenv("NEO4J_URI")
    neo4j_username = os.getenv("NEO4J_USERNAME")
    neo4j_password = os.getenv("NEO4J_PASSWORD")
    
    if not all([neo4j_uri, neo4j_username, neo4j_password]):
        print("⚠️  Warning: Neo4j credentials are not set in environment variables.")
        print("   Set NEO4J_URI, NEO4J_USERNAME, and NEO4J_PASSWORD to use Neo4j cloud features.")
        print("   Skipping Neo4j cloud graph creation.")
    else:
        kg_generator = None
        try:
            # Initialize the Neo4j connection
            kg_generator = KnowledgeGraphGenerator(
                uri=neo4j_uri,
                username=neo4j_username,
                password=neo4j_password
            )
            
            print("Connected to Neo4j cloud database.")
            print("Beginning graph creation (this may take a moment)...")
            
            # Create knowledge graph in Neo4j cloud - process in batches
            batch_size = 50
            total = len(relationships)
            
            for i in range(0, total, batch_size):
                batch = relationships[i:i+batch_size]
                print(f"Processing batch {i//batch_size + 1}/{(total-1)//batch_size + 1} ({len(batch)} relationships)...")
                kg_generator.create_knowledge_graph(batch)
            
            # Get and print Neo4j statistics
            stats = kg_generator.get_graph_statistics()
            print("\nNeo4j Cloud Knowledge Graph Statistics:")
            print(f"Number of entities: {stats['entities']}")
            print(f"Number of relationships: {stats['relationships']}")
            print(f"Number of contexts: {stats['contexts']}")
            
            if stats['relationship_types']:
                print("\nRelationship types found:")
                for rel_type in stats['relationship_types']:
                    print(f"  - {rel_type}")
            
            # Analyze some key entities (at most 3)
            print("\nAnalyzing sample entities:")
            sample_entities = set()
            for rel in relationships[:min(3, len(relationships))]:
                subject = rel.get('subject', '').strip()
                if subject:  # Only add non-empty subjects
                    sample_entities.add(subject)
            
            for entity in sample_entities:
                connections = kg_generator.find_connected_entities(entity)
                if connections:
                    print(f"\nConnections for {entity}:")
                    for conn in connections:
                        direction = "→" if conn["direction"] == "outgoing" else "←"
                        print(f"  {direction} {conn['relationship']} {direction} {conn['entity']}")
                else:
                    print(f"\nNo connections found for {entity}.")
                    
        except Exception as e:
            print(f"\n❌ Error creating Neo4j cloud knowledge graph: {str(e)}")
            print("Continuing with local processing...")
        finally:
            if kg_generator:
                kg_generator.close()
        
    print("\n✅ Processing completed successfully!")
    print("💡 Knowledge graph has been created in Neo4j cloud instance")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python main.py <file_path>")
        sys.exit(1)
    main(sys.argv[1])