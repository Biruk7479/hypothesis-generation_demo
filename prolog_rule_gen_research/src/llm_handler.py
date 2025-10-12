import ollama
import time
import requests
import json

def initialize_llm(hf_token=None):
    def try_llama():
        try:
            # Verify Ollama is running and Llama2 is available
            models = ollama.list().get('models', [])
            if not models:
                print("No Ollama models found.")
                return None
            # Check if llama2:7b is available (model.model contains the model name)
            if any('llama2' in str(model.model) for model in models):
                print("Ollama initialized with model llama2:7b.")
                return "llama2:7b"
            print("Llama2 model not found in Ollama.")
            print(f"Available models: {[str(model.model) for model in models]}")
            return None
        except Exception as e:
            print(f"Error checking for Llama2: {e}")
            return None

    # Previous Phi fallback code (commented out)
    # def try_phi():
    #     try:
    #         # Test if Phi is available
    #         response = requests.post(
    #             'http://localhost:11434/api/generate',
    #             json={
    #                 'model': 'phi',
    #                 'prompt': 'test',
    #                 'stream': False
    #             }
    #         )
    #         if response.status_code == 200:
    #             print("Phi model initialized as fallback.")
    #             return "phi"
    #         return None
    #     except Exception as e:
    #         print(f"Phi not available: {e}")
    #         return None

    # Use Llama2:7b as primary model (no fallback)
    active_model = try_llama()
    
    if not active_model:
        print("Llama2:7b model not available. Please ensure Llama2:7b is running via Ollama.")
        return None

    def call_llm(prompt, max_length=300):
        """
        Calls the LLM model with fallback support.
        Args:
            prompt (str): The input prompt for the model.
            max_length (int): Maximum number of tokens to generate.
        Returns:
            str: The generated response or an error message.
        """
        retries = 3
        for attempt in range(retries):
            try:
                response = ollama.generate(model=active_model, prompt=prompt, options={"num_predict": max_length})
                return response['response'].strip()
            except Exception as e:
                if attempt < retries - 1:
                    print(f"Ollama API call failed: {e}. Retrying in 5 seconds...")
                    time.sleep(5)
                else:
                    return f"Error calling Ollama after {retries} attempts: {str(e)}"

    return call_llm