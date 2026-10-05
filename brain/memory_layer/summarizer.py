# brain/memory/summarizer.py

class Summarizer:
    def __init__(self, llama3_client):
        """
        llama3_client: a wrapper you already have that exposes
        llama3.generate(prompt) or similar.
        """
        self.llama3 = llama3_client

    def summarize_for_memory(self, text: str) -> str:
        prompt = f"""
        Summarize the following interaction into one short,
        memory-worthy sentence. Focus on facts about the user,
        their preferences, goals, or important events.

        Interaction:
        {text}

        Summary:
        """

        return self.llama3.generate(prompt).strip()

    def compress_fact(self, text: str) -> str:
        prompt = f"""
        Rewrite the following memory into a concise,
        stable factual statement:

        {text}

        Fact:
        """

        return self.llama3.generate(prompt).strip()
