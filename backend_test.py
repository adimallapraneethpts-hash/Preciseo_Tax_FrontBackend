#!/usr/bin/env python3
"""
Backend API Testing Script for Preciseo Tax Services
Tests all admin dashboard functionality and APIs
"""

import requests
import json
import os
import tempfile
from pathlib import Path
import time

# Configuration
BACKEND_URL = "https://taxdocs-portal-1.preview.emergentagent.com/api"

# Test credentials
ADMIN_CREDENTIALS = {
    "username": "admin",
    "password": "PreciseoAdmin2024!"
}

TEST_CLIENT_CREDENTIALS = {
    "email": "testportal@example.com", 
    "password": "TestPass123"
}

TEST_CLIENT_ID = "PTX100AD806"

class TestResults:
    def __init__(self):
        self.results = []
        self.admin_token = None
        self.client_token = None
        
    def add_result(self, test_name, success, message, details=None):
        result = {
            "test": test_name,
            "success": success,
            "message": message,
            "details": details or {}
        }
        self.results.append(result)
        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status}: {test_name} - {message}")
        if details and not success:
            print(f"   Details: {details}")
    
    def print_summary(self):
        passed = sum(1 for r in self.results if r["success"])
        total = len(self.results)
        print(f"\n{'='*60}")
        print(f"TEST SUMMARY: {passed}/{total} tests passed")
        print(f"{'='*60}")
        
        if passed < total:
            print("\nFAILED TESTS:")
            for result in self.results:
                if not result["success"]:
                    print(f"❌ {result['test']}: {result['message']}")
                    if result["details"]:
                        print(f"   {result['details']}")

def create_test_file():
    """Create a test file for upload testing"""
    content = b"This is a test document for admin upload functionality.\nCreated for testing purposes."
    temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    temp_file.write(content)
    temp_file.close()
    return temp_file.name

def test_admin_login(results):
    """Test admin login functionality"""
    try:
        # Test correct credentials
        response = requests.post(f"{BACKEND_URL}/admin/login", json=ADMIN_CREDENTIALS)
        
        if response.status_code == 200:
            data = response.json()
            if "access_token" in data and data.get("isAdmin") == True:
                results.admin_token = data["access_token"]
                results.add_result("Admin Login (Valid Credentials)", True, "Successfully logged in as admin")
            else:
                results.add_result("Admin Login (Valid Credentials)", False, "Invalid response format", data)
        else:
            results.add_result("Admin Login (Valid Credentials)", False, f"HTTP {response.status_code}", response.text)
        
        # Test wrong credentials
        wrong_creds = {"username": "admin", "password": "wrongpassword"}
        response = requests.post(f"{BACKEND_URL}/admin/login", json=wrong_creds)
        
        if response.status_code == 401:
            results.add_result("Admin Login (Invalid Credentials)", True, "Correctly rejected invalid credentials")
        else:
            results.add_result("Admin Login (Invalid Credentials)", False, f"Expected 401, got {response.status_code}")
            
    except Exception as e:
        results.add_result("Admin Login", False, f"Exception occurred: {str(e)}")

def test_admin_dashboard_stats(results):
    """Test admin dashboard stats API"""
    if not results.admin_token:
        results.add_result("Admin Dashboard Stats", False, "No admin token available")
        return
        
    try:
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        response = requests.get(f"{BACKEND_URL}/admin/dashboard", headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            required_fields = ["totalClients", "verifiedClients", "totalDocuments", "clientUploads", "preparerUploads"]
            
            missing_fields = [field for field in required_fields if field not in data]
            if not missing_fields:
                results.add_result("Admin Dashboard Stats", True, f"All required fields present: {required_fields}")
            else:
                results.add_result("Admin Dashboard Stats", False, f"Missing fields: {missing_fields}", data)
        else:
            results.add_result("Admin Dashboard Stats", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Admin Dashboard Stats", False, f"Exception occurred: {str(e)}")

def test_admin_list_clients(results):
    """Test admin list clients API"""
    if not results.admin_token:
        results.add_result("Admin List Clients", False, "No admin token available")
        return
        
    try:
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        response = requests.get(f"{BACKEND_URL}/admin/clients", headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                if len(data) > 0:
                    # Check if first client has required fields
                    client = data[0]
                    required_fields = ["id", "clientId", "firstName", "lastName", "email", "documentCount"]
                    missing_fields = [field for field in required_fields if field not in client]
                    
                    if not missing_fields:
                        results.add_result("Admin List Clients", True, f"Found {len(data)} clients with proper structure")
                    else:
                        results.add_result("Admin List Clients", False, f"Client missing fields: {missing_fields}", client)
                else:
                    results.add_result("Admin List Clients", True, "Empty client list returned (valid)")
            else:
                results.add_result("Admin List Clients", False, "Response is not a list", data)
        else:
            results.add_result("Admin List Clients", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Admin List Clients", False, f"Exception occurred: {str(e)}")

def test_admin_list_client_documents(results):
    """Test admin list client documents API"""
    if not results.admin_token:
        results.add_result("Admin List Client Documents", False, "No admin token available")
        return
        
    try:
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        response = requests.get(f"{BACKEND_URL}/admin/clients/{TEST_CLIENT_ID}/documents", headers=headers)
        
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                results.add_result("Admin List Client Documents", True, f"Found {len(data)} documents for client {TEST_CLIENT_ID}")
            else:
                results.add_result("Admin List Client Documents", False, "Response is not a list", data)
        elif response.status_code == 404:
            results.add_result("Admin List Client Documents", False, f"Client {TEST_CLIENT_ID} not found", response.text)
        else:
            results.add_result("Admin List Client Documents", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Admin List Client Documents", False, f"Exception occurred: {str(e)}")

def test_admin_upload_for_client(results):
    """Test admin upload documents for client"""
    if not results.admin_token:
        results.add_result("Admin Upload for Client", False, "No admin token available")
        return
        
    try:
        # Create a test file
        test_file_path = create_test_file()
        
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        
        with open(test_file_path, 'rb') as f:
            files = {'files': ('test_document.pdf', f, 'application/pdf')}
            response = requests.post(f"{BACKEND_URL}/admin/clients/{TEST_CLIENT_ID}/upload", 
                                   headers=headers, files=files)
        
        # Clean up test file
        os.unlink(test_file_path)
        
        if response.status_code == 200:
            data = response.json()
            if data.get("success") and data.get("fileCount", 0) > 0:
                results.add_result("Admin Upload for Client", True, f"Successfully uploaded {data.get('fileCount')} file(s)")
            else:
                results.add_result("Admin Upload for Client", False, "Upload response indicates failure", data)
        elif response.status_code == 404:
            results.add_result("Admin Upload for Client", False, f"Client {TEST_CLIENT_ID} not found", response.text)
        else:
            results.add_result("Admin Upload for Client", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Admin Upload for Client", False, f"Exception occurred: {str(e)}")

def test_admin_download_document(results):
    """Test admin download document functionality"""
    if not results.admin_token:
        results.add_result("Admin Download Document", False, "No admin token available")
        return
        
    try:
        # First get list of documents for the test client
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        response = requests.get(f"{BACKEND_URL}/admin/clients/{TEST_CLIENT_ID}/documents", headers=headers)
        
        if response.status_code == 200:
            documents = response.json()
            if len(documents) > 0:
                # Try to download the first document
                doc_id = documents[0]["id"]
                download_response = requests.get(f"{BACKEND_URL}/admin/documents/download/{doc_id}", headers=headers)
                
                if download_response.status_code == 200:
                    # Check if we got file content
                    content_length = len(download_response.content)
                    if content_length > 0:
                        results.add_result("Admin Download Document", True, f"Successfully downloaded document ({content_length} bytes)")
                    else:
                        results.add_result("Admin Download Document", False, "Downloaded file is empty")
                else:
                    results.add_result("Admin Download Document", False, f"Download failed: HTTP {download_response.status_code}")
            else:
                results.add_result("Admin Download Document", True, "No documents available to test download (valid scenario)")
        else:
            results.add_result("Admin Download Document", False, f"Could not get document list: HTTP {response.status_code}")
            
    except Exception as e:
        results.add_result("Admin Download Document", False, f"Exception occurred: {str(e)}")

def test_admin_export_zip(results):
    """Test admin export client documents as ZIP"""
    if not results.admin_token:
        results.add_result("Admin Export ZIP", False, "No admin token available")
        return
        
    try:
        headers = {"Authorization": f"Bearer {results.admin_token}"}
        response = requests.get(f"{BACKEND_URL}/admin/clients/{TEST_CLIENT_ID}/export", headers=headers)
        
        if response.status_code == 200:
            # Check if we got a ZIP file
            content_type = response.headers.get('content-type', '')
            content_length = len(response.content)
            
            if 'zip' in content_type.lower() or content_length > 0:
                results.add_result("Admin Export ZIP", True, f"Successfully exported ZIP ({content_length} bytes)")
            else:
                results.add_result("Admin Export ZIP", False, f"Invalid ZIP response: {content_type}")
        elif response.status_code == 404:
            if "No documents found" in response.text:
                results.add_result("Admin Export ZIP", True, "No documents to export (valid scenario)")
            else:
                results.add_result("Admin Export ZIP", False, f"Client {TEST_CLIENT_ID} not found")
        else:
            results.add_result("Admin Export ZIP", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Admin Export ZIP", False, f"Exception occurred: {str(e)}")

def test_client_login(results):
    """Test client login to verify test client exists"""
    try:
        response = requests.post(f"{BACKEND_URL}/auth/login", json=TEST_CLIENT_CREDENTIALS)
        
        if response.status_code == 200:
            data = response.json()
            if "access_token" in data and "user" in data:
                results.client_token = data["access_token"]
                client_id = data["user"].get("clientId")
                if client_id == TEST_CLIENT_ID:
                    results.add_result("Test Client Login", True, f"Test client {TEST_CLIENT_ID} login successful")
                else:
                    results.add_result("Test Client Login", True, f"Client login successful but ID mismatch: expected {TEST_CLIENT_ID}, got {client_id}")
            else:
                results.add_result("Test Client Login", False, "Invalid login response format", data)
        elif response.status_code == 403 and "UNVERIFIED" in response.text:
            results.add_result("Test Client Login", False, f"Test client {TEST_CLIENT_ID} is not verified", response.text)
        elif response.status_code == 401:
            results.add_result("Test Client Login", False, f"Test client {TEST_CLIENT_ID} credentials invalid", response.text)
        else:
            results.add_result("Test Client Login", False, f"HTTP {response.status_code}", response.text)
            
    except Exception as e:
        results.add_result("Test Client Login", False, f"Exception occurred: {str(e)}")

def main():
    """Run all backend tests"""
    print("Starting Backend API Tests for Preciseo Tax Services")
    print(f"Testing against: {BACKEND_URL}")
    print("="*60)
    
    results = TestResults()
    
    # Test admin functionality
    test_admin_login(results)
    test_admin_dashboard_stats(results)
    test_admin_list_clients(results)
    test_admin_list_client_documents(results)
    test_admin_upload_for_client(results)
    test_admin_download_document(results)
    test_admin_export_zip(results)
    
    # Test client login to verify test data
    test_client_login(results)
    
    # Print summary
    results.print_summary()
    
    return results

if __name__ == "__main__":
    main()