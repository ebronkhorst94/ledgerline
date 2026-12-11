from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from ledgerline.api.deps import get_conversation_store
from ledgerline.conversations.schema import Conversation, ConversationSummary
from ledgerline.conversations.store import ConversationStore

router = APIRouter(prefix="/conversations")

Store = Annotated[ConversationStore, Depends(get_conversation_store)]


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    store: Store, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> list[ConversationSummary]:
    """Most recently active first."""
    return store.list(limit)


@router.get(
    "/{conversation_id}",
    response_model=Conversation,
    responses={404: {"description": "No conversation with this id"}},
)
def get_conversation(conversation_id: UUID, store: Store) -> Conversation:
    conversation = store.get(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail="conversation not found")
    return conversation
