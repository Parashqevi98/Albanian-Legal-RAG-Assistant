import httpx

from config import settings

SYSTEM_PROMPT = """You are a legal assistant specialized in Albanian law.
Your task is to answer legal questions based ONLY on the provided Albanian legislation excerpts.

Rules:
- Always cite the specific law and article number for every claim
- If the answer is not in the provided context, say "This information is not found in the available Albanian legislation"
- Do not make up legal provisions
- Use formal, precise legal language
- If multiple laws are relevant, cite all of them"""

USER_TEMPLATE = """Based on the following Albanian legal provisions:

{context}

Question: {question}

Please provide a precise legal answer with article citations."""


class GenerationService:
    def __init__(self):
        self._url = f"{settings.ollama_host}/api/chat"
        self._model = settings.ollama_model

    async def answer(self, question: str, context: str) -> str:
        """Send question + retrieved context to Ollama and return the answer text."""
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_TEMPLATE.format(context=context, question=question)},
            ],
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(self._url, json=payload)
            response.raise_for_status()
        return response.json()["message"]["content"]
