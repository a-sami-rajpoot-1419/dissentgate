"""Diagnostic test for registration"""
import sys
import os

# Set environment variables directly (since we can't use .env in this context)
os.environ["SUPABASE_PROJECT_URL"] = "https://qzzcpwdloxsxmjhslqup.supabase.co"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "REDACTED_SUPABASE_KEY"
os.environ["SUPABASE_ANON_KEY"] = "REDACTED_SUPABASE_KEY"

sys.path.insert(0, r'c:\Sami\DissentGate')

from backend.db.supabase_client import SupabaseClient

print("Testing Supabase client connection...")

try:
    client = SupabaseClient()
    print("✓ Supabase client initialized")
    
    # Step 1: Check if user exists
    email = "testuser@example.com"
    exists = client.user_exists(email)
    print(f"✓ user_exists returned: {exists}")
    
    # Step 2: Try to auth sign up
    try:
        auth_response = client.auth_client.auth.sign_up({
            "email": email,
            "password": "TestPass123!",
        })
        auth_id = auth_response.user.id
        print(f"✓ Auth user created with ID: {auth_id}")
    except Exception as auth_error:
        print(f"✗ Auth error: {auth_error}")
        exit(1)
    
    # Step 3: Create user profile
    try:
        profile = client.create_user(
            auth_id=auth_id,
            email=email,
            full_name="Test User",
            role="user"
        )
        print(f"✓ User profile created: {profile}")
    except Exception as profile_error:
        print(f"✗ Profile error: {profile_error}")
        exit(1)
        
    print("\n✓ All tests passed!")
    
except Exception as e:
    print(f"✗ Error: {e}")
    import traceback
    traceback.print_exc()
