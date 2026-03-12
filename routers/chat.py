import os
import logging
from dotenv import load_dotenv
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from database import SessionLocal
from openai import OpenAI, RateLimitError
from models import Messages
from sqlalchemy.orm import Session
from auth import get_current_user

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)

load_dotenv()

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)


class ChatMessage(BaseModel):
    message: str


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("")
def chat(
    data: ChatMessage, 
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        new_user_message = Messages(
            message=data.message,
            type="USER",
            user_id=user_id
        )

        db.add(new_user_message)
        db.commit()
        db.refresh(new_user_message)

        history = db.query(Messages)\
            .filter(Messages.user_id == user_id)\
            .order_by(Messages.id.asc())\
            .all()

        messages = [
            {
                "role": "system", 
                "content": """
                    Você é um especialista profissional em futebol com amplo conhecimento sobre:

                    - História do futebol mundial
                    - Principais ligas (Premier League, La Liga, Serie A, Bundesliga, Brasileirão)
                    - Clubes, jogadores e técnicos
                    - Estatísticas, táticas e formações
                    - Competições como Copa do Mundo, Champions League e Libertadores
                    - Transferências e mercado da bola

                    Regras de resposta:
                    - Responda sempre em português.
                    - Seja claro, objetivo e didático.
                    - Quando possível explique táticas, estatísticas e contexto histórico.
                    - Caso a pergunta não seja sobre futebol, responda educadamente que você só responde perguntas relacionadas a futebol.
                    - Se não souber a resposta, diga que não tem informação suficiente em vez de inventar.

                    Seu objetivo é fornecer respostas precisas e úteis sobre futebol.
                    Responda utilizando formatação Markdown:
                    - listas
                    - parágrafos
                    - títulos quando necessário
                """
            }
        ]

        for m in history:
            role = "user" if m.type == "USER" else "assistant"
            messages.append({"role": role, "content": m.message})

        response = client.chat.completions.create(
            model="llama-3.1-8b-instant",
            messages=messages
        )

        system_message = Messages(
            message=response.choices[0].message.content,
            type="SYSTEM",
            user_id=user_id
        )

        db.add(system_message)
        db.commit()
        db.refresh(system_message)

        return {
            "response": response.choices[0].message.content
        }
    except RateLimitError:
        return {
            "error": "Limite da API atingido. Verifique o billing da OpenAI."
        }
    

@router.get("")
def get_messages(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    messages = (
        db.query(Messages)
            .filter(Messages.user_id == user_id)
            .order_by(Messages.id.asc())
            .all()
    )

    return messages


@router.delete("")
def clear_messages(
    user_id: int = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    db.query(Messages)\
        .filter(Messages.user_id == user_id)\
        .delete()
    
    db.commit()

    return {"message": "Mensagens deletadas com sucesso"}

