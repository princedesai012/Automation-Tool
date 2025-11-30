from scraper import GoogleMapsScraper
from whatsapp import process_leads
import pandas as pd
import os
import asyncio

async def main():
    print("=== Google Maps Lead Scraper & WhatsApp Automation ===\n")
    
    # Step 1: Get search query from user
    search_query = input("Enter your search term (e.g., 'CA in Surat'): ")
    
    # Step 2: Scrape Google Maps
    print("\nStarting Google Maps scraping...")
    scraper = None
    try:
        # Initialize the scraper with headless=False to see the browser
        scraper = GoogleMapsScraper(headless=False)
        await scraper.initialize()  # Initialize the browser and page
        
        # Scrape the results
        results = await scraper.scrape(search_query)
        
        if results:
            print(f"\nFound {len(results)} businesses!")
            # Save results to CSV
            df = pd.DataFrame(results)
            # Ensure we have the correct column names
            if 'name' in df.columns and 'phone' in df.columns and 'address' in df.columns:
                df = df.rename(columns={
                    'name': 'Name',
                    'phone': 'Phone',
                    'address': 'Address'
                })
            df.to_csv('leads.csv', index=False)
            print("Results saved to leads.csv")
            
            # Show preview of the data
            print("\nSample of the data collected:")
            print(df[['Name', 'Phone']].head())
            
            # Ask if user wants to send WhatsApp messages
            send_messages = input("\nWould you like to send WhatsApp messages to these leads? (y/n): ").strip().lower()
            
            if send_messages == 'y':
                print("\n=== Starting WhatsApp Automation ===")
                print("Please make sure you are logged into WhatsApp Web in your default browser.")
                input("Press Enter when you're ready to continue...")
                
                # Process leads and send messages
                process_leads('leads.csv')
        else:
            print("No results found. Please try a different search term.")
            
    except Exception as e:
        print(f"An error occurred: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        if scraper:
            await scraper.close()
        print("\n=== Process completed ===")

if __name__ == "__main__":
    asyncio.run(main())
