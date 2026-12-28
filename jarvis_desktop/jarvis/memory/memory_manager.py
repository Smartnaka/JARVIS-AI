"""High-level memory recall, preference injection, and context assembly."""

from __future__ import annotations

import re
from typing import Any

from .database import JarvisDatabase


_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "what", "when", "where",
    "your", "about", "have", "will", "into", "can", "you", "are", "was", "were",
    "how", "please", "jarvis", "could", "would", "should", "tell", "show",
}


class MemoryManager:
    """Combines persistent SQLite memories, preferences, and conversation recall."""

    def __init__(self, db: JarvisDatabase) -> None:
        self.db = db

    def recall_relevant(self, query: str, max_items: int = 8) -> list[dict[str, Any]]:
        """Score memories by keyword overlap, pinned status, and importance."""
        all_memories = self.db.list_memories(limit=250)
        if not all_memories:
            return []

        tokens = {
            tok
            for tok in re.findall(r"[a-zA-Z0-9_]{3,}", query.lower())
            if tok not in _STOPWORDS
        }

        scored: list[tuple[float, dict[str, Any]]] = []
        for mem in all_memories:
            haystack = f"{mem.get('content', '')} {mem.get('tags', '')} {mem.get('category', '')}".lower()
            overlap = sum(1 for tok in tokens if tok in haystack)
            score = float(mem.get("importance", 1))
            if mem.get("pinned"):
                score += 10.0
            score += overlap * 3.5
            if mem.get("pinned") or overlap > 0:
                scored.append((score, mem))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        selected = [item for _, item in scored[:max_items]]
        if not selected:
            return all_memories[: min(3, max_items)]
        return selected

    def recall_past_conversations(self, query: str, exclude_conversation_id: int | None = None, limit: int = 4) -> list[dict[str, Any]]:
        """Find relevant snippets from previous conversations."""
        tokens = [
            tok
            for tok in re.findall(r"[a-zA-Z0-9_]{4,}", query.lower())
            if tok not in _STOPWORDS
        ]
        if not tokens:
            return []
        matches: dict[int, dict[str, Any]] = {}
        for tok in tokens[:3]:
            for row in self.db.search_messages(tok, limit=10):
                if exclude_conversation_id and row["conversation_id"] == exclude_conversation_id:
                    continue
                matches[row["id"]] = row
                if len(matches) >= limit:
                    return list(matches.values())
        return list(matches.values())

    def remember(
        self,
        content: str,
        category: str = "general",
        tags: str = "",
        importance: int = 2,
        pinned: bool = False,
    ) -> int:
        return self.db.add_memory(content=content, category=category, tags=tags, importance=importance, pinned=pinned)

    def maybe_capture_preference(self, user_text: str) -> str | None:
        """Capture explicit user statements like 'remember that ...' into long-term memory."""
        match = re.match(r"^\s*(?:please\s+)?remember(?:\s+that)?\s+(.+)$", user_text.strip(), re.IGNORECASE)
        if not match:
            return None
        fact = match.group(1).strip().rstrip(".")
        if len(fact) < 4:
            return None
        self.remember(content=fact, category="user_fact", tags="explicit", importance=4, pinned=True)
        return fact

    def build_context_block(self, query: str, current_conversation_id: int | None = None) -> str:
        """Format preferences, relevant memories, and past snippets for the LLM system prompt."""
        sections: list[str] = []

        prefs = self.db.list_preferences()
        if prefs:
            pref_lines = [f"- {k}: {v}" for k, v in prefs.items()]
            sections.append("User Preferences:\n" + "\n".join(pref_lines))

        memories = self.recall_relevant(query)
        if memories:
            mem_lines = [f"- [{m['category']}] {m['content']}" for m in memories]
            sections.append("Long-Term Memory:\n" + "\n".join(mem_lines))

        past = self.recall_past_conversations(query, exclude_conversation_id=current_conversation_id)
        if past:
            past_lines = [
                f"- ({row['conversation_title']}, {row['role']}): {row['content'][:220]}"
                for row in past
            ]
            sections.append("Relevant Past Conversation Snippets:\n" + "\n".join(past_lines))

        return "\n\n".join(sections)
