import chromadb
from chromadb.utils import embedding_functions

class LongTermMemory:
    def __init__(self, storage_path="./memory_db"):
        self.client = chromadb.PersistentClient(path=storage_path)
        
        self.embedding_fn = embedding_functions.DefaultEmbeddingFunction()
        
        self.collection = self.client.get_or_create_collection(
            name="user_memory", 
            embedding_function=self.embedding_fn
        )

    def remember(self, fact: str):
        unique_id = str(hash(fact)) 
        self.collection.add(
            documents=[fact],
            ids=[unique_id]
        )
        print(f"🧠 Memory Saved: {fact}")

    def recall(self, query: str, n_results: int = 2):
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results
        )
        # Flatten the results from the list format to a simple string
        if results['documents'][0]:
            return " ".join(results['documents'][0])
        return ""