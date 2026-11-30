import os
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
import time
load_dotenv()


def get_llm():
    # return ChatGroq(
    #     model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
    #     temperature=0,
    #     max_tokens=800,
    # )
    
    return ChatOpenAI(
        model_name="gpt-4o-mini",
        temperature=0,
        max_tokens=500,
        openai_api_key=os.getenv("OPENROUTER_API_KEY"),
        openai_api_base=os.getenv("OPENROUTER_API_BASE"),
    )

if __name__ == "__main__":
    start = time.perf_counter()

    llm = get_llm()
    
    print(llm.invoke("hi"))
    print("Time:", time.perf_counter() - start)