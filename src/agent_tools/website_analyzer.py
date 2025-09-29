import os
import argparse
import json
from playwright.sync_api import sync_playwright, Error as PlaywrightError
from urllib.parse import urlparse
import re

# This JavaScript is the core of the dynamic, in-browser analysis.
# It is executed on the fully rendered page to find important elements.
HEURISTIC_SCORER_JS = """
() => {
    const scoreThreshold = 5; // Minimum score to be considered "important".
    const importantElements = new Set(); // Use a Set to avoid duplicates.
    
    document.querySelectorAll('*').forEach(el => {
        let score = 0;
        const reasons = [];

        // Ignore hidden or non-visible elements
        if (el.offsetWidth === 0 || el.offsetHeight === 0 || window.getComputedStyle(el).visibility === 'hidden') {
            return;
        }

        const role = el.getAttribute('role');
        if (role && ['button', 'link', 'checkbox', 'menuitem', 'tab', 'textbox'].includes(role)) {
            score += 10;
            reasons.push(`Role: ${role}`);
        }

        if (['A', 'BUTTON', 'INPUT', 'SELECT', 'TEXTAREA', 'FORM', 'LABEL'].includes(el.tagName)) {
            score += 5;
            reasons.push(`Tag: ${el.tagName}`);
        }

        if (el.hasAttribute('onclick') || el.hasAttribute('href')) {
            score += 5;
            reasons.push('Attribute: onclick/href');
        }

        if (window.getComputedStyle(el).cursor === 'pointer') {
            score += 5;
            reasons.push('CSS: cursor:pointer');
        }

        const attributes = Array.from(el.attributes).map(attr => attr.name);
        if (attributes.some(attr => attr.startsWith('data-test') || attr.startsWith('data-cy'))) {
            score += 5;
            reasons.push('Attribute: Test ID');
        }

        if (score >= scoreThreshold) {
            const elAttributes = {};
            for (const attr of el.attributes) {
                if (['id', 'class', 'name', 'href', 'placeholder', 'for', 'type', 'role', 'aria-label'].includes(attr.name) || attr.name.startsWith('data-')) {
                   elAttributes[attr.name] = attr.value;
                }
            }
            
            importantElements.add(JSON.stringify({
                tag: el.tagName.toLowerCase(),
                // --- THIS IS THE FIXED LINE ---
                text: (el.innerText || '').trim().substring(0, 100) || el.getAttribute('aria-label') || '',
                attributes: elAttributes,
                score: score,
                reasons: reasons,
            }));
        }
    });

    return Array.from(importantElements).map(s => JSON.parse(s));
}
"""

def _generate_web_name_from_url(url: str) -> str:
    """Internal function to generate a safe filename from a URL."""
    try:
        parsed_url = urlparse(url)
        domain = parsed_url.netloc or parsed_url.path
        sanitized_name = re.sub(r'[^a-zA-Z0-9_-]', '_', domain).strip('_')
        return sanitized_name if sanitized_name else "website"
    except Exception:
        return "default_website_name"

def run_analysis_tool(url: str) -> dict:
    """
    A unified tool that scrapes a website for a screenshot and full DOM,
    and also performs a heuristic analysis to create a pruned DOM. This is
    done in a single browser session for maximum efficiency.

    Args:
        url (str): The URL to analyze.

    Returns:
        dict: A dictionary containing the result.
              On success: {
                  'status': 'success',
                  'screenshot_path': 'path/to/screenshot.png',
                  'full_dom_path': 'path/to/dom.html',
                  'pruned_dom_path': 'path/to/pruned.json',
                  'pruned_dom_data': [...] 
              }
              On failure: {'status': 'error', 'message': '...'}
    """
    print(f"--- Running Full Website Analysis (Screenshot + simplified) for: {url} ---")
    web_name = _generate_web_name_from_url(url)
    output_dir = "analysis_results"
    os.makedirs(output_dir, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            print(f"Navigating to {url}...")
            page.goto(url, wait_until="networkidle", timeout=30000)
            print("Page loaded.")

            # 1. Take Screenshot
            screenshot_path = os.path.join(output_dir, f"{web_name}_screenshot.png")
            print("Taking screenshot...")
            page.screenshot(path=screenshot_path, full_page=True)

            # 2. Save Full DOM
            full_dom_path = os.path.join(output_dir, f"{web_name}_full_dom.html")
            print("Saving full DOM...")
            with open(full_dom_path, "w", encoding="utf-8") as f:
                f.write(page.content())

            # 3. Run Heuristic Analysis and Save Pruned DOM
            print("Running heuristic analysis in the browser...")
            pruned_dom_data = page.evaluate(HEURISTIC_SCORER_JS)
            pruned_dom_path = os.path.join(output_dir, f"{web_name}_pruned_dom.json")
            print(f"Saving pruned DOM ({len(pruned_dom_data)} elements)...")
            with open(pruned_dom_path, 'w', encoding='utf-8') as f:
                json.dump(pruned_dom_data, f, indent=2)

            print(f"✅ Analysis complete.")
            return {
                "status": "success",
                "screenshot_path": screenshot_path,
                "full_dom_path": full_dom_path,
                "pruned_dom_path": pruned_dom_path,
                "pruned_dom_data": pruned_dom_data 
            }

        except PlaywrightError as e:
            error_message = f"An error occurred with Playwright: {e}"
            print(f"❌ {error_message}")
            return {"status": "error", "message": error_message}
        except Exception as e:
            error_message = f"An unexpected error occurred: {e}"
            print(f"❌ {error_message}")
            return {"status": "error", "message": error_message}
        finally:
            browser.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Run a full analysis on a website: take screenshot, save DOM, and create a pruned DOM JSON.",
        epilog="Example: python website_analyzer.py \"https://www.saucedemo.com/\""
    )
    parser.add_argument("url", help="The full URL of the website to analyze.")
    
    args = parser.parse_args()
    
    tool_result = run_analysis_tool(args.url)

    print("\n--- Tool Output ---")
    # To keep the console output clean, we don't print the full pruned_dom_data here.
    if tool_result.get('pruned_dom_data'):
        del tool_result['pruned_dom_data'] # Remove data for cleaner printing
    print(json.dumps(tool_result, indent=2))