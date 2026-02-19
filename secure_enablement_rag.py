import os
# Suppress USER_AGENT environment variable not set, consider setting it to identify your requests.
os.environ["USER_AGENT"] = "MySecureGatewayApp/1.0"
import re
from dotenv import load_dotenv

# Document Loading & Splitting
from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Vector Store & Local Embeddings
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings

# LCEL Orchestration
from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnableLambda
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate


load_dotenv()
host_ip = os.getenv("LLM_STUDIO_IP", "localhost")
base_url = f"http://{host_ip}:1234/v1"

# Initialize local LLM (LM Studio)
local_llm = ChatOpenAI(
    base_url=base_url,
    api_key="not-needed", 
    temperature=0
)

# PII Privacy Gateway
def pii_privacy_filter(text: str) -> str:
    """
    masking engine (place holder for gollog integration)
    """
    # Pattern explanation:
    # (?i) : Case-insensitive
    # (api[_-]key|secret|password|ssn) : Look for these keywords
    # [\s=:]+ : Match any combination of spaces, equals signs, or colons
    # ([^\s,]+) : Capture everything until the next space or comma (the secret)
    pattern = r'(?i)(api[_-]key|secret|password|ssn)[\s=:]+([^\s,]+)'
    
    # Replace the secret with the mask
    masked_text = re.sub(pattern, r'\1=MASKED_BY_GATEWAY', text)
    return masked_text

# Document Ingestion
print("Ingesting technical documentation...")
loader = WebBaseLoader("https://docs.wandb.ai/guides/artifacts/construct-an-artifact")
docs = loader.load()

# Using local embeddings ensures documentation fragments never leave the network
text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200)
splits = text_splitter.split_documents(docs)

print("Initializing local embedding model (sentence-transformers)...")
embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
vectorstore = FAISS.from_documents(splits, embeddings)
retriever = vectorstore.as_retriever()

# Prompt construction for the RAG chain
template = """
You are a Senior AI Solutions Engineer. Use the following context to answer 
the technical onboarding question. Provide executable Python code snippets.

Context:
{context}

Question: {question}

Helpful Technical Answer:"""

prompt = ChatPromptTemplate.from_template(template)

# Build the Secure Chain (LCEL)

# Verify that the question is scrubbed before it reaches the retriever and LLM
def debug_print_question(input_data):
    # This captures the question after the filter has run
    masked_q = pii_privacy_filter(input_data)
    print(f"\n[DEBUG] Outbound Question to API: {masked_q}")
    return masked_q

# Ensure the LLM's response is also scrubbed of PII echoes before returning to the user
def secure_output_parser(text: str) -> str:
    """Ensures the LLM's response is also scrubbed of PII echoes."""
    return pii_privacy_filter(text)

chain = (
    {
        "context": lambda x: retriever.invoke(pii_privacy_filter(x)),
        "question": RunnableLambda(debug_print_question)
    }
    | prompt
    | local_llm
    | StrOutputParser()
    | RunnableLambda(secure_output_parser)
)

if __name__ == "__main__":
    print(f"\nConnected to secure inference node at: {base_url}")
    
    # Example query containing a simulated sensitive API key to test the Gateway
    test_query = "Give me a Python code snippet to log a dataset as an artifact in W&B. My API_KEY=12345-SECRET"
    
    print(f"\nUser Query: {test_query}")
    print("Processing through Secure Gateway...")
    
    response = chain.invoke(test_query)
    
    print("\n** Response **")
    print(response)