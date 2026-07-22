import os
import smtplib
import base64
import json
import urllib.request
import urllib.parse
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

def get_oauth2_access_token(client_id, client_secret, refresh_token):
    params = {
        'client_id': client_id,
        'client_secret': client_secret,
        'refresh_token': refresh_token,
        'grant_type': 'refresh_token'
    }
    data = urllib.parse.urlencode(params).encode('utf-8')
    req = urllib.request.Request('https://oauth2.googleapis.com/token', data=data)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            res_data = json.loads(response.read().decode('utf-8'))
            return res_data.get('access_token')
    except Exception as e:
        print("[Security/Mail] Failed to refresh OAuth2 token:", e)
        return None

def send_email_oauth2(to_email, subject, body_text, body_html=None):
    client_id = os.environ.get('MAIL_OAUTH2_CLIENT_ID')
    client_secret = os.environ.get('MAIL_OAUTH2_CLIENT_SECRET')
    refresh_token = os.environ.get('MAIL_OAUTH2_REFRESH_TOKEN')
    sender = os.environ.get('MAIL_SENDER')
    
    # Check if we are running in local mode (missing configurations) or production (fully configured)
    if not (client_id and client_secret and refresh_token and sender):
        # Local development fallback: Log the email securely to console/logs without throwing exception
        print("\n" + "="*80)
        print("[Local Development Mail Fallback] (OAuth2 credentials missing from .env)")
        print(f"To: {to_email}")
        print(f"Subject: {subject}")
        print(f"Body: {body_text}")
        print("="*80 + "\n")
        return False

    # Production Mode: Refresh access token and authenticate via XOAUTH2
    access_token = get_oauth2_access_token(client_id, client_secret, refresh_token)
    if not access_token:
        print("[Security/Mail] Could not obtain OAuth2 access token.")
        return False
        
    try:
        # Construct MIME Message
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = sender
        msg['To'] = to_email
        
        msg.attach(MIMEText(body_text, 'plain', 'utf-8'))
        if body_html:
            msg.attach(MIMEText(body_html, 'html', 'utf-8'))
            
        # Connect to Google SMTP TLS server
        server = smtplib.SMTP('smtp.gmail.com', 587, timeout=15)
        server.ehlo()
        server.starttls()
        server.ehlo()
        
        # Build XOAUTH2 auth payload
        auth_payload = f"user={sender}\x01auth=Bearer {access_token}\x01\x01"
        auth_payload_b64 = base64.b64encode(auth_payload.encode('utf-8')).decode('utf-8')
        
        code, resp = server.docmd('AUTH', 'XOAUTH2 ' + auth_payload_b64)
        if code != 235:
            print(f"[Security/Mail] XOAUTH2 Auth failure: {code} {resp}")
            server.quit()
            return False
            
        server.sendmail(sender, [to_email], msg.as_string())
        server.quit()
        print(f"[Security/Mail] Production email sent successfully to {to_email}.")
        return True
    except Exception as e:
        print(f"[Security/Mail] Failed to send email via SMTP: {e}")
        return False
