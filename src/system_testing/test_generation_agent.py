# Filename: test_generation_agent.py
# Description: A script that orchestrates the generation of Playwright test scripts.

import os
import json
from dotenv import load_dotenv
from typing import List, Dict

# --- Tool Function Imports ---
# We import the functions directly to be called by this script.
from src.agent_tools.website_analyzer import run_analysis_tool
from src.agent_tools.formal_testcase_gen import generate_test_cases
from src.agent_tools.test_script_gen import generate_single_function
from src.agent_tools.test_critique_tool import critique_test_script
from src.agent_tools.script_assembler import assemble_script

load_dotenv()

# --- Helper Function ---
def _find_relevant_dom_element(test_case: Dict, pruned_dom: List[Dict]) -> Dict:
    """Helper to find the most relevant DOM element for a given test case."""
    test_desc = test_case.get('description', '').lower()
    for step in test_case.get('steps', []):
        test_desc += step.lower()
    best_match = None
    highest_score = -1
    for element in pruned_dom:
        score = 0
        element_text = json.dumps(element).lower()
        if any(kw in test_desc for kw in element.get('text', '').lower().split()):
            score += 1
        if any(kw in test_desc for kw in element.get('attributes', {}).values()):
            score += 1
        if score > highest_score:
            highest_score = score
            best_match = element
    return best_match or {}


def run_generation_pipeline(url: str, max_retries: int = 2):
    """Executes the entire test generation process from top to bottom."""

    # 1. Analyze Website
    print("--- Step 1: Analyzing Website ---")
    analysis_result = run_analysis_tool(url)
    if analysis_result["status"] != "success":
        print(f"❌ Analysis failed: {analysis_result['message']}")
        return
    print(f"✅ Analysis successful.")
    pruned_dom_path = analysis_result["pruned_dom_path"]

    # 2. Generate Formal Test Cases
    print("--- Step 2: Generating Formal Test Cases ---")
    formal_cases_str = generate_test_cases(analysis_result["screenshot_path"], pruned_dom_path)
    try:
        formal_test_cases = json.loads(formal_cases_str)
    except json.JSONDecodeError:
        print("❌ Formal test case generation failed to produce valid JSON.")
        print(f"Received: {formal_cases_str}")
        return
    print(f"✅ Found {len(formal_test_cases)} test cases to generate.")

    # 3. Loop through each test case to generate and verify its function
    print("--- Step 3: Generating and Verifying Functions ---")
    with open(pruned_dom_path, 'r', encoding='utf-8') as f:
        pruned_dom = json.load(f)
    
    approved_functions = []
    for test_case in formal_test_cases:
        print(f"\n--- Processing Test Case: {test_case.get('id', 'N/A')} ---")
        feedback = "None"
        for i in range(max_retries):
            print(f"  Attempt {i + 1}/{max_retries}...")
            relevant_element = _find_relevant_dom_element(test_case, pruned_dom)
            
            # Generate
            function_json_str = generate_single_function(test_case, relevant_element, feedback)
            
            # Critique
            try:
                function_data = json.loads(function_json_str)
                code_body = function_data['code_body']
                compile(code_body, '<string>', 'exec') # Syntax Check
                critique_str = critique_test_script(json.dumps(test_case), code_body)
                critique = json.loads(critique_str)

                if critique["is_sufficient"]:
                    print(f"  ✅ Verification PASSED for {test_case['id']}.")
                    approved_functions.append(function_json_str)
                    break # Success, exit retry loop
                else:
                    feedback = critique["feedback"]
                    print(f"  ❌ Verification FAILED. Feedback: {feedback}")
            except (json.JSONDecodeError, SyntaxError, KeyError) as e:
                feedback = f"An error occurred processing the response: {e}. Please try again."
                print(f"  ❌ {feedback}")

            if i == max_retries - 1:
                print(f"  ⚠️ Failed to generate a valid function for {test_case['id']} after {max_retries} attempts.")

    # 4. Assemble Final Script
    print("\n--- Step 4: Assembling Final Script ---")
    if not approved_functions:
        print("❌ No functions were successfully generated. Cannot create a script.")
        return

    final_script_code = assemble_script(approved_functions, url)

    # 5. Save the script
    output_dir = "generated_tests"
    os.makedirs(output_dir, exist_ok=True)
    safe_filename = url.replace("https://", "").replace("http://", "").replace("/", "_") + ".py"
    script_path = os.path.join(output_dir, f"test_{safe_filename}")
    
    with open(script_path, "w", encoding="utf-8") as f:
        f.write(final_script_code)
    
    print(f"\n✅ Successfully generated and saved test script to: {script_path}")
    print("You can now run it using: pytest")


def main():
    print("--- Test Generation Script ---")
    url = input("Please enter the URL to test: ")
    if not url.startswith("http"):
        url = "https://" + url
    run_generation_pipeline(url)

if __name__ == "__main__":
    if os.getenv("OPENAI_API_KEY") is None:
        print("ERROR: OPENAI_API_KEY is not set. Please set it in a .env file.")
    else:
        main()