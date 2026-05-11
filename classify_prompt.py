import re

# Pre-compiled Regex Patterns for performance
# We prioritize reasoning patterns to ensure complexity is captured
REASONING_PATTERNS = [
    r"[\+\-\*\/\%\=\^]{2,}",                                 # Math operators
    r"\b(calculate|solve|compute|derive|evaluate|sum|product|integral|algorithm|debug)\b",
    r"\b(what|write|remember|tool|why|how|explain|analyze|compare|contrast|distinguish|difference between|reason)\b",
    r"\b(if|then|else|otherwise|loop|function|code|python|script|implement)\b",
    r"\b(step by step|process|method|procedure|how to)\b",
    r"(\?){2,}"                                              # Multiple question marks
]

DIRECT_PATTERNS = [
    r"\b(what is|who is|where is|when is|translate|define|list|name|is the capital)\b",
    r"^[a-zA-Z0-9\s]+$"                                      # Simple single-line strings
]

# Compile the regex patterns into a single pattern for efficiency
REASONING_RE = re.compile("|".join(REASONING_PATTERNS), re.IGNORECASE)
DIRECT_RE = re.compile("|".join(DIRECT_PATTERNS), re.IGNORECASE)

def route_prompt(prompt: str) -> str:
    """
    Determines if a prompt should be routed to a reasoning model or a direct retrieval model.
    
    Args:
        prompt (str): The input text to evaluate.
        
    Returns:
        str: 'REASONING' or 'DIRECT'
    """
    if not prompt:
        return "DIRECT"

    # Clean the input
    clean_prompt = prompt.strip().lower()

    # 1. Check for Reasoning indicators first.
    # If it contains any complexity, we MUST use reasoning to avoid errors.
    if REASONING_RE.search(clean_prompt):
        return "REASONING"

    # 2. Check for Direct lookup indicators.
    if DIRECT_RE.search(clean_prompt):
        return "DIRECT"

    # 3. Fallback: Default to REASONING.
    # In LLM orchestration, it is safer to use more compute (REASONING) 
    # than to fail a complex prompt by using a simpler model (DIRECT).
    return "REASONING"



def main():
    # Test Suite
    test_cases = [
        "What is the capital of France?",
        "Who wrote Romeo and Juliet?",
        "Translate 'Hello' to Spanish.",
        "Calculate 55 * 12 + 10",
        "How do I solve a quadratic equation?",
        "Why is the sky blue?",
        "Compare the economic policies of the US and China.",
        "Write a Python script to calculate Fibonacci numbers.",
        "If it is raining, then the ground is much wetter.",
        "The quick brown fox jumps over the lazy dog.", # Ambiguous case
    ]

    print(f"{'PROMPT':<50} | {'ROUTE':<10}")
    print("-" * 65)

    for prompt in test_cases:
        route = route_prompt(prompt)
        print(f"{prompt:<50} | {route:<10}")

if __name__ == "__main__":
    main()
