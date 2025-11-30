import pandas as pd
import pywhatkit as pwk
import time
from datetime import datetime, timedelta
import os

class WhatsAppMessenger:
    def __init__(self):
        # Ensure the web browser is open and logged into WhatsApp Web
        print("Please make sure you are logged into WhatsApp Web in your default browser.")
        print("The script will wait for 30 seconds for you to log in if needed.")
        time.sleep(30)  # Give user time to log in

    def send_message(self, phone, message, wait_time=15):
            
        # Convert to string and remove any non-digit characters except leading +
        phone_str = str(phone).strip()
        
        # Remove any non-digit characters except leading +
        if phone_str.startswith('+'):
            # Keep the + and digits after it
            cleaned = '+' + ''.join(c for c in phone_str[1:] if c.isdigit())
        else:
            # Remove all non-digit characters
            cleaned = ''.join(c for c in phone_str if c.isdigit())
            
            # If it's a 10-digit number, assume it's an Indian number
            if len(cleaned) == 10:
                cleaned = f"+91{cleaned}"
            # If it's 12 digits, it might be missing the +
            elif len(cleaned) == 12 and cleaned.startswith('91'):
                cleaned = f"+{cleaned}"
            # If it's 11 digits and starts with 0, remove the 0 and add +91
            elif len(cleaned) == 11 and cleaned.startswith('0'):
                cleaned = f"+91{cleaned[1:]}"
            # If it's 13 digits, it might be a valid international number missing the +
            elif len(cleaned) >= 10:
                cleaned = f"+{cleaned}"
        
        # Final validation: should start with + and have at least 10 digits (including country code)
        if not cleaned.startswith('+') or len(''.join(c for c in cleaned if c.isdigit())) < 10:
            return None
            
        return cleaned
    
    def send_message(self, phone, message, wait_time=15, tab_close=True):
        """Send a WhatsApp message to a phone number"""
        try:
            # Get current time
            now = datetime.now()
            
            # Add a small delay to ensure the previous message is sent
            send_time = now + timedelta(seconds=5)
            
            # Send the message
            pwk.sendwhatmsg(
                phone_no=phone,
                message=message,
                time_hour=send_time.hour,
                time_min=send_time.minute + 1,  # Add 1 minute to current time
                wait_time=wait_time,
                tab_close=tab_close
            )
            
            print(f"Message scheduled for {phone}")
            return True
            
        except Exception as e:
            print(f"Failed to send message to {phone}: {str(e)}")
            return False

def process_leads(csv_file):
    """Process leads from CSV and send WhatsApp messages"""
    try:
        # Read the CSV file
        df = pd.read_csv(csv_file)
        
        # Filter out rows with missing phone numbers
        df = df.dropna(subset=['Phone'])
        
        # Initialize WhatsApp messenger
        whatsapp = WhatsAppMessenger()
        
        # Process each lead
        for index, row in df.iterrows():
            name = str(row.get('Name', '')).strip()
            phone = row.get('Phone', '')
            
            if not name or name.lower() == 'nan' or pd.isna(phone) or not str(phone).strip():
                print(f"Skipping row {index + 1}: Missing name or phone number")
                continue
            
            # Clean the phone number
            cleaned_phone = whatsapp.clean_phone_number(phone)
            if not cleaned_phone:
                print(f"Skipping {name}: Invalid phone number format: {phone}")
                continue
            
            # Create personalized message
            message = f"Hello {name}, I found your business on Google Maps. Are you interested in Lead Generation services?"
            
            # Send the message
            print(f"\n--- Processing {index + 1}/{len(df)} ---")
            print(f"Name: {name}")
            print(f"Original phone: {phone}")
            print(f"Cleaned phone: {cleaned_phone}")
            print("Sending message...")
            
            success = whatsapp.send_message(
                phone=cleaned_phone,
                message=message
            )
            
            if success:
                print(f" Successfully scheduled message for {name}")
            else:
                print(f" Failed to send message to {name}")
            
            # Add a longer delay between messages to avoid being blocked
            print("Waiting 20 seconds before next message...")
            time.sleep(20)
    
    except Exception as e:
        print(f"An error occurred: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    process_leads("leads.csv")
