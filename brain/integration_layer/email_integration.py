"""
Email Integration Module for Daniel AI

Provides email capabilities:
- Read emails from Gmail
- Send emails
- Search/filter emails
- Manage inbox

Uses Gmail API for secure access.
"""

import logging
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
import base64
import json

logger = logging.getLogger("email_integration")

# Try to import Gmail API libraries
try:
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    import pickle
    GMAIL_AVAILABLE = True
except ImportError:
    GMAIL_AVAILABLE = False
    logger.warning("Gmail API not installed. Install with: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client")

# Gmail API scopes
SCOPES = [
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send',
    'https://www.googleapis.com/auth/gmail.modify'
]


class EmailClient:
    """Gmail API client for email operations"""
    
    def __init__(self, credentials_path: str = "credentials.json", token_path: str = "token.pickle"):
        self.credentials_path = credentials_path
        self.token_path = token_path
        self.service = None
        self.creds = None
    
    def authenticate(self) -> bool:
        """Authenticate with Gmail API"""
        if not GMAIL_AVAILABLE:
            logger.error("Gmail libraries not available")
            return False
        
        try:
            # Check for existing token
            if os.path.exists(self.token_path):
                with open(self.token_path, 'rb') as token:
                    self.creds = pickle.load(token)
            
            # If no valid credentials, get new ones
            if not self.creds or not self.creds.valid:
                if self.creds and self.creds.expired and self.creds.refresh_token:
                    self.creds.refresh(Request())
                else:
                    if not os.path.exists(self.credentials_path):
                        logger.error(f"Credentials file not found: {self.credentials_path}")
                        return False
                    
                    flow = InstalledAppFlow.from_client_secrets_file(
                        self.credentials_path, SCOPES
                    )
                    self.creds = flow.run_local_server(port=0)
                
                # Save credentials
                with open(self.token_path, 'wb') as token:
                    pickle.dump(self.creds, token)
            
            # Build service
            self.service = build('gmail', 'v1', credentials=self.creds)
            return True
        
        except Exception as e:
            logger.error(f"Authentication failed: {e}")
            return False
    
    def list_emails(self, max_results: int = 10, query: str = "") -> List[Dict[str, Any]]:
        """List emails from inbox"""
        if not self.service:
            if not self.authenticate():
                return []
        
        try:
            results = self.service.users().messages().list(
                userId='me',
                maxResults=max_results,
                q=query
            ).execute()
            
            messages = results.get('messages', [])
            
            email_list = []
            for msg in messages:
                email_data = self.get_email(msg['id'])
                if email_data:
                    email_list.append(email_data)
            
            return email_list
        
        except Exception as e:
            logger.error(f"Error listing emails: {e}")
            return []
    
    def get_email(self, message_id: str) -> Optional[Dict[str, Any]]:
        """Get email details by ID"""
        if not self.service:
            return None
        
        try:
            message = self.service.users().messages().get(
                userId='me',
                id=message_id,
                format='full'
            ).execute()
            
            headers = message['payload']['headers']
            subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No Subject')
            from_email = next((h['value'] for h in headers if h['name'] == 'From'), 'Unknown')
            date = next((h['value'] for h in headers if h['name'] == 'Date'), 'Unknown')
            
            # Get email body
            body = ""
            if 'parts' in message['payload']:
                for part in message['payload']['parts']:
                    if part['mimeType'] == 'text/plain':
                        body = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8')
                        break
            elif 'body' in message['payload'] and 'data' in message['payload']['body']:
                body = base64.urlsafe_b64decode(message['payload']['body']['data']).decode('utf-8')
            
            return {
                'id': message_id,
                'subject': subject,
                'from': from_email,
                'date': date,
                'snippet': message.get('snippet', ''),
                'body': body[:1000],  # Limit body length
                'labels': message.get('labelIds', [])
            }
        
        except Exception as e:
            logger.error(f"Error getting email: {e}")
            return None
    
    def send_email(self, to: str, subject: str, body: str, html: bool = False) -> Dict[str, Any]:
        """Send an email"""
        if not self.service:
            if not self.authenticate():
                return {"error": "Authentication failed"}
        
        try:
            if html:
                message = MIMEMultipart('alternative')
                message.attach(MIMEText(body, 'html'))
            else:
                message = MIMEText(body)
            
            message['to'] = to
            message['subject'] = subject
            
            raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
            
            sent_message = self.service.users().messages().send(
                userId='me',
                body={'raw': raw}
            ).execute()
            
            return {
                'message_id': sent_message['id'],
                'to': to,
                'subject': subject,
                'success': True
            }
        
        except Exception as e:
            logger.error(f"Error sending email: {e}")
            return {"error": str(e)}


# Standalone tool functions

def read_emails_tool(max_emails: int = 10, search_query: str = "") -> Dict[str, Any]:
    """
    Read emails from Gmail inbox
    
    Args:
        max_emails: Maximum number of emails to retrieve
        search_query: Gmail search query (e.g., "from:someone@example.com", "is:unread")
    
    Returns:
        Dict with email list and metadata
    """
    if not GMAIL_AVAILABLE:
        return {
            "error": "Gmail API not installed",
            "install_command": "pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client",
            "setup_guide": "https://developers.google.com/gmail/api/quickstart/python"
        }
    
    try:
        client = EmailClient()
        emails = client.list_emails(max_results=max_emails, query=search_query)
        
        return {
            "count": len(emails),
            "emails": emails,
            "search_query": search_query,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        return {"error": str(e)}


def send_email_tool(to: str, subject: str, body: str, html: bool = False) -> Dict[str, Any]:
    """
    Send an email via Gmail
    
    Args:
        to: Recipient email address
        subject: Email subject
        body: Email body (text or HTML)
        html: Whether body is HTML
    
    Returns:
        Dict with send result
    """
    if not GMAIL_AVAILABLE:
        return {"error": "Gmail API not installed"}
    
    try:
        client = EmailClient()
        result = client.send_email(to, subject, body, html)
        result["timestamp"] = datetime.now().isoformat()
        return result
    
    except Exception as e:
        return {"error": str(e)}


def search_emails_tool(query: str, max_results: int = 20) -> Dict[str, Any]:
    """
    Search emails with Gmail query syntax
    
    Args:
        query: Gmail search query
               Examples: "from:user@example.com", "subject:meeting", "is:unread", "has:attachment"
        max_results: Maximum results to return
    
    Returns:
        Dict with matching emails
    """
    if not GMAIL_AVAILABLE:
        return {"error": "Gmail API not installed"}
    
    try:
        client = EmailClient()
        emails = client.list_emails(max_results=max_results, query=query)
        
        return {
            "query": query,
            "count": len(emails),
            "emails": emails,
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        return {"error": str(e)}


def summarize_inbox_tool() -> Dict[str, Any]:
    """
    Get inbox summary statistics
    
    Returns:
        Dict with inbox stats
    """
    if not GMAIL_AVAILABLE:
        return {"error": "Gmail API not installed"}
    
    try:
        client = EmailClient()
        if not client.authenticate():
            return {"error": "Authentication failed"}
        
        # Get various email counts
        unread = client.service.users().messages().list(
            userId='me', q='is:unread'
        ).execute()
        
        starred = client.service.users().messages().list(
            userId='me', q='is:starred'
        ).execute()
        
        recent = client.service.users().messages().list(
            userId='me', maxResults=100
        ).execute()
        
        return {
            "unread_count": unread.get('resultSizeEstimate', 0),
            "starred_count": starred.get('resultSizeEstimate', 0),
            "total_recent": recent.get('resultSizeEstimate', 0),
            "timestamp": datetime.now().isoformat()
        }
    
    except Exception as e:
        return {"error": str(e)}


# Setup helper
def setup_gmail_credentials():
    """
    Instructions for setting up Gmail API credentials
    """
    return """
    Gmail API Setup Instructions:
    
    1. Go to https://console.cloud.google.com/
    2. Create a new project or select existing
    3. Enable Gmail API
    4. Create OAuth 2.0 credentials (Desktop app)
    5. Download credentials.json to project root
    6. Run: pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
    7. First email operation will open browser for authorization
    8. Token saved to token.pickle for future use
    
    Required Scopes:
    - gmail.readonly (read emails)
    - gmail.send (send emails)
    - gmail.modify (labels, archive, etc.)
    """


def is_email_available() -> bool:
    """Check if email integration is available"""
    return GMAIL_AVAILABLE
