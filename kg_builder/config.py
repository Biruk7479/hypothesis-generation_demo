"""
Configuration module for eQTL Knowledge Graph Pipeline
"""

import os
from pathlib import Path
from typing import Dict, Any
from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings
import logging

# Load environment variables
load_dotenv()

class Config(BaseSettings):
    """Main configuration class using Pydantic for validation"""
    
    # Project paths - All within kg_builder folder
    project_root: Path = Path(__file__).parent  # kg_builder folder itself
    data_dir: Path = project_root / "data"
    logs_dir: Path = project_root / "logs"
    output_dir: Path = project_root / "output"
    
    # Relationship-specific data directories
    eqtl_data_dir: Path = data_dir / "eqtl_association"
    tad_data_dir: Path = data_dir / "in_tad_region"
    
    # Neo4j configuration
    neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_username: str = os.getenv("NEO4J_USERNAME", "neo4j")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD", "password")
    
    # API configuration
    ensembl_api_base: str = "https://rest.ensembl.org"
    mygene_api_base: str = "https://mygene.info/v3"
    
    # Logging configuration
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    log_format: str = os.getenv("LOG_FORMAT", "%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    
    # Processing configuration
    batch_size: int = 1000
    max_retries: int = 3
    retry_delay: float = 1.0
    
    # Normalization configuration
    skip_gene_normalization: bool = False  # Set to True if genes are already Ensembl IDs
    skip_variant_normalization: bool = False  # Set to True if variants are already rsIDs
    
    @field_validator('project_root', 'data_dir', 'logs_dir', 'output_dir', 
                     'eqtl_data_dir', 'tad_data_dir', mode='before')
    @classmethod
    def ensure_path_exists(cls, v):
        """Ensure directories exist"""
        if isinstance(v, str):
            v = Path(v)
        v.mkdir(parents=True, exist_ok=True)
        return v
    
    class Config:
        env_file = ".env"
        case_sensitive = False

# Global configuration instance
config = Config()

def setup_logging() -> logging.Logger:
    """Setup logging configuration"""
    log_file = config.logs_dir / "pipeline.log"
    
    logging.basicConfig(
        level=getattr(logging, config.log_level.upper()),
        format=config.log_format,
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    
    return logging.getLogger(__name__)

# Initialize logger
logger = setup_logging()
