import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = os.getenv("GROQ_MODEL")

def ask(messages, temperature=1.5, **kwargs) -> str:
    r = client.chat.completions.create(
        model=MODEL, messages=messages, temperature=temperature, **kwargs
    )
    return r.choices[0].message.content