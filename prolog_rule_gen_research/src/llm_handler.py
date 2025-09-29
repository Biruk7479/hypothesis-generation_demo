import ollama
import time

def initialize_llm(hf_token=None):
    """
    Initializes the Ollama client for Llama2:7B.
    Args:
        hf_token (str, optional): Hugging Face API token (not used, kept for compatibility).
    Returns:
        function: Function to call the Ollama model with a prompt.
    Note:
        Assumes Ollama is running locally or on a server accessible via localhost:11434.
        In Colab, you may need to tunnel a local Ollama server using ngrok or run this on a local machine.
    """
    model_name = "llama2:7b"

    try:
        # Verify Ollama is running and model is available
        ollama.list()  # This will raise an error if Ollama server is not accessible
        print(f"Ollama initialized with model {model_name}.")
    except Exception as e:
        print(f"Error initializing Ollama: {e}")
        print("Ensure Ollama is running and 'llama2:7b' is pulled. Run 'ollama pull llama2:7b' on your server.")
        return None

    def call_llm(prompt, max_length=300):
        """
        Calls the Ollama model with the given prompt.
        Args:
            prompt (str): The input prompt for the model.
            max_length (int): Maximum number of tokens to generate.
        Returns:
            str: The generated response or an error message.
        """
        retries = 3
        for attempt in range(retries):
            try:
                response = ollama.generate(model=model_name, prompt=prompt, options={"num_predict": max_length})
                return response['response'].strip()
            except Exception as e:
                if attempt < retries - 1:
                    print(f"Ollama API call failed: {e}. Retrying in 5 seconds...")
                    time.sleep(5)
                else:
                    return f"Error calling Ollama after {retries} attempts: {str(e)}"

    return call_llm