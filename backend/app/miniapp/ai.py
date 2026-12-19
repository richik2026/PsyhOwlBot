"""OpenAI calls only on the server. No keys or raw model errors sent to clients."""
import os
import aiohttp
from fastapi import HTTPException

INSTRUCTIONS = (
    "Ты Совёнок Криш, тёплый русскоязычный ИИ-компаньон. Общайся на ты, "
    "слушай, не осуждай и не ставь диагнозы. Не выдавай себя за человека, "
    "психолога или врача, не обещай конфиденциальность или исцеление. "
    "Не поощряй зависимость от тебя. При опасности для жизни или здоровья "
    "поддержи обращение за срочной местной помощью или к доверенному человеку."
)

async def ask_ai(prompt, instructions=INSTRUCTIONS):
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        raise HTTPException(503, "ИИ пока недоступен")
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=35)) as client:
            async with client.post("https://api.openai.com/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json={"model": os.getenv("OPENAI_TEXT_MODEL", "gpt-4o-mini"),
                      "messages": [{"role": "system", "content": instructions},
                                   {"role": "user", "content": prompt}],
                      "max_completion_tokens": 550,
                      "store": False}) as response:
                if response.status != 200:
                    raise HTTPException(503, "ИИ временно недоступен")
                data = await response.json()
                answer = data["choices"][0]["message"]["content"]
                if not answer or not isinstance(answer, str):
                    raise ValueError("Empty")
                return answer.strip()
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, IndexError):
        raise HTTPException(503, "ИИ временно недоступен") from None
