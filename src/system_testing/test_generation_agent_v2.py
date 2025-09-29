import os
import re
import sys
import ast
import time
import json
import argparse
import logging
from urllib.parse import urlparse
from typing import Optional


# LangChain imports (assumed from your environment)
from langchain_openai import ChatOpenAI
from langchain.agents import AgentExecutor, create_openai_tools_agent
from langchain.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.tools import tool


# Your tool functions (assumed available in your environment)
# from your_tools_module import analyze_website, create_formal_test_cases, create_test_script, critique_script
from src.agent_tools.website_analyzer import run_analysis_tool
from src.agent_tools.formal_testcase_gen import generate_test_cases
from src.agent_tools.test_script_gen import generate_test_script
from src.agent_tools.test_critique_tool import critique_test_script

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(message)s"
logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
logger = logging.getLogger("testgen-agent")


@tool
def analyze_website(url: str) -> str:
    """Analyzes a website URL to get a screenshot and a simplified JSON of its important elements. Returns a JSON string with paths to the screenshot and pruned DOM JSON."""
    print(f"\n[Tool Call] > Analyzing website: {url}")
    result = run_analysis_tool(url)
    print(f"[Tool Call] > Analysis complete. Result: {result}")
    return json.dumps(result)

@tool
def create_formal_test_cases(screenshot_path: str, pruned_dom_path: str) -> str:
    """Generates a JSON array of formal test cases from a screenshot and a pruned DOM file."""
    print(f"\n[Tool Call] > Generating formal test cases from {screenshot_path} and {pruned_dom_path}")
    result = generate_test_cases(screenshot_path, pruned_dom_path)
    print("[Tool Call] > Formal test cases generated.")
    return result

@tool
def create_test_script(formal_test_cases_json: str, url: str, feedback: str = "None") -> str:
    """Generates a runnable Python Playwright/Pytest script from a JSON string of formal test cases and the target URL. Can accept feedback for refinement."""
    print(f"\n[Tool Call] > Generating test script for {url}. Feedback: {feedback}")
    # The underlying tool function needs to be adapted to accept feedback.
    # For now, we'll just pass it into the LLM call within the tool.
    result = generate_test_script(formal_test_cases_json, url)
    print("[Tool Call] > Script generation complete.")
    return json.dumps(result)

@tool
def critique_script(formal_test_cases_json: str, generated_script: str) -> str:
    """Critiques a generated test script against the formal test cases and returns a JSON object with a boolean 'is_sufficient' and 'feedback'."""
    print("\n[Tool Call] > Critiquing generated script...")
    result = critique_test_script(formal_test_cases_json, generated_script)
    print(f"[Tool Call] > Critique complete. Result: {result}")
    return result


def normalize_url(raw: str) -> str:
    raw = raw.strip()
    if not raw:
        raise ValueError("URL cannot be empty.")
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc or parsed.path
    if not netloc:
        raise ValueError(f"Invalid URL: {raw}")
    return f"{scheme}://{netloc}"


def slugify_for_filename(url: str) -> str:
    # Strip scheme
    cleaned = re.sub(r"^https?://", "", url)
    # Replace non-filename-safe chars
    cleaned = re.sub(r"[^\w.-]+", "_", cleaned)
    return cleaned.strip("_")


def extract_code_block(text: str) -> Optional[str]:
    """
    Extract the first python code block; fallback to any fenced block.
    """
    # 1) Prefer ```python fenced block
    pattern_python = re.compile(r"```(?:python|py)\s+([\s\S]*?)```", re.IGNORECASE)
    m = pattern_python.search(text)
    if m:
        return m.group(1).strip()

    # 2) Any fenced code block
    pattern_any = re.compile(r"```\s*([\s\S]*?)```")
    m = pattern_any.search(text)
    if m:
        return m.group(1).strip()

    return None


def is_valid_python(code: str) -> bool:
    try:
        ast.parse(code)
        return True
    except SyntaxError:
        return False


def unique_path(base_path: str) -> str:
    if not os.path.exists(base_path):
        return base_path
    root, ext = os.path.splitext(base_path)
    i = 1
    while True:
        candidate = f"{root}_{i}{ext}"
        if not os.path.exists(candidate):
            return candidate
        i += 1


def build_prompt():
    """
    Stricter system prompt with explicit sequencing, schema, and final output format constraints.
    """
    return ChatPromptTemplate.from_messages([
        ("system", """
You are an expert QA automation agent. Your mission: generate a complete, runnable, high-quality Pytest script that validates critical flows for a given web URL.

Strict process you MUST follow in this exact order:
1) Analyze (MANDATORY first):
   - Call analyze_website with the provided URL. Extract key pages, nav structure, critical paths, forms, field names, and stable selectors. Consider authenticated and unauthenticated flows. Identify primary happy paths and at least one negative case per critical function.

2) Formalize:
   - Use the analysis output to call create_formal_test_cases. The result must define clear test objectives, preconditions, steps, assertions, and severity/priority labels. Include both positive and negative cases.

3) Generate & Refine Loop (max 2 attempts total):
   a) Generate:
      - Call create_test_script with the formal test cases and the URL. On the first attempt, pass feedback=None.
      - The script must be:
        - Valid Python 3, importable, and Pytest-compatible.
        - Deterministic: avoid brittle waits; use robust locators and timeouts.
        - Self-contained fixtures (e.g., base_url), parametrization where sensible, with clear markers.
        - No secrets hard-coded; rely on environment variables for credentials if needed.
        - Include comments on assumptions and environment variables.
   b) Critique:
      - Call critique_script with the formal test cases and the generated script.
      - The critique tool returns JSON with fields including `is_sufficient` and `feedback`.
   c) Evaluate:
      - If is_sufficient == true, proceed to Finalize.
      - If false, re-run create_test_script once, passing the critique `feedback` to address issues.
      - You have at most 2 total generate attempts.

4) Finalize:
   - Your final message to the user MUST contain:
     - A single fenced Python code block with ONLY the final script inside. No extra content inside the code fence.
     - One plain-text line before the code block that states: Path: generated_tests/test_<slug>.py
       where <slug> is derived from the domain, e.g., example_com.py
   - Do NOT include triple backticks inside the code string literal itself.
   - Do NOT include additional code blocks.

Additional constraints:
- Prefer robust selectors; avoid brittle text-only selectors if possible.
- Add retries/timeouts to reduce flakiness.
- Use pytest markers and meaningful test names.
- Add clear comments on how to run tests (pytest -q), any required environment variables, and optional markers.

You must use the tools to complete the steps. Do not skip steps. Do not produce the final script unless the critique step is completed or you've exhausted 2 attempts.
"""),
        MessagesPlaceholder(variable_name="chat_history"),
        ("human", "Please generate a test script for the URL: {url}"),
        MessagesPlaceholder(variable_name="agent_scratchpad"),
    ])


def main():
    """
    Main execution block to set up and run the test case generation agent.
    """
    parser = argparse.ArgumentParser(description="Generate Pytest system tests for a URL.")
    parser.add_argument("url", nargs="?", help="Target URL (e.g., https://example.com). If omitted, you'll be prompted.")
    args = parser.parse_args()

    print("--- Initializing Test Generation Agent ---")

    # 1) Define tools
    tools = [analyze_website, create_formal_test_cases, create_test_script, critique_script]

    # 2) LLM setup
    # Lower temperature for determinism; you can tune max_tokens if needed.
    llm = ChatOpenAI(model="gpt-4o", temperature=0.1)

    # 3) Prompt template with strong guardrails
    prompt = build_prompt()

    # 4) Create the agent and executor
    agent = create_openai_tools_agent(llm, tools, prompt)
    agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=True)  # set to True for deeper debug

    # 5) Get and normalize URL
    raw_url = args.url or input("Please enter the URL to test: ").strip()
    try:
        url = normalize_url(raw_url)
    except ValueError as e:
        logger.error(f"Invalid URL: {e}")
        sys.exit(2)

    # Optional: basic reachability hint (non-fatal)
    try:
        import requests
        resp = requests.head(url, timeout=8, allow_redirects=True)
        logger.info(f"Reachability check: {resp.status_code} {resp.reason}")
    except Exception as e:
        logger.warning(f"Non-fatal: Unable to perform HEAD request: {e}")

    # 6) Invoke the agent
    logger.info("--- Starting Agent Execution ---")
    start_ts = time.time()
    try:
        result = agent_executor.invoke({
            "url": url,
            "chat_history": []
        })
    except Exception as e:
        logger.exception("Agent execution failed.")
        sys.exit(1)
    finally:
        logger.info(f"--- Agent Execution Finished in {time.time() - start_ts:.1f}s ---")

    # 7) Extract final message
    final_output = result.get("output") or ""
    if not final_output.strip():
        logger.error("Agent returned an empty response.")
        sys.exit(1)

    print("\nFinal Agent Output (truncated preview):")
    print(final_output[:1000] + ("..." if len(final_output) > 1000 else ""))

    # 8) Extract suggested path (if present) and code
    # The agent is instructed to add a line: "Path: generated_tests/test_<slug>.py"
    suggested_path = None
    path_match = re.search(r"^Path:\s*(.+)$", final_output, flags=re.IGNORECASE | re.MULTILINE)
    if path_match:
        suggested_path = path_match.group(1).strip()

    script_code = extract_code_block(final_output)
    if not script_code:
        logger.error("Could not find a fenced code block in the agent's final output.")
        sys.exit(1)

    # 9) Validate Python
    if not is_valid_python(script_code):
        logger.error("Extracted code is not valid Python. Aborting to avoid saving a broken file.")
        sys.exit(1)

    # 10) Determine save path
    output_dir = "generated_tests"
    os.makedirs(output_dir, exist_ok=True)

    if suggested_path:
        # Clean and keep inside generated_tests
        suggested_path = suggested_path.strip().replace("\\", "/")
        # Normalize to stay under generated_tests
        if not suggested_path.startswith("generated_tests/"):
            slug = slugify_for_filename(url)
            suggested_path = f"generated_tests/test_{slug}.py"
        script_path = suggested_path
    else:
        slug = slugify_for_filename(url)
        script_path = os.path.join(output_dir, f"test_{slug}.py")

    # Ensure unique path to avoid overwriting
    script_path = unique_path(script_path)

    # 11) Save script
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(script_code)

    print(f"\n✅ Successfully saved test script to: {script_path}")
    print("You can run it with: pytest -q")
    sys.exit(0)


if __name__ == "__main__":
    main()