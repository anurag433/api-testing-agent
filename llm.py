import os

from dotenv import load_dotenv
from groq import Groq

load_dotenv()

class LLMService:

    def __init__(self):

        self.api_key = os.getenv("GROQ_API_KEY")
        self.model = os.getenv("GROQ_MODEL")

        if not self.api_key:
            raise ValueError("Groq API key is missing.")

        if not self.model:
            raise ValueError("Groq model is missing.")

        self.client = Groq(
            api_key=self.api_key
        )

    def generate(self, prompt, system_instruction=None, response_schema=None):

        if not prompt.strip():
            raise ValueError("Prompt cannot be empty.")

        if system_instruction:
            message_sys={
                "role": "system",
                "content": system_instruction
            }

        message_user={
            "role": "user",
            "content": prompt
        }

        messages = [message_sys, message_user]

        request = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
            "max_completion_tokens": 8192
        }
        if response_schema is not None:

            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "structured_response",
                    "strict": True,
                    "schema": response_schema
                }
            }

        response = self.client.chat.completions.create(**request)

        choice = response.choices[0]

        if choice.finish_reason != "stop":
            raise RuntimeError(
                f"Incomplete response: {choice.finish_reason}"
            )
        
        text = choice.message.content

        if not text or not text.strip():
            raise RuntimeError("LLM returned no text.")

        usage = response.usage

        return {
            "text": text,
            "model": self.model,
            "input_tokens": (
                usage.prompt_tokens if usage else None
            ),
            "output_tokens": (
                usage.completion_tokens if usage else None
            ),
            "total_tokens": (
                usage.total_tokens if usage else None
            )
        }