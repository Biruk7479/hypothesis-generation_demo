import google.generativeai as genai
import os
import time

def initialize_gemini_llm():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY environment variable not found. Skipping Gemini.")
        return None

    try:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-2.5-pro')
        print("Google Gemini LLM initialized successfully with gemini-2.5-pro.")

        def call_gemini(prompt, max_length=2048): # Gemini uses max_output_tokens, not max_length
            """
            Calls the Gemini model with retry logic.
            """
            retries = 5
            for attempt in range(retries):
                try:
                    # Note: Gemini uses 'max_output_tokens'. We'll use a high value since we are not setting it.
                    response = model.generate_content(prompt)
                    return response.text.strip()
                except Exception as e:
                    if "429" in str(e) and attempt < retries - 1:
                        # Exponential backoff for rate limiting
                        wait_time = 2 ** attempt + 1  # 2, 3, 5, 9 seconds
                        print(f"Gemini rate limit exceeded. Retrying in {wait_time} seconds...")
                        time.sleep(wait_time)
                    elif attempt < retries - 1:
                        print(f"Gemini API call failed: {e}. Retrying in 5 seconds...")
                        time.sleep(5)
                    else:
                        return f"Error calling Gemini after {retries} attempts: {str(e)}"
        
        return call_gemini
    except Exception as e:
        print(f"Error initializing Gemini: {e}")
        return None
