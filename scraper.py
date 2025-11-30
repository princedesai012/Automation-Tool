from playwright.async_api import async_playwright
import asyncio
import pandas as pd
import re
import random
import time

class GoogleMapsScraper:
    def __init__(self, headless=False):
        self.headless = headless
        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None
    
    async def initialize(self):
        """Initialize the browser and page asynchronously"""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(headless=self.headless)
        self.context = await self.browser.new_context()
        self.page = await self.context.new_page()
    
    async def close(self):
        """Close the browser and cleanup resources"""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
    
    async def scroll_page(self, scroll_pause_time=2, max_scrolls=15):
        """Scroll the page to load more results with better detection"""
        last_height = 0
        same_height_count = 0
        scrolls = 0
        
        while scrolls < max_scrolls:
            # Scroll to bottom of the results container or page
            scroll_script = """
                const container = document.querySelector('div[role="feed"], div.section-layout, div[role="main"]') || document.documentElement;
                container.scrollTop = container.scrollHeight;
                return container.scrollHeight;
            """
            
            # Execute scroll and get new height
            new_height = await self.page.evaluate(scroll_script)
            
            # Add some randomness to the delay
            await asyncio.sleep(scroll_pause_time + random.uniform(0.5, 1.5))
            
            # Check if we've reached the end
            if new_height == last_height:
                same_height_count += 1
                if same_height_count >= 3:  # If height hasn't changed for 3 scrolls
                    # Try clicking "More results" button if it exists
                    more_results = await self.page.query_selector('button[jsaction*="pane.pagination"]')
                    if more_results:
                        try:
                            await more_results.click()
                            await asyncio.sleep(2)
                            same_height_count = 0
                            continue
                        except:
                            pass
                    else:
                        break  # No more results to load
            else:
                same_height_count = 0
            
            last_height = new_height
            scrolls += 1
            
            # Print progress
            results_count = len(await self.page.query_selector_all('div[role="article"]'))
            print(f"Scrolled {scrolls}/{max_scrolls} times, found {results_count} results")
            
            # Add random scrolling to prevent detection
            if scrolls % 3 == 0:  # Every 3rd scroll, scroll a random amount
                random_scroll = f"window.scrollBy(0, -{random.randint(100, 300)});"
                await self.page.evaluate(random_scroll)
                await asyncio.sleep(0.5)
    
    def extract_phone_number(self, text):
        """Extract and standardize phone number from text"""
        if not text:
            return ''
        
        # Convert to string in case it's not
        text = str(text).strip()
        
        # Common patterns to remove
        patterns_to_remove = [
            r'\b(?:phone|tel|telephone|call|mobile|whatsapp|wa|number|no\.?|#)[:\s-]*',
            r'[\s\-\(\)\.]',
            r'\b(?:ext|extension|xtn)\.?\s*\d*',
            r'[^\d+]'
        ]
        
        # Clean the text
        cleaned = text.lower()
        for pattern in patterns_to_remove:
            cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE)
        
        # Extract potential phone numbers (sequences of 6+ digits, possibly with +)
        phone_matches = re.findall(r'(?:\+?\d[\d\-\(\)\s]{6,}\d)', text)
        
        if not phone_matches and len(cleaned) >= 6 and sum(c.isdigit() for c in cleaned) >= 6:
            # If no matches but we have enough digits, use the cleaned version
            phone_matches = [cleaned]
        
        if not phone_matches:
            return ''
        
        # Process all found numbers and return the best one
        best_number = ''
        best_score = 0
        
        for potential in phone_matches:
            # Clean the potential number
            number = re.sub(r'[^\d+]', '', potential)
            
            # Skip if too short
            if len(number) < 6:
                continue
                
            # Score based on length and format
            score = len(number)
            
            # Bonus points for international format
            if number.startswith('+') or (len(number) >= 10 and number.startswith(('91', '1', '44', '81'))):
                score += 5
                
            # Bonus for common Indian mobile prefixes
            if re.match(r'^\+?91?[6789]\d{9}$', number):
                score += 10
            
            # Update best number if this one scores higher
            if score > best_score:
                best_number = number
                best_score = score
        
        if not best_number:
            return ''
        
        # Standardize the format
        # Remove leading zeros if present after country code
        if best_number.startswith('+91'):
            best_number = '+91' + best_number[3:].lstrip('0')
        elif best_number.startswith('91'):
            best_number = '+91' + best_number[2:].lstrip('0')
        elif best_number.startswith('0'):
            best_number = '+91' + best_number[1:]
        elif len(best_number) == 10 and best_number[0] in '6789':
            best_number = '+91' + best_number
        
        # Final validation for Indian numbers
        if best_number.startswith('+91') and len(best_number) == 13:
            return best_number
        elif best_number.startswith('+') and len(best_number) > 6:  # International number
            return best_number
        elif len(best_number) >= 10:  # Local number with area code
            return best_number
            
        return ''

    async def get_phone_number(self, card):
        """Try to extract phone number by clicking on potential phone buttons"""
        try:
            # First try to find a phone button with a tooltip
            phone_button = await card.query_selector('button[data-tooltip*="phone" i], button[data-tooltip*="call" i]')
            
            if phone_button:
                # Get the tooltip text which might contain the phone number
                tooltip = await phone_button.get_attribute('data-tooltip') or ''
                phone = self.extract_phone_number(tooltip)
                if phone:
                    return phone
                
                # If no number in tooltip, click the button to reveal the number
                await phone_button.click()
                await self.page.wait_for_timeout(1000)  # Wait for any animations
                
                # Look for the revealed phone number
                phone_element = await self.page.query_selector('div[role="dialog"] a[href^="tel:"]')
                if phone_element:
                    phone = await phone_element.inner_text()
                    return self.extract_phone_number(phone)
            
            # Fallback: look for any button with a phone number
            buttons = await card.query_selector_all('button')
            for button in buttons:
                text = await button.inner_text()
                if self.extract_phone_number(text):
                    return self.extract_phone_number(text)
            
            return ''
        except Exception as e:
            print(f"Error extracting phone number: {str(e)}")
            return ''

    async def extract_business_data(self, card):
        """Extract business data from a card"""
        try:
            # Get the card's HTML to extract data directly
            try:
                card_html = await card.inner_html()
            except Exception as e:
                print(f"Error getting card HTML: {str(e)}")
                return None
            
            # Extract name using multiple possible patterns
            name = ''
            name_patterns = [
                r'<div[^>]*?fontHeadlineSmall[^>]*>(.*?)</div>',
                r'<h3[^>]*>(.*?)</h3>',
                r'<div[^>]*?fontDisplaySmall[^>]*>(.*?)</div>',
                r'<div[^>]*?fontHeadlineMedium[^>]*>(.*?)</div>'
            ]
            
            for pattern in name_patterns:
                name_match = re.search(pattern, card_html, re.DOTALL | re.IGNORECASE)
                if name_match:
                    name = re.sub(r'<[^>]+>', '', name_match.group(1)).strip()
                    if name and name.lower() != 'results':
                        break
            
            if not name or name.lower() == 'results':
                return None
                
            # Extract address with multiple patterns
            address = ''
            address_patterns = [
                r'<div[^>]*?fontBodyMedium[^>]*>\s*<div[^>]*>(.*?)</div>',
                r'<div[^>]*?address[^>]*>(.*?)</div>',
                r'<div[^>]*?location[^>]*>(.*?)</div>',
                r'<div[^>]*?address[^>]*>\s*<div[^>]*>(.*?)</div>',
                r'<div[^>]*?location[^>]*>\s*<div[^>]*>(.*?)</div>'
            ]
            
            for pattern in address_patterns:
                address_match = re.search(pattern, card_html, re.DOTALL | re.IGNORECASE)
                if address_match:
                    address = re.sub(r'<[^>]+>', ' ', address_match.group(1)).strip()
                    address = re.sub(r'\s+', ' ', address).strip()
                    if address:
                        break
            
            # Try to find phone number in the card HTML using multiple patterns
            phone = ''
            phone_patterns = [
                r'(?:\+?[\d\s\-\(\)]{8,})',  # Standard phone number pattern
                r'tel:([\d\+\-\s\(\)]+)',    # tel: links
                r'phone[^>]*>([\d\+\-\s\(\)]+)<',  # Phone in button text
                r'call[^>]*>([\d\+\-\s\(\)]+)<',   # Call in button text
                r'\+?\d[\d\s\-\(\)]{7,}\d'  # More permissive pattern
            ]
            
            for pattern in phone_patterns:
                phone_match = re.search(pattern, card_html, re.IGNORECASE)
                if phone_match:
                    phone = self.extract_phone_number(phone_match.group(1) if phone_match.lastindex else phone_match.group(0))
                    if phone:
                        break
            
            # If no phone found, try to find a phone button
            if not phone:
                try:
                    # Save current URL in case we need to go back
                    current_url = self.page.url
                    
                    # Look for phone button in the card
                    phone_button = await card.query_selector('button[data-tooltip*="phone" i], '
                                                         'button[data-tooltip*="call" i], '
                                                         'button[aria-label*="phone" i], '
                                                         'button[aria-label*="call" i]')
                    
                    if phone_button:
                        # First try to get phone from tooltip/aria-label
                        tooltip = await phone_button.get_attribute('data-tooltip') or ''
                        aria_label = await phone_button.get_attribute('aria-label') or ''
                        phone = self.extract_phone_number(f"{tooltip} {aria_label}")
                        
                        # If still no phone, click the button
                        if not phone:
                            await phone_button.click()
                            await asyncio.sleep(1)  # Wait for dialog
                            
                            # Look for phone in dialog
                            phone_element = await self.page.query_selector('div[role="dialog"] a[href^="tel:"]')
                            if phone_element:
                                phone_text = await phone_element.inner_text()
                                phone = self.extract_phone_number(phone_text)
                            
                            # Close any open dialogs
                            close_buttons = await self.page.query_selector_all('button[aria-label*="Close"], button[aria-label*="close"]')
                            for btn in close_buttons:
                                try:
                                    await btn.click()
                                    await asyncio.sleep(0.5)
                                    break  # Just click the first one
                                except:
                                    pass
                    
                    # If we navigated away, go back
                    if current_url != self.page.url:
                        await self.page.goto(current_url)
                        await asyncio.sleep(1)
                        
                except Exception as e:
                    print(f"Error extracting phone from button: {str(e)}")
            
            # If we still don't have a phone, try opening the details panel
            if not phone:
                try:
                    # Save current URL
                    current_url = self.page.url
                    
                    # Click the card to open details
                    await card.click()
                    await asyncio.sleep(2)  # Wait for details to load
                    
                    # Try to find phone in the details panel
                    try:
                        phone_button = await self.page.wait_for_selector(
                            'button[data-tooltip*="phone" i], '
                            'button[data-tooltip*="call" i], '
                            'button[aria-label*="phone" i], '
                            'button[aria-label*="call" i]',
                            timeout=3000
                        )
                        
                        if phone_button:
                            tooltip = await phone_button.get_attribute('data-tooltip') or ''
                            aria_label = await phone_button.get_attribute('aria-label') or ''
                            phone = self.extract_phone_number(f"{tooltip} {aria_label}")
                            
                            if not phone:
                                await phone_button.click()
                                await asyncio.sleep(1)
                                
                                phone_element = await self.page.query_selector('div[role="dialog"] a[href^="tel:"]')
                                if phone_element:
                                    phone_text = await phone_element.inner_text()
                                    phone = self.extract_phone_number(phone_text)
                    except:
                        pass  # Continue even if we can't find a phone button
                    
                    # Close the details panel
                    back_buttons = await self.page.query_selector_all('button[aria-label*="Back"], button[aria-label*="back"]')
                    if back_buttons:
                        try:
                            await back_buttons[0].click()
                            await asyncio.sleep(1)
                        except:
                            # If back button doesn't work, try to go back to the original URL
                            if current_url != self.page.url:
                                await self.page.goto(current_url)
                                await asyncio.sleep(1)
                    
                except Exception as e:
                    print(f"Error in details panel: {str(e)}")
                    # Try to go back to results if we're not there
                    if 'maps.google.com' in self.page.url and 'search/' in self.page.url:
                        pass  # We're still on the results page
                    else:
                        try:
                            await self.page.go_back()
                            await asyncio.sleep(1)
                        except:
                            pass  # Give up if we can't go back
            
            return {
                'name': name,
                'address': address,
                'phone': phone or ''
            }
            
        except Exception as e:
            print(f"Error extracting business data: {str(e)}")
            return None

    async def scrape(self, search_query, max_results=10):
        try:
            # Initialize the browser if not already done
            if not self.page:
                await self.initialize()
                
            print(f"Searching for: {search_query}")
            
            # Set timeouts
            self.page.set_default_navigation_timeout(90000)  # 90 seconds for navigation
            self.page.set_default_timeout(30000)  # 30 seconds for other operations
            
            # Go to Google Maps with retry logic
            max_retries = 3
            for attempt in range(max_retries):
                try:
                    await self.page.goto('https://www.google.com/maps', wait_until='domcontentloaded', timeout=60000)
                    break
                except Exception as e:
                    if attempt == max_retries - 1:
                        raise
                    print(f"Navigation attempt {attempt + 1} failed, retrying...")
                    await asyncio.sleep(2)
            
            # Accept cookies if the popup appears
            try:
                cookie_buttons = [
                    'button:has-text("I agree")',
                    'button:has-text("Accept all")',
                    'button:has-text("I agree") >> visible=true',
                    'button:has-text("Accept all") >> visible=true',
                    'button:has-text(/^Accept$/i)'
                ]
                
                for selector in cookie_buttons:
                    try:
                        button = await self.page.wait_for_selector(selector, timeout=3000)
                        if button:
                            await button.click()
                            print("Accepted cookies")
                            await asyncio.sleep(1)
                            break
                    except:
                        continue
            except Exception as e:
                print("No cookie consent dialog found or could not click it")
            
            # Wait for search box and enter query
            print("Waiting for search box...")
            try:
                search_box = await self.page.wait_for_selector('input#searchboxinput', timeout=15000)
                
                # Clear the search box
                await search_box.click(click_count=3)  # Select all text
                await search_box.press('Backspace')
                
                # Type the search query with random delays
                for char in search_query:
                    await search_box.type(char, delay=random.uniform(50, 150))  # Random delay between 50-150ms
                    await asyncio.sleep(random.uniform(0.05, 0.15))  # Add some randomness
                
                # Press Enter and wait for results
                await search_box.press('Enter')
                
            except Exception as e:
                print(f"Error with search box: {str(e)}")
                # Try to recover by reloading and trying again
                await self.page.reload(wait_until='domcontentloaded')
                search_box = await self.page.wait_for_selector('input#searchboxinput', timeout=10000)
                await search_box.fill(search_query)
                await search_box.press('Enter')
            
            # Wait for results to load with multiple possible selectors
            print("Waiting for results to load...")
            result_selectors = [
                'div[role="feed"]',
                'div[role="main"]',
                'div.section-result',
                'div.section-result-content',
                'div[jsaction*="mouseover"]'
            ]
            
            # Try each selector with a short timeout
            results_loaded = False
            for selector in result_selectors:
                try:
                    await self.page.wait_for_selector(selector, timeout=3000)
                    results_loaded = True
                    print(f"Found results using selector: {selector}")
                    break
                except:
                    continue
            
            if not results_loaded:
                print("Warning: Could not detect results with any selector")
            
            # Extra wait for results to stabilize
            await asyncio.sleep(3)
            
            # Scroll to load more results with better detection
            last_count = 0
            same_count = 0
            max_scroll_attempts = 15  # Increased from 10 to 15
            scroll_delay = 2  # seconds
            
            print("Loading more results...")
            
            for attempt in range(1, max_scroll_attempts + 1):
                try:
                    # Get current count of business cards
                    current_count = len(await self.page.query_selector_all('div[role="article"]'))
                    print(f"Scroll attempt {attempt}/{max_scroll_attempts}: Found {current_count} results")
                    
                    # Check if we have enough results
                    if current_count >= max_results:
                        print(f"Reached target of {max_results} results. Stopping scroll.")
                        break
                    
                    # Scroll to bottom of the list with different methods
                    scroll_scripts = [
                        # Standard scroll
                        'window.scrollTo(0, document.body.scrollHeight)',
                        # Scroll the results container if it exists
                        '''() => {
                            const list = document.querySelector('div[role="feed"], div.section-layout, div[role="main"]');
                            if (list) list.scrollTop = list.scrollHeight;
                            return list ? list.scrollHeight : 0;
                        }''',
                        # Smooth scroll
                        'window.scrollBy(0, window.innerHeight)',
                        # Scroll to bottom
                        'window.scrollTo(0, 1000000)'
                    ]
                    
                    # Try different scroll methods
                    for script in scroll_scripts:
                        try:
                            await self.page.evaluate(script)
                            await asyncio.sleep(0.5)  # Small delay between scrolls
                        except:
                            continue
                    
                    # Random delay to mimic human behavior
                    await asyncio.sleep(scroll_delay + random.uniform(-0.5, 1.5))
                    
                    # Check for "Show more results" button and click it if found
                    try:
                        more_results_button = await self.page.query_selector('button[jsaction="pane.paginationSection.moreResults"]')
                        if more_results_button and await more_results_button.is_visible():
                            await more_results_button.click()
                            print("Clicked 'More results' button")
                            await asyncio.sleep(2)  # Wait for more results to load
                    except:
                        pass
                    
                    # Check if we have any loading indicators
                    try:
                        loading_indicators = await self.page.query_selector_all('.section-loading, .loading, [aria-busy="true"]')
                        if loading_indicators and len(loading_indicators) > 0:
                            print("Waiting for loading to complete...")
                            await asyncio.sleep(3)  # Extra wait for loading to complete
                    except:
                        pass
                    
                    # Get new count after scrolling
                    new_count = len(await self.page.query_selector_all('div[role="article"]'))
                    
                    # Check if we got new results
                    if new_count > current_count:
                        print(f"Found {new_count - current_count} new results")
                        same_count = 0
                        last_count = new_count
                    else:
                        same_count += 1
                        print(f"No new results ({same_count}/3)")
                        
                        # If no new results after 3 attempts, try to scroll more aggressively
                        if same_count >= 3:
                            print("No new results after multiple attempts. Trying to scroll more...")
                            await self.page.evaluate('window.scrollBy(0, 1000)')
                            await asyncio.sleep(1)
                            
                            # Try to find and click any "Load more" or "Show more" buttons
                            load_more_selectors = [
                                'button:has-text("Load more")',
                                'button:has-text("Show more")',
                                'div[role="button"]:has-text("More")'
                            ]
                            
                            for selector in load_more_selectors:
                                try:
                                    button = await self.page.query_selector(selector)
                                    if button and await button.is_visible():
                                        await button.click()
                                        print(f"Clicked '{selector}' button")
                                        await asyncio.sleep(3)  # Wait for more results to load
                                        break
                                except:
                                    continue
                    
                    # If we've tried many times with no new results, give up
                    if same_count >= 5:  # Increased from 3 to 5
                        print("No more results loading after multiple attempts. Stopping scroll.")
                        break
                        
                except Exception as e:
                    print(f"Error during scrolling: {str(e)}")
                    # Try to recover by scrolling to a safe position
                    await self.page.evaluate('window.scrollTo(0, 0)')
                    await asyncio.sleep(1)
            
            # Get all business cards with retry logic
            print("Extracting business information...")
            max_retries = 3
            business_cards = []
            
            for attempt in range(max_retries):
                try:
                    # Wait for at least one business card to be present
                    await self.page.wait_for_selector('div[role="article"]', timeout=10000)
                    business_cards = await self.page.query_selector_all('div[role="article"]')
                    
                    if business_cards:
                        print(f"Found {len(business_cards)} business cards")
                        break
                    
                    if attempt == max_retries - 1:
                        print("No business cards found after multiple attempts")
                        return []
                        
                except Exception as e:
                    print(f"Attempt {attempt + 1} to find business cards failed: {str(e)}")
                    if attempt == max_retries - 1:
                        print("Giving up on finding business cards")
                        return []
                    await asyncio.sleep(2)
            
            # Process each business card with error handling
            results = []
            processed_count = 0
            
            for i, card in enumerate(business_cards[:max_results], 1):
                try:
                    print(f"\nProcessing business {i}/{min(len(business_cards), max_results)}")
                    
                    # Scroll the card into view
                    try:
                        await card.scroll_into_view_if_needed()
                        await asyncio.sleep(0.5)  # Small delay for any lazy loading
                    except Exception as e:
                        print(f"  Couldn't scroll to card {i}: {str(e)}")
                    
                    # Extract business data with retry
                    business_data = None
                    for attempt in range(2):  # Try twice
                        try:
                            business_data = await self.extract_business_data(card)
                            if business_data and business_data.get('name'):
                                break
                        except Exception as e:
                            print(f"  Attempt {attempt + 1} failed for card {i}: {str(e)}")
                            await asyncio.sleep(1)
                    
                    if business_data and business_data.get('name'):
                        results.append({
                            'Name': business_data['name'],
                            'Phone': business_data.get('phone', ''),
                            'Address': business_data.get('address', '')
                        })
                        processed_count += 1
                        print(f"  ✓ Added: {business_data['name']}")
                        if business_data.get('phone'):
                            print(f"    Phone: {business_data['phone']}")
                    else:
                        print(f"  ✗ Could not extract data for business {i}")
                    
                    # Small delay between processing cards
                    await asyncio.sleep(1)
                    
                except Exception as e:
                    print(f"Error processing business {i}: {str(e)}")
                    # Take a screenshot for debugging
                    try:
                        await self.page.screenshot(path=f'error_business_{i}.png')
                    except:
                        pass
                    continue
                    
            return results
            
        except Exception as e:
            print(f"An error occurred: {str(e)}")
            return []
        
    async def close(self):
        """Close the browser and cleanup resources"""
        try:
            if hasattr(self, 'browser') and self.browser:
                await self.browser.close()
        except Exception as e:
            print(f"Error closing browser: {str(e)}")
        
        try:
            if hasattr(self, 'playwright') and self.playwright:
                await self.playwright.stop()
        except Exception as e:
            print(f"Error stopping Playwright: {str(e)}")
        
        # Reset all attributes
        self.browser = None
        self.context = None
        self.page = None
        self.playwright = None
