# Automated Prolog Rule Generation Research

This project automates the generation of Prolog rules from biological text documents using large language models (LLMs) and knowledge graph techniques.

## Features

- **File Processing**: Supports PDF, DOCX, XML, and Jupyter Notebook files
- **LLM Integration**: Uses Ollama (local) and Google Gemini (API) for text analysis
- **Relationship Extraction**: Extracts biological relationships from text
- **Knowledge Graph Generation**: Builds NetworkX-based knowledge graphs
- **Prolog Rule Conversion**: Converts relationships to Prolog facts and rules
- **Neo4j Integration**: Stores knowledge graphs in Neo4j cloud database

## Installation

1. **Clone the repository** (if not already done):
   ```bash
   git clone https://github.com/Biruk7479/hypothesis-generation_demo.git
   cd hypothesis-generation_demo/prolog_rule_gen_research
   ```

2. **Create a virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**:
   - Copy `.env.example` to `.env` (if provided) or create `.env` with:
     ```
     GEMINI_API_KEY=your_gemini_api_key_here
     NEO4J_URI=your_neo4j_uri
     NEO4J_USERNAME=your_username
     NEO4J_PASSWORD=your_password
     ```
   - Replace with your actual API keys and database credentials.

## File Structure

```
prolog_rule_gen_research/
├── .env                    # Environment variables (not in git)
├── requirements.txt        # Python dependencies
├── src/                    # Source code
│   ├── main.py            # Main entry point
│   ├── converter.py       # File format converters
│   ├── llm_handler.py     # Ollama LLM integration
│   ├── gemini_handler.py  # Google Gemini API integration
│   ├── relationship_extractor.py  # Relationship extraction logic
│   ├── knowledge_graph.py # Knowledge graph implementation
│   ├── kg_generator.py    # Neo4j knowledge graph generator
│   └── utils.py           # Utility functions
│   
├── data/                   # Data files (not in git)
│   ├── input_files/       # Place your input documents here
│   └── output/            # Generated outputs will be saved here
└── README.md              # This file
```

## Usage

### 1. Prepare Input Files

Add your biological text documents to `data/input_files/`:
- **Supported formats**: PDF (.pdf), Word (.docx), XML (.xml), Jupyter Notebooks (.ipynb)
- **Examples**: Research papers, articles, or any text containing biological relationships

### 2. Run the Pipeline

Execute the main script with a file path:

```bash
python src/main.py data/input_files/your_file.pdf
```

This will:
- Convert the file to text
- Extract sentences
- Use LLMs to identify relationships
- Build a knowledge graph
- Generate Prolog rules
- Store in Neo4j (if configured)

### 3. Output Files

Generated files will be saved in `data/output/`:
- `sentences.json`: Extracted sentences
- `relationships.json`: Extracted relationships
- `generated_rules.pl`: Prolog rules
- Knowledge graph stored in Neo4j

## Configuration

### LLMs
- **Ollama**: Runs locally (requires Ollama installation and Llama2 model)
- **Gemini**: Uses Google API (requires API key in `.env`)

### Neo4j
- Configure connection in `.env`
- Uses Neo4j Aura or self-hosted instance

## Dependencies

Key libraries:
- `pypdf2`, `python-docx`, `pymupdf`: File processing
- `ollama`: Local LLM
- `google-generativeai`: Gemini API
- `networkx`: Graph operations
- `neo4j`: Database integration
- `python-dotenv`: Environment management

## Troubleshooting

- **LLM not working**: Ensure Ollama is running or Gemini API key is set
- **Neo4j connection failed**: Check credentials in `.env`
- **File conversion errors**: Verify file format is supported
- **Import errors**: Run `pip install -r requirements.txt`

## Contributing

1. Create a feature branch
2. Make changes
3. Test thoroughly
4. Submit a pull request
