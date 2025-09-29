import argparse
import json
from playwright.sync_api import sync_playwright, Error as PlaywrightError

# This JavaScript is the core of the dynamic, in-browser analysis.
# It's more reliable than the static BeautifulSoup approach.
HEURISTIC_SCORER_JS = """
() => {
    const scoreThreshold = 5; // Minimum score to be considered "important".
    const importantElements = new Set(); // Use a Set to avoid duplicates.
    
    document.querySelectorAll('*').forEach(el => {
        let score = 0;
        const reasons = [];

        // Ignore hidden elements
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
                // Filter for useful attributes
                if (['id', 'class', 'name', 'href', 'placeholder', 'for', 'type', 'role', 'aria-label'].includes(attr.name) || attr.name.startsWith('data-')) {
                   elAttributes[attr.name] = attr.value;
                }
            }
            
            // Serialize the element's details into a JSON-compatible object
            importantElements.add(JSON.stringify({
                tag: el.tagName.toLowerCase(),
                text: el.innerText.trim().substring(0, 100) || el.getAttribute('aria-label') || '',
                attributes: elAttributes,
                score: score,
                reasons: reasons,
            }));
        }
    });

    // Convert the set of stringified objects back to an array of objects.
    return Array.from(importantElements).map(s => JSON.parse(s));
}
"""

def run_analyzer_tool(url: str) -> dict:
    """
    A tool for an agent to analyze a URL and get a pruned, token-efficient
    JSON representation of its important interactive elements.

    Args:
        url (str): The URL to analyze.

    Returns:
        dict: A dictionary containing the result.
              On success: {'status': 'success', 'pruned_dom': [...]}
              On failure: {'status': 'error', 'message': '...'}
    """
    print(f"--- Running DOM Analyzer Tool for: {url} ---")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            print(f"Navigating to {url}...")
            page.goto(url, wait_until="networkidle", timeout=30000)
            print("Page loaded. Running heuristic analysis...")

            pruned_dom = page.evaluate(HEURISTIC_SCORER_JS)
            
            print(f"✅ Analysis complete. Found {len(pruned_dom)} important elements.")
            return {
                "status": "success",
                "pruned_dom": pruned_dom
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
        description="Analyze a live website's DOM using heuristics to extract important elements.",
        epilog="Example: python dom_analyzer.py \"https://www.saucedemo.com/\""
    )
    parser.add_argument("url", help="The full URL of the website to analyze.")
    parser.add_argument("--output", help="Optional path to save the JSON output file.", default=None)
    
    args = parser.parse_args()
    
    tool_result = run_analyzer_tool(args.url)

    print("\n--- Tool Output ---")
    # Pretty-print the JSON to the console
    print(json.dumps(tool_result, indent=2))

    # Optionally save to a file
    if args.output and tool_result['status'] == 'success':
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(tool_result['pruned_dom'], f, indent=2)
        print(f"\n✅ Pruned DOM saved to {args.output}")
