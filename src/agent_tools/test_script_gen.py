# Filename: test_script_gen.py
# Description: Generates a single test function.

import os
import json
from openai import OpenAI
from dotenv import load_dotenv
from typing import Dict

load_dotenv()

CODE_GEN_SYSTEM_PROMPT = """
You are an expert Python test automation engineer specializing in Playwright and Pytest.
Your task is to write the code for a single test function based on a test case requirement and its corresponding DOM element.

**Your response MUST be ONLY a single valid JSON object.** Do not add any extra text, explanations, or formatting.

The JSON object must have this exact schema:
- `"function_name"`: A descriptive Python function name for the test (e.g., "test_TC_LOGIN_01_successful_login").
- `"docstring"`: The value of the "description" field from the input test case.
- `"code_body"`: A string containing the raw Python code for the body of the function. It should use Playwright locators and `expect` calls to implement the test steps. Use newlines (\n) for separate lines of code.

Use the provided DOM element details to create a precise, reliable locator (preferring `data-test`, `id`, or `name`).
"""

def generate_single_function(test_case: Dict, relevant_element: Dict, feedback: str = "None") -> str:
    """Generates a JSON object for a single test function."""
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    user_prompt = f"""
    Generate a single Python test function as a JSON object based on the following:

    1. Test Case Requirement:
    ```json
    {json.dumps(test_case, indent=2)}
    ```

    2. Most Relevant DOM Element:
    ```json
    {json.dumps(relevant_element, indent=2)}
    ```

    3. Previous Feedback (if any):
    {feedback}
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": CODE_GEN_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt}
            ],
            response_format={"type": "json_object"}
        )
        return response.choices[0].message.content
    except Exception as e:
        return json.dumps({"error": f"Failed to generate function: {e}"})

def generate_and_critique_functions(analysis_results_path: str, max_retries: int = 2) -> str:
    """The core function-by-function generation and verification loop. 
    Takes a single state file path, reads inputs, and appends its output path.
    """
    try:
        with open(analysis_results_path, 'r', encoding='utf-8') as f:
            paths = json.load(f)
        formal_test_cases_path = paths["formal_test_cases_path"]
        pruned_dom_path = paths["pruned_dom_path"]

        with open(formal_test_cases_path, 'r', encoding='utf-8') as f:
            formal_test_cases = json.load(f)
        with open(pruned_dom_path, 'r', encoding='utf-8') as f:
            pruned_dom = json.load(f)
    except (FileNotFoundError, KeyError, json.JSONDecodeError) as e:
        return f"Error reading input files for generation loop: {e}"

    approved_functions = []
    for test_case in formal_test_cases:
        print(f"\n--- Processing Test Case: {test_case.get('id', 'N/A')} ---")
        feedback = "None"
        for i in range(max_retries):
            print(f"  Attempt {i + 1}/{max_retries}...")
            relevant_element = _find_relevant_dom_element(test_case, pruned_dom)
            
            function_json_str = generate_single_function(test_case, relevant_element, feedback)
            
            try:
                function_data = json.loads(function_json_str)
                if 'error' in function_data:
                    raise ValueError(function_data['error'])

                code_body = function_data['code_body']
                compile(code_body, '<string>', 'exec') # Syntax Check
                critique_str = critique_test_script(json.dumps(test_case), code_body)
                critique = json.loads(critique_str)

                if critique["is_sufficient"]:
                    print(f"  ✅ Verification PASSED for {test_case['id']}.")
                    approved_functions.append(function_json_str)
                    break
                else:
                    feedback = critique["feedback"]
                    print(f"  ❌ Verification FAILED. Feedback: {feedback}")
            except (ValueError, json.JSONDecodeError, SyntaxError, KeyError) as e:
                feedback = f"An error occurred processing the response: {e}. Please try again."
                print(f"  ❌ {feedback}")

            if i == max_retries - 1:
                print(f"  ⚠️ Failed to generate a valid function for {test_case['id']} after {max_retries} attempts.")

    output_dir = os.path.dirname(formal_test_cases_path)
    output_path = os.path.join(output_dir, "approved_functions.jsonl")

    with open(output_path, "w", encoding="utf-8") as f:
        for func_json in approved_functions:
            f.write(func_json + '\n')
            
    paths["approved_functions_path"] = output_path
    with open(analysis_results_path, 'w', encoding='utf-8') as f:
        json.dump(paths, f, indent=2)

    return analysis_results_path
