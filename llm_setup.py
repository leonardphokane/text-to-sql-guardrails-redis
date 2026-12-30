import os
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model

load_dotenv(override=True)

api_key = os.getenv("GOOGLE_API_KEY", "").strip()
if not api_key:
    raise ValueError("GOOGLE_API_KEY is missing. Add it to your .env file.")

llm = init_chat_model(
    "gemini-3.5-flash-lite",
    model_provider="google_genai",
)

if __name__ == "__main__":
    reply = llm.invoke("Reply with 'Gemini is ready for Text-to-SQL!' only.")
    print(reply.content)