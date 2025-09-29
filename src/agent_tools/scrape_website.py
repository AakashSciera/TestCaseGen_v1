import os
import argparse
from playwright.sync_api import sync_playwright, Error as PlaywrightError
from urllib.parse import urlparse
import re
import json

def _generate_web_name_from_url(url: str) -> str:
    """
    Internal function to generate a safe filename from a URL.
    Example: "https://www.google.com/search?q=foo" -> "www_google_com"
    """
    try:
        parsed_url = urlparse(url)
        domain = parsed_url.netloc or parsed_url.path
        sanitized_name = re.sub(r'[^a-zA-Z0-9_-]', '_', domain).strip('_')
        return sanitized_name if sanitized_name else "website"
    except Exception:
        return "default_website_name"

def _scrape_website_core(url: str, web_name: str) -> tuple[str, str]:
    """
    Core scraping logic that returns file paths upon success.
    Raises an exception on failure.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            print(f"Navigating to {url}...")
            page.goto(url, wait_until="networkidle", timeout=30000)
            print("Page loaded.")

            output_dir = "scraped_data"
            os.makedirs(output_dir, exist_ok=True)

            screenshot_path = os.path.join(output_dir, f"{web_name}_screenshot.png")
            print("Taking screenshot...")
            page.screenshot(path=screenshot_path, full_page=True)

            dom_path = os.path.join(output_dir, f"{web_name}_dom.html")
            print("Saving DOM...")
            with open(dom_path, "w", encoding="utf-8") as f:
                f.write(page.content())
            
            return screenshot_path, dom_path
        finally:
            browser.close()

# --- This is the primary function your agent will call ---
def run_scraper_tool(url: str) -> dict:
    """
    A tool-like function for an agent. It takes a URL and returns a structured
    dictionary with the status and file paths.

    Args:
        url (str): The URL to scrape.

    Returns:
        dict: A dictionary containing the result.
              On success: {'status': 'success', 'screenshot_path': '...', 'dom_path': '...'}
              On failure: {'status': 'error', 'message': '...'}
    """
    print(f"--- Running Scraper Tool for: {url} ---")
    try:
        web_name = _generate_web_name_from_url(url)
        screenshot_path, dom_path = _scrape_website_core(url, web_name)
        
        result = {
            "status": "success",
            "screenshot_path": screenshot_path,
            "dom_path": dom_path
        }
        print(f"✅ Tool finished successfully.")
        return result

    except PlaywrightError as e:
        error_message = f"An error occurred with Playwright: {e}"
        print(f"❌ {error_message}")
        return {"status": "error", "message": error_message}
    except Exception as e:
        error_message = f"An unexpected error occurred: {e}"
        print(f"❌ {error_message}")
        return {"status": "error", "message": error_message}


if __name__ == "__main__":
    # The script can still be run from the command line for manual testing.
    parser = argparse.ArgumentParser(
        description="Scrape a website using Playwright to get a screenshot and the DOM.",
        epilog="Example: python web_scraper.py \"https://www.saucedemo.com/\""
    )
    parser.add_argument("url", help="The full URL of the website to scrape.")
    
    args = parser.parse_args()
    
    # Run the tool and pretty-print the result dictionary
    tool_result = run_scraper_tool(args.url)
    print("\n--- Tool Output ---")
    print(json.dumps(tool_result, indent=2))

