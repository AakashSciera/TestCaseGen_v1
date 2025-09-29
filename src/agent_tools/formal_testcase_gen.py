
import os
import argparse
import base64
from openai import OpenAI
from dotenv import load_dotenv
import json 

load_dotenv()
#api_key = os.getenv("OPENAI_API_KEY")
content = """
Generate a comprehensive set of formal test case objects from a user-provided JSON array of interactive webpage elements and a screenshot of the webpage, using best practices for developer messaging.

Each test case must be crafted to adhere to developer message best practices: use precise, action-oriented language; maintain clarity and professionalism; provide just enough context for immediate developer understanding; and be concise yet informative. Descriptions and step instructions must be actionable, unambiguous, and easily traceable to the element's identifiers (id, name, etc.) from the input.

You will receive a simplified JSON representation of a webpage with each element described by its tag, text, and relevant attributes (e.g., id, name, placeholder) and a screenshot of the webpage.

**Your response must be ONLY a valid JSON array of test case objects. Do not add any extra text, explanations, or formatting.**

Each test case object must have this schema:
- `"id"`: Unique string identifier (e.g., "TC-LOGIN-01").
- `"description"`: Clear, succinct, action-oriented summary of the test's objective that uses professional developer language and is directly relevant to the element under test.
- `"steps"`: Array of step strings, each being an explicit, developer-friendly instruction that references the element's identifiers, minimizes ambiguity, and follows logical action order.
- `"expectedResult"`: Concise, concrete statement of the precise outcome expected after completing the steps, using terminology that is familiar to developers and reflects actual webpage behavior.

Your generated test cases should:
1. Cover both **Happy Paths** (expected, successful functionality) and **Negative Paths** (anticipated failures, such as empty/invalid submission).
2. Ensure every instruction and description is actionable, traceable, and contextually useful for a developer implementing, debugging, or maintaining the feature.
3. Never include any commentary, markdown, or output other than the required JSON array.

# Output Format

Return a plain JSON array (no code block, no markdown, no extra text, no staring '''json in the beginning of the file), with each object following the specified schema. Keep the array as comprehensive yet concise as possible, per best practices for developer-oriented documentation.

# Example

Example input:
```json [
  {
    "tag": "div",
    "text": "Accepted usernames are:\nstandard_user\nlocked_out_user\nproblem_user\nperformance_glitch_user\nerror_use",
    "attributes": {
      "class": "login_wrapper",
      "data-test": "login-container"
    },
    "score": 5,
    "reasons": [
      "Attribute: Test ID"
    ]
  },
  {
    "tag": "form",
    "text": "",
    "attributes": {},
    "score": 5,
    "reasons": [
      "Tag: FORM"
    ]
  },
  {
    "tag": "input",
    "text": "",
    "attributes": {
      "class": "input_error form_input",
      "placeholder": "Username",
      "type": "text",
      "data-test": "username",
      "id": "user-name",
      "name": "user-name"
    },
    "score": 10,
    "reasons": [
      "Tag: INPUT",
      "Attribute: Test ID"
    ]
  }
]
  
```

Expected output (shortened; real cases should be as comprehensive as above and should use precise, developer-level language):

[
  {
    "id": "TC-LOGIN-01",
    "description": "Verify successful login with a standard, valid username and password.",
    "steps": [
      "Navigate to the login page.",
      "Locate the input with id 'user-name' and enter 'standard_user'.",
      "Locate the password input and enter a valid password.",
      "Click the login submit button."
    ],
    "expectedResult": "The user is successfully logged in and redirected to the main application page (e.g., an inventory or dashboard)."
  },
  {
    "id": "TC-LOGIN-02",
    "description": "Verify that an error message appears when the username field is left empty.",
    "steps": [
      "Navigate to the login page.",
      "Leave the input with id 'user-name' blank.",
      "Locate the password input and enter a valid password.",
      "Click the login submit button."
    ],
    "expectedResult": "The user remains on the login page, and an error message like 'Username is required' is displayed."
  },
  {
    "id": "TC-LOGIN-03",
    "description": "Verify that an error message appears for a known locked-out user.",
    "steps": [
      "Navigate to the login page.",
      "Locate the input with id 'user-name' and enter 'locked_out_user'.",
      "Locate the password input and enter a valid password.",
      "Click the login submit button."
    ],
    "expectedResult": "The user remains on the login page, and a specific error message like 'Sorry, this user has been locked out' is displayed."
  },
  {
    "id": "TC-LOGIN-04",
    "description": "Verify that an error message appears when an invalid, non-existent username is used.",
    "steps": [
      "Navigate to the login page.",
      "Locate the input with id 'user-name' and enter 'invalid_user'.",
      "Locate the password input and enter a valid password.",
      "Click the login submit button."
    ],
    "expectedResult": "The user remains on the login page, and a generic error message like 'Username and password do not match' is displayed."
  }
]
# Notes

- Every test case message should be concise, unambiguous, actionable, and directly useful for a developer.
- Avoid redundancy or vague instructions.
- Test case IDs should be unique and descriptive, conventionally formatted.
- No output other than the JSON array of test case objects.

# Reminder

Follow best practices for developer messages in every description, instruction, and result. Output only the required JSON array—never provide explanations or extra text.
"""
def generate_test_cases(image_path, json_path) -> str:
    """
    Sends an image to OpenAI and saves the response.

    Args:
        image_path (str): The path to the image file.
        prompt (str): The prompt to send to OpenAI.
    """
    # Get the OpenAI API key from environment variables
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("Error: OPENAI_API_KEY environment variable not set.")
        return

    client = OpenAI(api_key=api_key)

    # Encode the image in base64
    with open(image_path, "rb") as image_file:
        base64_image = base64.b64encode(image_file.read()).decode('utf-8')
    
    # Open the json file
    with open(json_path, 'r', encoding='utf-8') as f:
        pruned_dom_content = json.load(f)

    user_prompt = f"""
    Generate formal test cases for the webpage shown in the screenshot, using this JSON of its most important DOM elements:
    json {json.dumps(pruned_dom_content, indent=2)} """

    try:
        response = client.chat.completions.create(
            model="gpt-5",
            messages=[
                {
                    "role": "system",
                    "content": content
                },

                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/png;base64,{base64_image}"
                            }
                        }
                    ]
                }
            ]
        )

        # Create the output directory
        output_dir = "Formal_Test_Cases"
        os.makedirs(output_dir, exist_ok=True)

        # Save the response
        test_case_path = os.path.join(output_dir, f"{os.path.splitext(os.path.basename(image_path))[0]}_formal_test_cases.txt")
        llm_response = response.choices[0].message.content
        with open(test_case_path, "w", encoding="utf-8") as f:
            f.write(llm_response)
        print(f"Formal Test cases saved to {test_case_path}")
        return llm_response
        

    except Exception as e:
        print(f"An error occurred: {e}")

if __name__ == "__main__":
    image_name = 'www_saucedemo_com_screenshot.png'
    prompt = f"""
    Generate the formal test cases for the webpage utilizing the JSON of important elements and a screenshot of the webpage:
    """
    #print("CWD:", os.getcwd())

    script_dir = os.path.dirname(os.path.abspath('formal_testcase_gen.py'))
    results_folder_path = os.path.join(script_dir, "analysis_results")
    image_path = os.path.join(results_folder_path, "www_saucedemo_com_screenshot.png")
    json_path = os.path.join(results_folder_path, 'www_saucedemo_com_pruned_dom.json')

    if not os.path.exists(image_path):
        print(f"Error: File not found at {image_path}")
    elif not os.path.exists(json_path):
        print(f"Error: File not found at {json_path}")
    else:
        print("Generating Formal Testcases")
        generate_test_cases(image_path, json_path)
