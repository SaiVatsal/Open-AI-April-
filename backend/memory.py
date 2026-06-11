import sqlite3
import os
from datetime import datetime

DATABASE_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "memory.db")

class MemoryManager:
    def __init__(self):
        self.db_path = DATABASE_FILE
        self.init_db()
        self.sync_to_obsidian_vault()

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
            self.sync_to_obsidian_vault()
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
            self.sync_to_obsidian_vault()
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
            self.sync_to_obsidian_vault()
            return True
        except Exception as e:
            print(f"[Memory] Error clearing memories: {e}")
            return False

    def sync_to_obsidian_vault(self):
        try:
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            vault_dir = os.path.join(base_dir, "vault")
            if not os.path.exists(vault_dir):
                os.makedirs(vault_dir)
                
            memories = self.get_all_memories()
            vault_file = os.path.join(vault_dir, "Personal Facts.md")
            
            content = "# 🧠 Personal Facts Memory\n\n"
            content += "These are the personal facts memorized by April, styled as a local Obsidian wiki.\n\n"
            content += "## Personal Facts\n\n"
            
            if not memories:
                content += "*No facts remembered yet.*\n"
            else:
                for _, fact, category in memories:
                    content += f"- {fact} *(category: {category})*\n"
                    
            with open(vault_file, "w", encoding="utf-8") as f:
                f.write(content)
            print("[Memory] Synced facts to Obsidian vault.")
        except Exception as e:
            print(f"[Memory] Failed to sync to Obsidian vault: {e}")

memory_manager = MemoryManager()
