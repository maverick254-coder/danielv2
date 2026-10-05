"""
Browser Automation Module for Daniel AI

Enables web scraping, form filling, and browser-based tasks.
Uses Playwright for modern browser automation (headless Chrome/Firefox).
"""

import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

logger = logging.getLogger("browser_automation")

# Try to import playwright, provide helpful error if not installed
try:
    from playwright.sync_api import sync_playwright, Page, Browser
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning("Playwright not installed. Install with: pip install playwright && playwright install")


class BrowserAutomation:
    """Handles browser automation tasks"""
    
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    def __enter__(self):
        """Context manager entry"""
        if not PLAYWRIGHT_AVAILABLE:
            raise ImportError("Playwright not available. Install with: pip install playwright")
        
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(headless=self.headless)
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
    
    def navigate(self, url: str, wait_until: str = "load") -> Dict[str, Any]:
        """Navigate to a URL"""
        try:
            response = self.page.goto(url, wait_until=wait_until)
            return {
                "url": self.page.url,
                "title": self.page.title(),
                "status": response.status if response else None,
                "success": True
            }
        except Exception as e:
            return {"error": str(e), "url": url}
    
    def get_text(self, selector: Optional[str] = None) -> str:
        """Extract text from page or specific element"""
        try:
            if selector:
                element = self.page.query_selector(selector)
                return element.inner_text() if element else ""
            else:
                return self.page.inner_text("body")
        except Exception as e:
            logger.error(f"Error getting text: {e}")
            return ""
    
    def screenshot(self, filepath: str, full_page: bool = False) -> Dict[str, Any]:
        """Take a screenshot"""
        try:
            self.page.screenshot(path=filepath, full_page=full_page)
            return {
                "filepath": filepath,
                "full_page": full_page,
                "success": True
            }
        except Exception as e:
            return {"error": str(e), "filepath": filepath}
    
    def fill_form(self, fields: Dict[str, str]) -> Dict[str, Any]:
        """Fill form fields"""
        try:
            filled = []
            for selector, value in fields.items():
                self.page.fill(selector, value)
                filled.append(selector)
            
            return {
                "filled_fields": filled,
                "count": len(filled),
                "success": True
            }
        except Exception as e:
            return {"error": str(e)}
    
    def click(self, selector: str) -> Dict[str, Any]:
        """Click an element"""
        try:
            self.page.click(selector)
            return {"selector": selector, "success": True}
        except Exception as e:
            return {"error": str(e), "selector": selector}
    
    def extract_links(self) -> List[str]:
        """Extract all links from the page"""
        try:
            links = self.page.eval_on_selector_all(
                "a[href]",
                "elements => elements.map(e => e.href)"
            )
            return links
        except Exception as e:
            logger.error(f"Error extracting links: {e}")
            return []


# Standalone functions for tool integration

def scrape_webpage_tool(url: str, selector: Optional[str] = None) -> Dict[str, Any]:
    """
    Scrape content from a webpage
    
    Args:
        url: The webpage URL
        selector: Optional CSS selector for specific element
    
    Returns:
        Dict with page content, title, and metadata
    """
    if not PLAYWRIGHT_AVAILABLE:
        return {
            "error": "Playwright not installed. Run: pip install playwright && playwright install",
            "install_command": "pip install playwright && playwright install"
        }
    
    try:
        with BrowserAutomation(headless=True) as browser:
            # Navigate to page
            nav_result = browser.navigate(url)
            if "error" in nav_result:
                return nav_result
            
            # Extract content
            text = browser.get_text(selector)
            links = browser.extract_links()
            
            return {
                "url": url,
                "title": nav_result.get("title"),
                "content": text[:5000],  # Limit to 5000 chars
                "content_length": len(text),
                "links_count": len(links),
                "links": links[:20],  # First 20 links
                "selector": selector,
                "timestamp": datetime.now().isoformat()
            }
    except Exception as e:
        return {"error": str(e), "url": url}


def screenshot_webpage_tool(url: str, filepath: str, full_page: bool = False) -> Dict[str, Any]:
    """
    Take a screenshot of a webpage
    
    Args:
        url: The webpage URL
        filepath: Where to save the screenshot
        full_page: Whether to capture the full scrollable page
    
    Returns:
        Dict with screenshot info
    """
    if not PLAYWRIGHT_AVAILABLE:
        return {"error": "Playwright not installed"}
    
    try:
        with BrowserAutomation(headless=True) as browser:
            browser.navigate(url)
            result = browser.screenshot(filepath, full_page=full_page)
            result["url"] = url
            return result
    except Exception as e:
        return {"error": str(e), "url": url, "filepath": filepath}


def fill_web_form_tool(url: str, fields: Dict[str, str], submit_selector: Optional[str] = None) -> Dict[str, Any]:
    """
    Fill and optionally submit a web form
    
    Args:
        url: The webpage with the form
        fields: Dict mapping CSS selectors to values
        submit_selector: Optional selector for submit button
    
    Returns:
        Dict with form fill results
    """
    if not PLAYWRIGHT_AVAILABLE:
        return {"error": "Playwright not installed"}
    
    try:
        with BrowserAutomation(headless=True) as browser:
            browser.navigate(url)
            
            # Fill form
            fill_result = browser.fill_form(fields)
            if "error" in fill_result:
                return fill_result
            
            # Submit if requested
            if submit_selector:
                click_result = browser.click(submit_selector)
                if "error" in click_result:
                    return click_result
                fill_result["submitted"] = True
                fill_result["submit_selector"] = submit_selector
            
            fill_result["url"] = url
            return fill_result
    except Exception as e:
        return {"error": str(e), "url": url}


def monitor_webpage_tool(url: str, selector: str, check_interval: int = 60) -> Dict[str, Any]:
    """
    Monitor a webpage element for changes
    
    Args:
        url: The webpage URL
        selector: CSS selector to monitor
        check_interval: How often to check (seconds)
    
    Returns:
        Dict with monitoring setup info
    """
    # Note: This returns setup info. Actual monitoring would need a background task
    return {
        "url": url,
        "selector": selector,
        "check_interval": check_interval,
        "status": "monitoring_setup",
        "note": "Background monitoring would require scheduler integration",
        "timestamp": datetime.now().isoformat()
    }


# Export check
def is_browser_automation_available() -> bool:
    """Check if browser automation is available"""
    return PLAYWRIGHT_AVAILABLE
