import asyncio
import os
from dotenv import load_dotenv
from google import genai
from src.core.ai_engine import create_credentials

load_dotenv("/home/agruzdov/.envs/.env")

def list_models():
    creds = create_credentials()
    project_id = os.getenv("VERTEX_PROJECT_ID")
    
    # Try us-central1
    print(f"Checking models in us-central1 for project {project_id}...")
    try:
        client = genai.Client(vertexai=True, project=project_id, location='us-central1', credentials=creds)
        # paging
        for m in client.models.list(config={"page_size": 100}):
            if "gemini" in m.name:
                print(f" - {m.name}")
    except Exception as e:
        print(f"Error in us-central1: {e}")

    # Try global
    print(f"\nChecking models in global for project {project_id}...")
    try:
        client = genai.Client(vertexai=True, project=project_id, location='global', credentials=creds)
        for m in client.models.list(config={"page_size": 100}):
            if "gemini" in m.name:
                print(f" - {m.name}")
    except Exception as e:
        print(f"Error in global: {e}")

if __name__ == "__main__":
    list_models()

