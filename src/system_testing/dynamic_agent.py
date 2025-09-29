# Filename: dynamic_agent.py
# Description: A robust, file-I/O based agent for generating test scripts.

import os
import json
from dotenv import load_dotenv

from langchain.agents import AgentExecutor, create_openai_tools_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI

from src.agent_tools.website_analyzer import run_analysis_tool
from src.agent_tools.formal_testcase_gen import generate_test_cases_and_save
from src.agent_tools.test_script_gen import generate_and_critique_functions
from src.agent_tools.script_assembler import assemble_script_from_file

load_dotenv()

# --- Agent Tools using State File Pattern ---

@tool
def analyze_website_and_create_state_file(url: str) -> str:
    """Analyzes a website and creates the initial state file, returning the file path."""
    print(f"\n[Tool Call] > Analyzing website: {url}")
    analysis_results = run_analysis_tool(url)
    if analysis_results['status'] != 'success':
        return f"Error: {analysis_results['message']}"
    
    # Create a new state file to pass between tools
    state_file_path = os.path.join(os.path.dirname(analysis_results['screenshot_path']), 'agent_state.json')
    with open(state_file_path, 'w', encoding='utf-8') as f:
        json.dump(analysis_results, f, indent=2)

    return state_file_path

@tool
def create_formal_test_cases(state_file_path: str) -> str:
    """Reads the state file, generates test cases, and updates the state file."""
    print(f"\n[Tool Call] > Generating formal test cases...")
    return generate_test_cases_and_save(state_file_path)

@tool
def generate_all_functions(state_file_path: str) -> str:
    """Reads the state file, runs the generation/critique loop, and updates the state file."""
    print(f"\n[Tool Call] > Starting function generation loop...")
    return generate_and_critique_functions(state_file_path)

@tool
def assemble_final_script(state_file_path: str, url: str) -> str:
    """Reads the state file and assembles the final script, returning the script as a string."""
    print(f"\n[Tool Call] > Assembling final script...")
    return assemble_script_from_file(state_file_path, url)


def main():
    tools = [analyze_website_and_create_state_file, create_formal_test_cases, generate_all_functions, assemble_final_script]
    llm = ChatOpenAI(model="gpt-4o", temperature=0.1)

    prompt = ChatPromptTemplate.from_messages([
        ("system", """
        You are an expert QA automation agent. Your mission is to generate a complete, runnable Pytest script for a given URL.
        Your only job is to call the tools in a sequence. You will be given a single file path after the first step, and you must pass that same file path to every subsequent tool.

        You MUST call the tools in this exact order:
        1.  `analyze_website_and_create_state_file`: Call with the user-provided URL. This will return a `state_file_path`.
        2.  `create_formal_test_cases`: Call with the `state_file_path` from the previous step.
        3.  `generate_all_functions`: Call with the `state_file_path` from the previous step.
        4.  `assemble_final_script`: Call with the `state_file_path` from the previous step and the original URL.
        5.  Your final answer is the Python code returned by the last tool. You must present it inside a ```python code block.
        """),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "Please generate a test script for the URL: {url}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])

    agent = create_openai_tools_agent(llm, tools, prompt)
    agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)

    print("\n--- Starting Dynamic Agent Execution (v3) ---")
    url = input("Please enter the URL to test: ")
    if not url.startswith("http"):
        url = "https://" + url

    result = agent_executor.invoke({"url": url, "chat_history": []})

    print("\n--- Agent Execution Finished ---")
    final_script = result['output']
    
    try:
        script_code = final_script.split("```python")[1].split("```")[0].strip()
        output_dir = "generated_tests"
        os.makedirs(output_dir, exist_ok=True)
        safe_filename = url.replace("https://", "").replace("http://", "").replace("/", "_") + "_agent_v3.py"
        script_path = os.path.join(output_dir, f"test_{safe_filename}")
        
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(script_code)
        
        print(f"\n✅ Successfully extracted and saved test script to: {script_path}")
    except (IndexError, AttributeError):
        print("\n❌ Agent did not return a valid script. Final output was:")
        print(final_script)

if __name__ == "__main__":
    if os.getenv("OPENAI_API_KEY") is None:
        print("ERROR: OPENAI_API_KEY is not set. Please set it in a .env file.")
    else:
        main()