import sqlite3
import os
from datetime import datetime

DATABASE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "memory.db")

class MemoryManager:
    def __init__(self):
        self.db_path = DATABASE_FILE
        self.init_db()

    def init_db(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fact TEXT NOT NULL,
                    category TEXT DEFAULT 'personal',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"[Memory] Failed to initialize database: {e}")

    def add_memory(self, fact, category="personal"):
        fact = fact.strip()
        if not fact:
            return False
            
        # Avoid duplicate memories
        existing = self.get_all_memories()
        for _, f, c in existing:
            if f.lower() == fact.lower():
                return True # already exists
                
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO memories (fact, category) VALUES (?, ?)", 
                (fact, category)
            )
            conn.commit()
            conn.close()
            print(f"[Memory] Memorized: '{fact}'")
            return True
        except Exception as e:
            print(f"[Memory] Error adding memory: {e}")
            return False

    def get_all_memories(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT id, fact, category FROM memories ORDER BY created_at DESC")
            rows = cursor.fetchall()
            conn.close()
            return rows
        except Exception as e:
            print(f"[Memory] Error fetching memories: {e}")
            return []

    def get_memory_context(self):
        """Returns a formatted string of memories to insert into the system prompt."""
        memories = self.get_all_memories()
        if not memories:
            return ""
            
        facts_list = [f"- {fact}" for _, fact, _ in memories]
        return "\n".join(facts_list)

    def delete_memory(self, memory_id):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            conn.close()
            print(f"[Memory] Deleted memory ID: {memory_id}")
            return True
        except Exception as e:
            print(f"[Memory] Error deleting memory: {e}")
            return False

    def clear_all(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM memories")
            conn.commit()
            conn.close()
            print("[Memory] All memories cleared.")
            return True
        except Exception as e:
            print(f"[Memory] Error clearing memories: {e}")
            return False

memory_manager = MemoryManager()
