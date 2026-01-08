#!/usr/bin/env python3
"""
Additional Backend API Tests for edge cases and error handling
"""

import requests
import json

# Configuration
BACKEND_URL = "https://taxdocs-portal-1.preview.emergentagent.com/api"

ADMIN_CREDENTIALS = {
    "username": "admin",
    "password": "PreciseoAdmin2024!"
}

def test_unauthorized_access():
    """Test that admin endpoints require authentication"""
    print("Testing unauthorized access to admin endpoints...")
    
    endpoints = [
        "/admin/dashboard",
        "/admin/clients", 
        "/admin/clients/PTX100AD806/documents",
        "/admin/documents/download/test123"
    ]
    
    for endpoint in endpoints:
        response = requests.get(f"{BACKEND_URL}{endpoint}")
        if response.status_code == 401:
            print(f"✅ {endpoint}: Correctly requires authentication")
        else:
            print(f"❌ {endpoint}: Expected 401, got {response.status_code}")

def test_invalid_client_id():
    """Test admin endpoints with invalid client ID"""
    print("\nTesting invalid client ID handling...")
    
    # Get admin token
    login_response = requests.post(f"{BACKEND_URL}/admin/login", json=ADMIN_CREDENTIALS)
    if login_response.status_code != 200:
        print("❌ Could not get admin token")
        return
        
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    invalid_client_id = "INVALID123"
    
    # Test invalid client documents
    response = requests.get(f"{BACKEND_URL}/admin/clients/{invalid_client_id}/documents", headers=headers)
    if response.status_code == 404:
        print(f"✅ Client documents: Correctly returns 404 for invalid client")
    else:
        print(f"❌ Client documents: Expected 404, got {response.status_code}")
    
    # Test invalid client export
    response = requests.get(f"{BACKEND_URL}/admin/clients/{invalid_client_id}/export", headers=headers)
    if response.status_code == 404:
        print(f"✅ Client export: Correctly returns 404 for invalid client")
    else:
        print(f"❌ Client export: Expected 404, got {response.status_code}")

def test_invalid_document_id():
    """Test document download with invalid document ID"""
    print("\nTesting invalid document ID handling...")
    
    # Get admin token
    login_response = requests.post(f"{BACKEND_URL}/admin/login", json=ADMIN_CREDENTIALS)
    if login_response.status_code != 200:
        print("❌ Could not get admin token")
        return
        
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    
    invalid_doc_id = "invalid_document_id_123"
    response = requests.get(f"{BACKEND_URL}/admin/documents/download/{invalid_doc_id}", headers=headers)
    
    if response.status_code == 404:
        print(f"✅ Document download: Correctly returns 404 for invalid document")
    else:
        print(f"❌ Document download: Expected 404, got {response.status_code}")

def test_api_health():
    """Test basic API health endpoints"""
    print("\nTesting API health endpoints...")
    
    # Test root endpoint
    response = requests.get(f"{BACKEND_URL}/")
    if response.status_code == 200:
        data = response.json()
        if "message" in data and "status" in data:
            print("✅ Root endpoint: Working correctly")
        else:
            print("❌ Root endpoint: Invalid response format")
    else:
        print(f"❌ Root endpoint: HTTP {response.status_code}")
    
    # Test health endpoint
    response = requests.get(f"{BACKEND_URL}/health")
    if response.status_code == 200:
        data = response.json()
        if "status" in data and "timestamp" in data:
            print("✅ Health endpoint: Working correctly")
        else:
            print("❌ Health endpoint: Invalid response format")
    else:
        print(f"❌ Health endpoint: HTTP {response.status_code}")

def main():
    print("Running Additional Backend API Tests")
    print("="*50)
    
    test_unauthorized_access()
    test_invalid_client_id()
    test_invalid_document_id()
    test_api_health()
    
    print("\nAdditional tests completed!")

if __name__ == "__main__":
    main()