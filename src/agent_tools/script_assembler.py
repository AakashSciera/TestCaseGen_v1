# Filename: script_assembler.py
# Description: Assembles a final pytest script from verified components.

import json
from typing import List

def assemble_script(function_jsons: List[str], url: str) -> str:
    """
    Assembles a complete pytest script from a list of JSON strings,
    each representing a single, verified test function.

    Args:
        function_jsons (List[str]): A list of JSON strings, where each string
                                    is a dict with 'function_name', 'docstring', and 'code_body'.
        url (str): The target URL for the test.

    Returns:
        str: The full content of the final Python test script.
    """
    
    imports = [
        "import pytest",
        "from playwright.sync_api import Page, expect"
    ]

    # Basic pytest fixture for a new page
    fixture = (
        "@pytest.fixture(scope=\"function\")\n"
        "def page(page: Page):\n"
        f"    page.goto(\"{url}\")\n"
        "    yield page\n"
    )

    function_bodies = []
    for func_json_str in function_jsons:
        try:
            func_data = json.loads(func_json_str)
            indented_code_body = func_data['code_body'].replace('\n', '\n    ')
            function_code = (
                f"def {func_data['function_name']}(page: Page):\n"
                f"    \"""{func_data['docstring']}\"""\n"
                f"    {indented_code_body}\n"
            )
            function_bodies.append(function_code)
        except (json.JSONDecodeError, KeyError) as e:
            print(f"Skipping invalid function JSON: {e}")
            continue

    script_parts = imports + ["", fixture, ""] + function_bodies
    return "\n".join(script_parts)

def assemble_script_from_file(analysis_results_path: str, url: str) -> str:
    """Assembles the final script by reading the state file to find the approved functions file."""
    try:
        with open(analysis_results_path, 'r', encoding='utf-8') as f:
            paths = json.load(f)
        
        approved_functions_path = paths["approved_functions_path"]

        with open(approved_functions_path, 'r', encoding='utf-8') as f:
            function_jsons = [line.strip() for line in f.readlines() if line.strip()]
        
        return assemble_script(function_jsons, url)
    except (FileNotFoundError, KeyError, json.JSONDecodeError) as e:
        return f"Error assembling script from file: {e}"
