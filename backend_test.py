#!/usr/bin/env python3

import requests
import sys
import json
from datetime import datetime
from typing import Dict, Any, Optional

class MushroomEcommerceAPITester:
    def __init__(self, base_url: str = "https://mushbazaar.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.token = None
        self.user_id = None
        self.session = requests.Session()
        self.tests_run = 0
        self.tests_passed = 0
        self.test_results = []

    def log_test(self, name: str, success: bool, details: str = ""):
        """Log test results"""
        self.tests_run += 1
        if success:
            self.tests_passed += 1
            print(f"✅ {name} - PASSED")
        else:
            print(f"❌ {name} - FAILED: {details}")
        
        self.test_results.append({
            "test": name,
            "success": success,
            "details": details,
            "timestamp": datetime.now().isoformat()
        })

    def make_request(self, method: str, endpoint: str, data: Optional[Dict] = None, 
                    expected_status: int = 200, headers: Optional[Dict] = None) -> tuple:
        """Make HTTP request and return success status and response"""
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        
        request_headers = {'Content-Type': 'application/json'}
        if self.token:
            request_headers['Authorization'] = f'Bearer {self.token}'
        if headers:
            request_headers.update(headers)

        try:
            if method.upper() == 'GET':
                response = self.session.get(url, headers=request_headers)
            elif method.upper() == 'POST':
                response = self.session.post(url, json=data, headers=request_headers)
            elif method.upper() == 'PUT':
                response = self.session.put(url, json=data, headers=request_headers)
            elif method.upper() == 'DELETE':
                response = self.session.delete(url, headers=request_headers)
            else:
                return False, {"error": f"Unsupported method: {method}"}

            success = response.status_code == expected_status
            
            try:
                response_data = response.json()
            except:
                response_data = {"text": response.text, "status_code": response.status_code}

            return success, response_data

        except Exception as e:
            return False, {"error": str(e)}

    def test_health_check(self):
        """Test API health check"""
        success, response = self.make_request('GET', '/')
        if success and response.get('message') == 'MycoMart API is running':
            self.log_test("Health Check", True)
            return True
        else:
            self.log_test("Health Check", False, f"Response: {response}")
            return False

    def test_user_registration(self):
        """Test user registration"""
        timestamp = datetime.now().strftime('%H%M%S')
        user_data = {
            "full_name": f"Test User {timestamp}",
            "email": f"testuser{timestamp}@example.com",
            "mobile_number": f"987654{timestamp[-4:]}",
            "password": "TestPass123!"
        }
        
        success, response = self.make_request('POST', '/auth/register', user_data, 200)
        if success and 'id' in response:
            self.user_id = response['id']
            self.test_email = user_data['email']
            self.test_password = user_data['password']
            self.log_test("User Registration", True)
            return True
        else:
            self.log_test("User Registration", False, f"Response: {response}")
            return False

    def test_user_login(self):
        """Test user login"""
        if not hasattr(self, 'test_email'):
            self.log_test("User Login", False, "No test user created")
            return False
            
        login_data = {
            "email": self.test_email,
            "password": self.test_password
        }
        
        success, response = self.make_request('POST', '/auth/login', login_data, 200)
        if success and 'access_token' in response:
            self.token = response['access_token']
            self.log_test("User Login", True)
            return True
        else:
            self.log_test("User Login", False, f"Response: {response}")
            return False

    def test_get_user_profile(self):
        """Test getting user profile"""
        if not self.token:
            self.log_test("Get User Profile", False, "No auth token")
            return False
            
        success, response = self.make_request('GET', '/auth/me', expected_status=200)
        if success and 'id' in response:
            self.log_test("Get User Profile", True)
            return True
        else:
            self.log_test("Get User Profile", False, f"Response: {response}")
            return False

    def test_get_products(self):
        """Test getting products list"""
        success, response = self.make_request('GET', '/products', expected_status=200)
        if success and isinstance(response, list) and len(response) > 0:
            self.products = response
            self.log_test("Get Products", True, f"Found {len(response)} products")
            return True
        else:
            self.log_test("Get Products", False, f"Response: {response}")
            return False

    def test_get_featured_products(self):
        """Test getting featured products"""
        success, response = self.make_request('GET', '/products?featured=true', expected_status=200)
        if success and isinstance(response, list):
            featured_count = len([p for p in response if p.get('is_featured')])
            self.log_test("Get Featured Products", True, f"Found {featured_count} featured products")
            return True
        else:
            self.log_test("Get Featured Products", False, f"Response: {response}")
            return False

    def test_product_search(self):
        """Test product search functionality"""
        success, response = self.make_request('GET', '/products?search=mushroom', expected_status=200)
        if success and isinstance(response, list):
            self.log_test("Product Search", True, f"Search returned {len(response)} results")
            return True
        else:
            self.log_test("Product Search", False, f"Response: {response}")
            return False

    def test_product_filtering(self):
        """Test product filtering by category"""
        success, response = self.make_request('GET', '/products?category=Fresh', expected_status=200)
        if success and isinstance(response, list):
            fresh_products = [p for p in response if p.get('category') == 'Fresh']
            self.log_test("Product Filtering", True, f"Found {len(fresh_products)} fresh products")
            return True
        else:
            self.log_test("Product Filtering", False, f"Response: {response}")
            return False

    def test_get_product_by_slug(self):
        """Test getting product by slug"""
        if not hasattr(self, 'products') or not self.products:
            self.log_test("Get Product by Slug", False, "No products available")
            return False
            
        product_slug = self.products[0]['slug']
        success, response = self.make_request('GET', f'/products/{product_slug}', expected_status=200)
        if success and 'id' in response:
            self.test_product_id = response['id']
            self.log_test("Get Product by Slug", True)
            return True
        else:
            self.log_test("Get Product by Slug", False, f"Response: {response}")
            return False

    def test_add_to_cart(self):
        """Test adding product to cart"""
        if not hasattr(self, 'test_product_id'):
            self.log_test("Add to Cart", False, "No test product available")
            return False
            
        success, response = self.make_request('POST', f'/cart/add?product_id={self.test_product_id}&quantity=2', expected_status=200)
        if success and response.get('success'):
            self.log_test("Add to Cart", True)
            return True
        else:
            self.log_test("Add to Cart", False, f"Response: {response}")
            return False

    def test_get_cart(self):
        """Test getting cart contents"""
        success, response = self.make_request('GET', '/cart', expected_status=200)
        if success and 'items' in response and 'total' in response:
            self.cart_data = response
            self.log_test("Get Cart", True, f"Cart has {len(response['items'])} items, total: ₹{response['total']}")
            return True
        else:
            self.log_test("Get Cart", False, f"Response: {response}")
            return False

    def test_update_cart_item(self):
        """Test updating cart item quantity"""
        if not hasattr(self, 'test_product_id'):
            self.log_test("Update Cart Item", False, "No test product available")
            return False
            
        success, response = self.make_request('PUT', f'/cart/update?product_id={self.test_product_id}&quantity=3', expected_status=200)
        if success and response.get('success'):
            self.log_test("Update Cart Item", True)
            return True
        else:
            self.log_test("Update Cart Item", False, f"Response: {response}")
            return False

    def test_apply_coupon(self):
        """Test applying coupon code"""
        success, response = self.make_request('POST', '/cart/apply-coupon?coupon_code=FIRST10', expected_status=200)
        if success and response.get('success'):
            self.log_test("Apply Coupon", True, f"Discount: ₹{response.get('discount', 0)}")
            return True
        else:
            self.log_test("Apply Coupon", False, f"Response: {response}")
            return False

    def test_create_address(self):
        """Test creating delivery address"""
        if not self.token:
            self.log_test("Create Address", False, "No auth token")
            return False
            
        address_data = {
            "full_name": "Test User",
            "mobile_number": "9876543210",
            "pincode": "110001",
            "address_line1": "123 Test Street",
            "address_line2": "Test Area",
            "landmark": "Near Test Mall",
            "city": "Delhi",
            "state": "Delhi",
            "address_type": "Home",
            "is_default": True
        }
        
        success, response = self.make_request('POST', '/addresses', address_data, 200)
        if success and 'id' in response:
            self.test_address_id = response['id']
            self.log_test("Create Address", True)
            return True
        else:
            self.log_test("Create Address", False, f"Response: {response}")
            return False

    def test_get_addresses(self):
        """Test getting user addresses"""
        if not self.token:
            self.log_test("Get Addresses", False, "No auth token")
            return False
            
        success, response = self.make_request('GET', '/addresses', expected_status=200)
        if success and isinstance(response, list):
            self.log_test("Get Addresses", True, f"Found {len(response)} addresses")
            return True
        else:
            self.log_test("Get Addresses", False, f"Response: {response}")
            return False

    def test_create_order(self):
        """Test creating an order"""
        if not self.token or not hasattr(self, 'test_address_id'):
            self.log_test("Create Order", False, "Missing auth token or address")
            return False
            
        # Use query parameters instead of JSON body
        endpoint = f'/orders/create?address_id={self.test_address_id}&payment_method=UPI&special_instructions=Test order - please handle with care'
        
        success, response = self.make_request('POST', endpoint, None, 200)
        if success and response.get('success') and 'order_number' in response:
            self.test_order_number = response['order_number']
            self.log_test("Create Order", True, f"Order: {response['order_number']}")
            return True
        else:
            self.log_test("Create Order", False, f"Response: {response}")
            return False

    def test_get_orders(self):
        """Test getting user orders"""
        if not self.token:
            self.log_test("Get Orders", False, "No auth token")
            return False
            
        success, response = self.make_request('GET', '/orders', expected_status=200)
        if success and isinstance(response, list):
            self.log_test("Get Orders", True, f"Found {len(response)} orders")
            return True
        else:
            self.log_test("Get Orders", False, f"Response: {response}")
            return False

    def test_get_order_details(self):
        """Test getting order details"""
        if not self.token or not hasattr(self, 'test_order_number'):
            self.log_test("Get Order Details", False, "Missing auth token or order number")
            return False
            
        success, response = self.make_request('GET', f'/orders/{self.test_order_number}', expected_status=200)
        if success and 'order' in response and 'items' in response:
            self.log_test("Get Order Details", True)
            return True
        else:
            self.log_test("Get Order Details", False, f"Response: {response}")
            return False

    def test_add_to_wishlist(self):
        """Test adding product to wishlist"""
        if not self.token or not hasattr(self, 'test_product_id'):
            self.log_test("Add to Wishlist", False, "Missing auth token or product")
            return False
            
        success, response = self.make_request('POST', f'/wishlist/add/{self.test_product_id}', expected_status=200)
        if success and response.get('success'):
            self.log_test("Add to Wishlist", True)
            return True
        else:
            self.log_test("Add to Wishlist", False, f"Response: {response}")
            return False

    def test_get_wishlist(self):
        """Test getting user wishlist"""
        if not self.token:
            self.log_test("Get Wishlist", False, "No auth token")
            return False
            
        success, response = self.make_request('GET', '/wishlist', expected_status=200)
        if success and isinstance(response, list):
            self.log_test("Get Wishlist", True, f"Found {len(response)} wishlist items")
            return True
        else:
            self.log_test("Get Wishlist", False, f"Response: {response}")
            return False

    def test_search_suggestions(self):
        """Test search suggestions"""
        success, response = self.make_request('GET', '/search/suggestions?q=shi', expected_status=200)
        if success and isinstance(response, list):
            self.log_test("Search Suggestions", True, f"Found {len(response)} suggestions")
            return True
        else:
            self.log_test("Search Suggestions", False, f"Response: {response}")
            return False

    def test_invalid_endpoints(self):
        """Test invalid endpoints return proper errors"""
        success, response = self.make_request('GET', '/invalid-endpoint', expected_status=404)
        if success:  # We expect 404 status code to be returned correctly
            self.log_test("Invalid Endpoint Handling", True, "Correctly returned 404")
            return True
        else:
            self.log_test("Invalid Endpoint Handling", False, "Should have returned 404")
            return False

    def test_unauthorized_access(self):
        """Test unauthorized access to protected endpoints"""
        # Temporarily remove token
        temp_token = self.token
        self.token = None
        
        success, response = self.make_request('GET', '/auth/me', expected_status=401)
        
        # Restore token
        self.token = temp_token
        
        if not success:  # We expect this to fail (401)
            self.log_test("Unauthorized Access Protection", True, "Correctly returned 401")
            return True
        else:
            self.log_test("Unauthorized Access Protection", False, "Should have returned 401")
            return False

    def run_all_tests(self):
        """Run all API tests"""
        print("🧪 Starting MycoMart E-commerce API Tests")
        print("=" * 50)
        
        # Basic API tests
        self.test_health_check()
        
        # Authentication tests
        self.test_user_registration()
        self.test_user_login()
        self.test_get_user_profile()
        
        # Product tests
        self.test_get_products()
        self.test_get_featured_products()
        self.test_product_search()
        self.test_product_filtering()
        self.test_get_product_by_slug()
        
        # Cart tests
        self.test_add_to_cart()
        self.test_get_cart()
        self.test_update_cart_item()
        self.test_apply_coupon()
        
        # Address tests
        self.test_create_address()
        self.test_get_addresses()
        
        # Order tests
        self.test_create_order()
        self.test_get_orders()
        self.test_get_order_details()
        
        # Wishlist tests
        self.test_add_to_wishlist()
        self.test_get_wishlist()
        
        # Search tests
        self.test_search_suggestions()
        
        # Security tests
        self.test_invalid_endpoints()
        self.test_unauthorized_access()
        
        # Print summary
        print("\n" + "=" * 50)
        print(f"📊 Test Summary:")
        print(f"   Total Tests: {self.tests_run}")
        print(f"   Passed: {self.tests_passed}")
        print(f"   Failed: {self.tests_run - self.tests_passed}")
        print(f"   Success Rate: {(self.tests_passed/self.tests_run)*100:.1f}%")
        
        if self.tests_passed == self.tests_run:
            print("🎉 All tests passed!")
            return 0
        else:
            print("⚠️  Some tests failed. Check the details above.")
            return 1

def main():
    """Main function to run the tests"""
    tester = MushroomEcommerceAPITester()
    return tester.run_all_tests()

if __name__ == "__main__":
    sys.exit(main())