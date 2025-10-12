import sys
import json
import os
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
        for sentence in sentences:
            f.write(sentence.strip() + '\n')
    print(f"Saved {len(sentences)} sentences to {output_path}")

def extract_relationships(sentences, llm_call):
    relationships = []
    for sentence in tqdm(sentences, desc="Extracting relationships"):
        prompt = f"""Extract the biological relationship from this sentence. 
        Return a JSON object with these fields:
        - subject: The entity performing the action
        - predicate: The relationship/action
        - object: The entity receiving the action
        - context: Biological context or condition
        - mechanism: Mechanism of action (if present)
        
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
    print(f"Starting processing for file: {file_path}")
    print("Initializing LLM...")
    llm_call = initialize_gemini_llm()
    if not llm_call:
        print("Gemini not available, falling back to local LLM...")
        llm_call = initialize_llm(hf_token=None)

    if llm_call is None:
        print("Failed to initialize any LLM. Exiting.")
        return

    # Load and process the file to text
    print("Converting file to text...")
    text = convert_to_text(file_path)
    if "Error" in text or "Unsupported" in text:
        print(text)
        return

    # Split text into chunks and extract gene-related knowledge elements
    chunks = improved_paragraph_split(text)
    grke_sentences = []
    for i, chunk in tqdm(enumerate(chunks), total=len(chunks), desc="Processing chunks"):
        grkes = extract_gene_related_knowledge_elements(chunk, llm_call, i, len(chunks))
        grke_sentences.extend(grkes)

    # Save extracted gene-related knowledge elements
    sentences_file = Path('data/sentences.txt')
    save_sentences(grke_sentences, sentences_file)
    
    # Load existing gene-related knowledge elements from sentences.txt
    sentences_file = Path('data/sentences.txt')
    if sentences_file.exists():
        with open(sentences_file, 'r', encoding='utf-8') as f:
            grke_sentences = [line.strip() for line in f if line.strip()]
        print(f"Loaded {len(grke_sentences)} gene-related knowledge elements from {sentences_file}")
    else:
        print(f"No sentences file found at {sentences_file}")
        return
    
    # Extract relationships using the advanced RelationshipExtractor
    print("\nExtracting relationships from gene-related knowledge elements...")
    extractor = RelationshipExtractor(llm_call=llm_call)
    relationships = []
    
    for i, sentence in enumerate(grke_sentences, 1):
        print(f"Processing sentence {i}/{len(grke_sentences)}: {sentence[:50]}...")
        sentence_relationships = extractor.extract_relationships(sentence)
        relationships.extend(sentence_relationships)
    
    # Save extracted relationships
    output_dir = Path(file_path).parent / "output"
    output_dir.mkdir(exist_ok=True)
    
    relationships_file = output_dir / "relationships.json"
    with open(relationships_file, "w") as f:
        json.dump(relationships, f, indent=2)
    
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
    kg_generator = KnowledgeGraphGenerator(
        uri=os.getenv("NEO4J_URI"),
        username=os.getenv("NEO4J_USERNAME"),
        password=os.getenv("NEO4J_PASSWORD")
    )
    
    try:
        # Create knowledge graph in Neo4j cloud
        kg_generator.create_knowledge_graph(relationships)
        
        # Get and print Neo4j statistics
        stats = kg_generator.get_graph_statistics()
        print("\nNeo4j Cloud Knowledge Graph Statistics:")
        print(f"Number of entities: {stats['entities']}")
        print(f"Number of relationships: {stats['relationships']}")
        print(f"Number of contexts: {stats['contexts']}")
        print("\nRelationship types found:")
        for rel_type in stats['relationship_types']:
            print(f"  - {rel_type}")
        
        # Analyze some key entities
        print("\nAnalyzing sample entities:")
        sample_entities = set()
        for rel in relationships[:3]:
            sample_entities.add(rel['subject'])
        
        for entity in sample_entities:
            connections = kg_generator.find_connected_entities(entity)
            print(f"\nConnections for {entity}:")
            for conn in connections:
                direction = "→" if conn["direction"] == "outgoing" else "←"
                print(f"  {direction} {conn['relationship']} {direction} {conn['entity']}")
                
    finally:
        kg_generator.close()
        
    print("\n✅ Processing completed successfully!")
    print("💡 Knowledge graph has been created in Neo4j cloud instance")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python main.py <file_path>")
        sys.exit(1)
    main(sys.argv[1])