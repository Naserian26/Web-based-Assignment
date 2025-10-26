# test_email.py
import os
from flask_mail import Mail, Message
from flask import Flask
from dotenv import load_dotenv # <-- 1. Import this

# --- 2. Add this line to load the .env file ---
load_dotenv()

# Create a minimal Flask app just for testing
app = Flask(__name__)

# Load the same configuration from your .env file
app.config["MAIL_SERVER"] = os.getenv("MAIL_SERVER")
app.config["MAIL_PORT"] = int(os.getenv("MAIL_PORT"))
app.config["MAIL_USE_TLS"] = os.getenv("MAIL_USE_TLS") == 'True'
app.config["MAIL_USERNAME"] = os.getenv("MAIL_USERNAME")
app.config["MAIL_PASSWORD"] = os.getenv("MAIL_PASSWORD")

# Initialize Mail
mail = Mail(app)

# Create the email
recipient_email = input("Enter the email address to send a test to: ")
msg = Message(
    'Test Email from Flask',
    sender=app.config['MAIL_USERNAME'],
    recipients=[recipient_email]
)
msg.body = 'This is a test email to verify your configuration is working.'

# Send the email
with app.app_context():
    try:
        mail.send(msg)
        print(f"\nSUCCESS: Email sent to {recipient_email}!")
    except Exception as e:
        print(f"\nFAILURE: Could not send email.")
        print(f"Error: {e}")
