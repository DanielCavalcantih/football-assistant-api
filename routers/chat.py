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
    logger.info(f"Mensagem recebida: {data.message}")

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
            {"role": "system", "content": "Você é especialista em futebol"}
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

