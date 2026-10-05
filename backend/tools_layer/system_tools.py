# brain/tools.py
import subprocess
import tempfile
import json
import shlex
import time
import os
import re
from datetime import datetime
from typing import Dict, Any, List, Optional
import logging

logger = logging.getLogger("tools")

# ===== INTERNET SEARCH =====
def search_tool(query: str) -> Dict[str, Any]:
    """
    Search the internet using DuckDuckGo (no API key required).
    Falls back to stub if dependencies unavailable.
    """
    try:
        from duckduckgo_search import DDGS
        
        results = []
        with DDGS() as ddgs:
            search_results = list(ddgs.text(query, max_results=5))
            for r in search_results:
                results.append({
                    "title": r.get("title", ""),
                    "link": r.get("href", ""),
                    "snippet": r.get("body", "")
                })
        
        return {
            "query": query,
            "timestamp": time.time(),
            "source": "duckduckgo",
            "results": results,
            "count": len(results)
        }
    except ImportError:
        logger.warning("duckduckgo_search not installed. Install with: pip install duckduckgo-search")
        return {
            "query": query,
            "timestamp": time.time(),
            "source": "stub",
            "results": [
                {"title": f"Install duckduckgo-search for real results", "snippet": f"Stub result for: {query}"}
            ],
            "count": 1
        }
    except Exception as e:
        logger.error(f"Search failed: {e}")
        return {"error": str(e), "query": query}


# ===== CODE EXECUTION =====
def run_code_tool(code: str, timeout: int = 5) -> Dict[str, Any]:
    """Run python code in a temporary file; sandbox carefully in production."""
    try:
        tmp = tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w", encoding="utf-8")
        tmp.write(code)
        tmp.flush()
        tmp.close()
        # Run with separate python process. Timeboxed.
        proc = subprocess.run(["python", tmp.name], capture_output=True, text=True, timeout=timeout)
        os.unlink(tmp.name)  # Clean up
        return {"stdout": proc.stdout, "stderr": proc.stderr, "returncode": proc.returncode}
    except subprocess.TimeoutExpired:
        return {"error": f"Code execution timeout after {timeout}s"}
    except Exception as e:
        return {"error": str(e)}


# ===== SYSTEM COMMAND EXECUTION =====
def execute_command_tool(command: str, timeout: int = 10, safe_mode: bool = True) -> Dict[str, Any]:
    """
    Execute system commands with safety controls.
    
    Args:
        command: Shell command to execute
        timeout: Max execution time in seconds
        safe_mode: If True, blocks dangerous commands
    
    Returns:
        Dict with stdout, stderr, returncode, or error
    """
    # Safety: block dangerous commands in safe_mode
    if safe_mode:
        dangerous_patterns = [
            r'\brm\s+-rf\s+/',  # rm -rf /
            r'\bformat\b',      # format drive
            r'\bdel\s+/[fs]',   # del /f /s
            r':\(\)\{\s*:\|:&\s*\};:',  # fork bomb
            r'\bshutdown\b',
            r'\breboot\b',
            r'\bhalt\b',
        ]
        for pattern in dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                return {"error": f"Blocked dangerous command: {command}", "blocked": True}
    
    try:
        proc = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding='utf-8',
            errors='replace'
        )
        return {
            "command": command,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
            "returncode": proc.returncode,
            "success": proc.returncode == 0
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Command timeout after {timeout}s", "command": command}
    except Exception as e:
        return {"error": str(e), "command": command}


# ===== LIVE DATA TOOLS =====
def get_current_time_tool(timezone: Optional[str] = None) -> Dict[str, Any]:
    """Get current date/time with multiple formats."""
    try:
        now = datetime.now()
        
        result = {
            "timestamp": now.timestamp(),
            "iso": now.isoformat(),
            "formatted": now.strftime("%Y-%m-%d %H:%M:%S"),
            "date": now.strftime("%Y-%m-%d"),
            "time": now.strftime("%H:%M:%S"),
            "day_of_week": now.strftime("%A"),
            "human": now.strftime("%A, %B %d, %Y at %I:%M %p"),
        }
        
        # Add timezone support if available
        if timezone:
            try:
                from zoneinfo import ZoneInfo
                tz_time = datetime.now(ZoneInfo(timezone))
                result["timezone"] = timezone
                result["timezone_time"] = tz_time.strftime("%Y-%m-%d %H:%M:%S %Z")
            except ImportError:
                result["timezone_note"] = "Install tzdata for timezone support"
        
        return result
    except Exception as e:
        return {"error": str(e)}


def get_weather_tool(location: str) -> Dict[str, Any]:
    """
    Get weather information for a location using wttr.in (no API key needed).
    """
    try:
        import requests
        
        # Use wttr.in API with JSON format
        url = f"https://wttr.in/{location}?format=j1"
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        data = response.json()
        
        current = data["current_condition"][0]
        
        return {
            "location": location,
            "temperature_c": current["temp_C"],
            "temperature_f": current["temp_F"],
            "feels_like_c": current["FeelsLikeC"],
            "feels_like_f": current["FeelsLikeF"],
            "condition": current["weatherDesc"][0]["value"],
            "humidity": current["humidity"],
            "wind_speed_kmph": current["windspeedKmph"],
            "wind_speed_mph": current["windspeedMiles"],
            "pressure": current["pressure"],
            "visibility": current["visibility"],
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install requests: pip install requests"}
    except Exception as e:
        return {"error": str(e), "location": location}


def get_location_tool() -> Dict[str, Any]:
    """
    Get approximate location based on IP address using ipapi.co (no API key needed).
    """
    try:
        import requests
        
        response = requests.get("https://ipapi.co/json/", timeout=5)
        response.raise_for_status()
        data = response.json()
        
        return {
            "ip": data.get("ip"),
            "city": data.get("city"),
            "region": data.get("region"),
            "country": data.get("country_name"),
            "country_code": data.get("country_code"),
            "postal": data.get("postal"),
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "timezone": data.get("timezone"),
            "currency": data.get("currency"),
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install requests: pip install requests"}
    except Exception as e:
        return {"error": str(e)}


def get_system_info_tool() -> Dict[str, Any]:
    """Get current system information."""
    try:
        import platform
        import psutil
        
        return {
            "os": platform.system(),
            "os_version": platform.version(),
            "architecture": platform.machine(),
            "processor": platform.processor(),
            "python_version": platform.python_version(),
            "cpu_count": psutil.cpu_count(),
            "cpu_percent": psutil.cpu_percent(interval=1),
            "memory_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "memory_available_gb": round(psutil.virtual_memory().available / (1024**3), 2),
            "memory_percent": psutil.virtual_memory().percent,
            "disk_total_gb": round(psutil.disk_usage('/').total / (1024**3), 2) if os.name != 'nt' else round(psutil.disk_usage('C:\\').total / (1024**3), 2),
            "disk_free_gb": round(psutil.disk_usage('/').free / (1024**3), 2) if os.name != 'nt' else round(psutil.disk_usage('C:\\').free / (1024**3), 2),
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install psutil: pip install psutil"}
    except Exception as e:
        return {"error": str(e)}


def find_places_tool(query: str, location: Optional[str] = None) -> Dict[str, Any]:
    """
    Find places, businesses, or points of interest using Nominatim (OpenStreetMap).
    Examples: "coffee shops near me", "restaurants in New York", "hotels in Paris"
    """
    try:
        import requests
        
        # Use Nominatim for place search (no API key required)
        params = {
            "q": query,
            "format": "json",
            "limit": 5,
            "addressdetails": 1
        }
        
        if location:
            params["q"] = f"{query} in {location}"
        
        response = requests.get(
            "https://nominatim.openstreetmap.org/search",
            params=params,
            headers={"User-Agent": "Daniel-AI/1.0"},
            timeout=5
        )
        response.raise_for_status()
        results = response.json()
        
        places = []
        for r in results:
            places.append({
                "name": r.get("display_name"),
                "latitude": r.get("lat"),
                "longitude": r.get("lon"),
                "type": r.get("type"),
                "importance": r.get("importance"),
                "address": r.get("address", {}),
                "map_url": f"https://www.openstreetmap.org/?mlat={r.get('lat')}&mlon={r.get('lon')}#map=15/{r.get('lat')}/{r.get('lon')}"
            })
        
        return {
            "query": query,
            "location": location,
            "count": len(places),
            "places": places,
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install requests: pip install requests"}
    except Exception as e:
        return {"error": str(e), "query": query}


def get_directions_tool(origin: str, destination: str, mode: str = "driving") -> Dict[str, Any]:
    """
    Get basic directions between two locations.
    Returns a map URL and distance/duration info using OSRM (no API key needed).
    """
    try:
        import requests
        
        # First geocode the locations
        def geocode(address):
            response = requests.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": address, "format": "json", "limit": 1},
                headers={"User-Agent": "Daniel-AI/1.0"},
                timeout=5
            )
            results = response.json()
            if results:
                return (results[0]["lat"], results[0]["lon"])
            return None
        
        origin_coords = geocode(origin)
        dest_coords = geocode(destination)
        
        if not origin_coords or not dest_coords:
            return {"error": "Could not find one or both locations", "origin": origin, "destination": destination}
        
        # Use OSRM for routing
        osrm_url = f"http://router.project-osrm.org/route/v1/{mode}/{origin_coords[1]},{origin_coords[0]};{dest_coords[1]},{dest_coords[0]}"
        params = {"overview": "false", "steps": "false"}
        
        response = requests.get(osrm_url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        if data.get("code") != "Ok":
            return {"error": "Routing failed", "message": data.get("message")}
        
        route = data["routes"][0]
        distance_km = round(route["distance"] / 1000, 2)
        duration_min = round(route["duration"] / 60, 1)
        
        map_url = f"https://www.openstreetmap.org/directions?engine=fossgis_osrm_{mode}&route={origin_coords[0]}%2C{origin_coords[1]}%3B{dest_coords[0]}%2C{dest_coords[1]}"
        
        return {
            "origin": origin,
            "destination": destination,
            "mode": mode,
            "distance_km": distance_km,
            "distance_miles": round(distance_km * 0.621371, 2),
            "duration_minutes": duration_min,
            "duration_hours": round(duration_min / 60, 2),
            "map_url": map_url,
            "google_maps_url": f"https://www.google.com/maps/dir/?api=1&origin={origin}&destination={destination}",
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install requests: pip install requests"}
    except Exception as e:
        return {"error": str(e), "origin": origin, "destination": destination}


def get_news_tool(topic: Optional[str] = None, country: str = "us") -> Dict[str, Any]:
    """
    Get latest news headlines using NewsAPI or RSS fallback.
    """
    try:
        import requests
        import feedparser
        
        # Try RSS feed first (no API key needed)
        if topic:
            # Use Google News RSS
            url = f"https://news.google.com/rss/search?q={topic}&hl=en-{country.upper()}&gl={country.upper()}&ceid={country.upper()}:en"
        else:
            url = f"https://news.google.com/rss?hl=en-{country.upper()}&gl={country.upper()}&ceid={country.upper()}:en"
        
        feed = feedparser.parse(url)
        
        articles = []
        for entry in feed.entries[:10]:
            articles.append({
                "title": entry.get("title", ""),
                "link": entry.get("link", ""),
                "published": entry.get("published", ""),
                "source": entry.get("source", {}).get("title", "Google News")
            })
        
        return {
            "topic": topic or "general",
            "country": country,
            "count": len(articles),
            "articles": articles,
            "timestamp": time.time()
        }
    except ImportError:
        return {"error": "Install feedparser: pip install feedparser"}
    except Exception as e:
        return {"error": str(e), "topic": topic}


def calculate_tool(expression: str) -> Dict[str, Any]:
    """
    Safely evaluate mathematical expressions.
    Examples: "2 + 2", "sqrt(16)", "sin(pi/2)"
    """
    try:
        import math
        import re
        
        # Only allow safe mathematical operations
        allowed_names = {
            k: v for k, v in math.__dict__.items() if not k.startswith("__")
        }
        allowed_names.update({
            "abs": abs, "round": round, "min": min, "max": max,
            "sum": sum, "pow": pow
        })
        
        # Remove any potentially dangerous characters
        if re.search(r'[;{}()\[\]import\s+exec\s+eval\s+__]', expression):
            # Allow parentheses for math functions, but block other dangerous patterns
            if any(word in expression.lower() for word in ['import', 'exec', 'eval', '__']):
                return {"error": "Expression contains potentially unsafe operations"}
        
        # Evaluate in restricted namespace
        result = eval(expression, {"__builtins__": {}}, allowed_names)
        
        return {
            "expression": expression,
            "result": result,
            "formatted": str(result),
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "expression": expression}


# ===== FILE OPERATIONS =====
def read_file_tool(filepath: str, max_lines: int = 1000) -> Dict[str, Any]:
    """
    Read and analyze various file types (txt, json, csv, md, py, etc.)
    """
    try:
        import os
        
        if not os.path.exists(filepath):
            return {"error": f"File not found: {filepath}"}
        
        file_size = os.path.getsize(filepath)
        file_ext = os.path.splitext(filepath)[1].lower()
        
        # Read text files
        if file_ext in ['.txt', '.md', '.py', '.js', '.html', '.css', '.json', '.xml', '.log']:
            with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()
                content = ''.join(lines[:max_lines])
                
            return {
                "filepath": filepath,
                "type": file_ext[1:],
                "size_bytes": file_size,
                "lines": len(lines),
                "content": content,
                "truncated": len(lines) > max_lines,
                "timestamp": time.time()
            }
        
        # Read JSON
        elif file_ext == '.json':
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return {
                "filepath": filepath,
                "type": "json",
                "size_bytes": file_size,
                "data": data,
                "timestamp": time.time()
            }
        
        # Read CSV
        elif file_ext == '.csv':
            try:
                import csv
                with open(filepath, 'r', encoding='utf-8') as f:
                    reader = csv.DictReader(f)
                    rows = list(reader)[:max_lines]
                return {
                    "filepath": filepath,
                    "type": "csv",
                    "size_bytes": file_size,
                    "rows": len(rows),
                    "data": rows,
                    "columns": list(rows[0].keys()) if rows else [],
                    "timestamp": time.time()
                }
            except ImportError:
                return {"error": "CSV module not available"}
        
        else:
            return {
                "filepath": filepath,
                "type": file_ext[1:],
                "size_bytes": file_size,
                "message": f"Binary or unsupported file type: {file_ext}",
                "timestamp": time.time()
            }
            
    except Exception as e:
        return {"error": str(e), "filepath": filepath}


def write_file_tool(filepath: str, content: str, mode: str = "w") -> Dict[str, Any]:
    """
    Write content to a file. Creates file if it doesn't exist.
    
    Args:
        filepath: Path to file
        content: Content to write
        mode: 'w' (overwrite) or 'a' (append)
    """
    try:
        import os
        
        # Create directory if it doesn't exist
        directory = os.path.dirname(filepath)
        if directory and not os.path.exists(directory):
            os.makedirs(directory)
        
        with open(filepath, mode, encoding='utf-8') as f:
            f.write(content)
        
        file_size = os.path.getsize(filepath)
        
        return {
            "filepath": filepath,
            "mode": mode,
            "size_bytes": file_size,
            "success": True,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "filepath": filepath}


def list_files_tool(directory: str = ".", pattern: str = "*") -> Dict[str, Any]:
    """
    List files in a directory with optional pattern matching.
    
    Args:
        directory: Directory path (default: current directory)
        pattern: Glob pattern (e.g., "*.py", "data/*.csv")
    """
    try:
        import os
        import glob
        
        if not os.path.exists(directory):
            return {"error": f"Directory not found: {directory}"}
        
        search_path = os.path.join(directory, pattern)
        files = glob.glob(search_path)
        
        file_list = []
        for filepath in files[:100]:  # Limit to 100 files
            if os.path.isfile(filepath):
                file_list.append({
                    "name": os.path.basename(filepath),
                    "path": filepath,
                    "size_bytes": os.path.getsize(filepath),
                    "modified": os.path.getmtime(filepath)
                })
        
        return {
            "directory": directory,
            "pattern": pattern,
            "count": len(file_list),
            "files": file_list,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "directory": directory}


def analyze_file_tool(filepath: str) -> Dict[str, Any]:
    """
    Analyze file metadata and provide insights.
    """
    try:
        import os
        from datetime import datetime
        
        if not os.path.exists(filepath):
            return {"error": f"File not found: {filepath}"}
        
        stats = os.stat(filepath)
        file_ext = os.path.splitext(filepath)[1].lower()
        
        # Count lines for text files
        line_count = None
        if file_ext in ['.txt', '.md', '.py', '.js', '.html', '.css', '.json', '.log']:
            try:
                with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
                    line_count = sum(1 for _ in f)
            except:
                pass
        
        return {
            "filepath": filepath,
            "filename": os.path.basename(filepath),
            "extension": file_ext[1:] if file_ext else "none",
            "size_bytes": stats.st_size,
            "size_kb": round(stats.st_size / 1024, 2),
            "size_mb": round(stats.st_size / (1024**2), 2),
            "created": datetime.fromtimestamp(stats.st_ctime).isoformat(),
            "modified": datetime.fromtimestamp(stats.st_mtime).isoformat(),
            "accessed": datetime.fromtimestamp(stats.st_atime).isoformat(),
            "lines": line_count,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e), "filepath": filepath}


# ===== REMINDERS & SCHEDULING =====
_reminders = []

def set_reminder_tool(message: str, when: str, remind_at: Optional[str] = None) -> Dict[str, Any]:
    """
    Set a reminder for later.
    
    Args:
        message: What to remind about
        when: Natural language time ("in 5 minutes", "tomorrow at 9am", "in 2 hours")
        remind_at: ISO timestamp (optional, overrides 'when')
    """
    try:
        from datetime import datetime, timedelta
        
        # Parse natural language time
        if remind_at:
            target_time = datetime.fromisoformat(remind_at)
        else:
            now = datetime.now()
            when_lower = when.lower()
            
            # Simple parsing
            if "minute" in when_lower:
                mins = int(''.join(c for c in when if c.isdigit()) or 5)
                target_time = now + timedelta(minutes=mins)
            elif "hour" in when_lower:
                hours = int(''.join(c for c in when if c.isdigit()) or 1)
                target_time = now + timedelta(hours=hours)
            elif "day" in when_lower or "tomorrow" in when_lower:
                days = int(''.join(c for c in when if c.isdigit()) or 1)
                target_time = now + timedelta(days=days)
            else:
                target_time = now + timedelta(minutes=30)  # Default 30 min
        
        reminder = {
            "id": len(_reminders) + 1,
            "message": message,
            "created_at": datetime.now().isoformat(),
            "remind_at": target_time.isoformat(),
            "status": "pending"
        }
        
        _reminders.append(reminder)
        
        return {
            "success": True,
            "reminder": reminder,
            "message": f"Reminder set for {target_time.strftime('%Y-%m-%d %H:%M')}"
        }
    except Exception as e:
        return {"error": str(e), "message": message}


def list_reminders_tool() -> Dict[str, Any]:
    """List all active reminders"""
    try:
        from datetime import datetime
        
        active = [r for r in _reminders if r["status"] == "pending"]
        
        # Check for due reminders
        now = datetime.now()
        due_reminders = []
        
        for reminder in active:
            remind_time = datetime.fromisoformat(reminder["remind_at"])
            if remind_time <= now:
                reminder["status"] = "triggered"
                due_reminders.append(reminder)
        
        return {
            "total": len(_reminders),
            "active": len(active),
            "due_now": due_reminders,
            "upcoming": [r for r in active if r not in due_reminders],
            "timestamp": time.time()
        }
    except Exception as e:
        return {"error": str(e)}


def clear_reminder_tool(reminder_id: int) -> Dict[str, Any]:
    """Clear/dismiss a specific reminder"""
    try:
        for reminder in _reminders:
            if reminder["id"] == reminder_id:
                reminder["status"] = "cleared"
                return {
                    "success": True,
                    "message": f"Cleared reminder: {reminder['message']}"
                }
        return {"error": f"Reminder {reminder_id} not found"}
    except Exception as e:
        return {"error": str(e)}


