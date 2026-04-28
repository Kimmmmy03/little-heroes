import requests
import os
from dotenv import load_dotenv

load_dotenv()

# Get API key
api_key = os.getenv("RUNWAY_API_KEY")

print("="*50)
print("🔑 Runway API Key Tester")
print("="*50)

if not api_key:
    print("❌ No RUNWAY_API_KEY found in .env file!")
    print("\nMake sure your .env file has:")
    print("RUNWAY_API_KEY=your_key_here")
    exit(1)

print(f"✅ API Key found: {api_key[:10]}...{api_key[-5:]}")
print(f"   Length: {len(api_key)} characters")
print()

# Test 1: Check account info
print("Test 1: Checking account info...")
headers = {
    "Authorization": f"Bearer {api_key}",
    "X-Runway-Version": "2024-11-06"
}

try:
    response = requests.get(
        "https://api.runwayml.com/v1/user",
        headers=headers,
        timeout=10
    )
    
    print(f"Status Code: {response.status_code}")
    
    if response.status_code == 200:
        print("✅ API Key is VALID!")
        data = response.json()
        print(f"   Account: {data.get('email', 'N/A')}")
        print(f"   Credits: {data.get('credits', 'N/A')}")
    elif response.status_code == 401:
        print("❌ API Key is INVALID or EXPIRED")
        print(f"   Response: {response.text}")
        print("\n💡 Solutions:")
        print("   1. Generate a new API key at: https://app.runwayml.com/")
        print("   2. Make sure you copied the ENTIRE key")
        print("   3. Check if your key has expired")
    else:
        print(f"⚠️ Unexpected response: {response.status_code}")
        print(f"   {response.text}")
        
except requests.exceptions.RequestException as e:
    print(f"❌ Connection error: {e}")

print("\n" + "="*50)