import hashlib
import secrets
import json
import os
from datetime import datetime, timedelta

class AuthManager:
    """Simple authentication manager using JSON file"""
    
    def __init__(self, users_file='users.json'):
        self.users_file = users_file
        self.sessions = {}
        self.load_users()
    
    def load_users(self):
        """Load users from JSON file"""
        if os.path.exists(self.users_file):
            with open(self.users_file, 'r') as f:
                self.users = json.load(f)
        else:
            self.users = {}
            self.save_users()
    
    def save_users(self):
        """Save users to JSON file"""
        with open(self.users_file, 'w') as f:
            json.dump(self.users, f, indent=2)
    
    def hash_password(self, password):
        """Hash password using SHA256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    def generate_token(self):
        """Generate secure random token"""
        return secrets.token_hex(32)
    
    def register_user(self, email, password, company_name, full_name, auth_provider='email'):
        """Register new user"""
        email = email.lower().strip()
        
        # Check if user exists
        if email in self.users:
            return False, "User already exists"
        
        # Validate
        if not email:
            return False, "Email is required"
        
        # Password validation only for email auth
        if auth_provider == 'email':
            if not password or len(password) < 6:
                return False, "Password must be at least 6 characters"
        
        if not company_name or not full_name:
            return False, "Company name and full name required"
        
        # Create user with FREE plan
        self.users[email] = {
            'password': self.hash_password(password) if password else None,
            'company_name': company_name,
            'full_name': full_name,
            'created_at': datetime.now().isoformat(),
            'plan': 'free',  # Default: FREE plan
            'auth_provider': auth_provider,  # 'email' or 'google'
            'screenings_used': 0,  # Track number of screenings
            'last_login': None,
            'plan_start_date': datetime.now().isoformat()
        }
        
        self.save_users()
        return True, "Registration successful"
    
    def register_or_login_google(self, email, full_name, google_id):
        """Register or login user via Google OAuth"""
        email = email.lower().strip()
        
        # If user exists, just login
        if email in self.users:
            # Update last login
            self.users[email]['last_login'] = datetime.now().isoformat()
            self.save_users()
            
            # Create session
            token = self.generate_token()
            self.sessions[token] = {
                'email': email,
                'created_at': datetime.now(),
                'expires_at': datetime.now() + timedelta(days=30)  # Longer for Google login
            }
            
            return True, token, "Login successful"
        
        # New user - register with Google
        company_name = full_name + "'s Company"  # Default company name
        
        self.users[email] = {
            'password': None,  # No password for Google auth
            'company_name': company_name,
            'full_name': full_name,
            'created_at': datetime.now().isoformat(),
            'plan': 'free',
            'auth_provider': 'google',
            'google_id': google_id,
            'screenings_used': 0,
            'last_login': datetime.now().isoformat(),
            'plan_start_date': datetime.now().isoformat()
        }
        
        self.save_users()
        
        # Create session
        token = self.generate_token()
        self.sessions[token] = {
            'email': email,
            'created_at': datetime.now(),
            'expires_at': datetime.now() + timedelta(days=30)
        }
        
        return True, token, "Registration successful"
    
    def login_user(self, email, password):
        """Login user and create session"""
        email = email.lower().strip()
        
        # Check if user exists
        if email not in self.users:
            return False, None, "Invalid credentials"
        
        user = self.users[email]
        
        # Check if Google user trying to login with password
        if user.get('auth_provider') == 'google':
            return False, None, "Please use 'Continue with Google' to login"
        
        # Check password
        if user['password'] != self.hash_password(password):
            return False, None, "Invalid credentials"
        
        # Create session token with LONGER expiry (30 days for permanent login)
        token = self.generate_token()
        self.sessions[token] = {
            'email': email,
            'created_at': datetime.now(),
            'expires_at': datetime.now() + timedelta(days=30)  # 30 days instead of 7
        }
        
        # Update last login
        self.users[email]['last_login'] = datetime.now().isoformat()
        self.save_users()
        
        return True, token, "Login successful"
    
    def validate_session(self, token):
        """Check if session token is valid"""
        if not token or token not in self.sessions:
            return False, None
        
        session = self.sessions[token]
        
        # Check expiry
        if datetime.now() > session['expires_at']:
            del self.sessions[token]
            return False, None
        
        return True, session['email']
    
    def logout_user(self, token):
        """Logout user by removing session"""
        if token in self.sessions:
            del self.sessions[token]
            return True
        return False
    
    def get_user_info(self, email):
        """Get user information"""
        if email in self.users:
            user_data = self.users[email].copy()
            if 'password' in user_data:
                del user_data['password']  # Don't return password
            return user_data
        return None
    
    def increment_screening_count(self, email):
        """Increment the screening count for FREE plan users"""
        if email in self.users:
            self.users[email]['screenings_used'] = self.users[email].get('screenings_used', 0) + 1
            self.save_users()
    
    def check_plan_limit(self, email, resume_count):
        """Check if user can screen more resumes based on plan"""
        user = self.users.get(email)
        if not user:
            return False, "User not found"
        
        plan = user.get('plan', 'free')
        screenings_used = user.get('screenings_used', 0)
        
        # Plan limits
        limits = {
            'free': {
                'max_screenings': 4,  # 4 screening sessions
                'max_resumes_per_session': 10  # 10 resumes per session
            },
            'pro': {
                'max_screenings': -1,  # Unlimited screenings
                'max_resumes_per_session': 100  # 100 resumes per session
            },
            'enterprise': {
                'max_screenings': -1,  # Unlimited
                'max_resumes_per_session': -1  # Unlimited resumes
            }
        }
        
        plan_limits = limits.get(plan, limits['free'])
        
        # Check screening count limit
        if plan_limits['max_screenings'] != -1:
            if screenings_used >= plan_limits['max_screenings']:
                return False, f"Free plan limit reached! You've used {screenings_used}/{plan_limits['max_screenings']} screenings. Upgrade to Pro for unlimited screenings!"
        
        # Check resumes per session limit
        if plan_limits['max_resumes_per_session'] != -1:
            if resume_count > plan_limits['max_resumes_per_session']:
                return False, f"Free plan allows max {plan_limits['max_resumes_per_session']} resumes per session. You're trying to upload {resume_count}. Upgrade to Pro!"
        
        return True, None
    
    def get_plan_info(self, email):
        """Get user's plan information and usage"""
        user = self.users.get(email)
        if not user:
            return None
        
        plan = user.get('plan', 'free')
        screenings_used = user.get('screenings_used', 0)
        
        if plan == 'free':
            return {
                'plan': 'free',
                'screenings_used': screenings_used,
                'screenings_limit': 4,
                'resumes_per_session_limit': 10,
                'screenings_remaining': max(0, 4 - screenings_used),
                'show_blur': True  # Show blur for free users
            }
        elif plan == 'pro':
            return {
                'plan': 'pro',
                'screenings_used': screenings_used,
                'screenings_limit': -1,  # Unlimited
                'resumes_per_session_limit': 100,
                'screenings_remaining': -1,  # Unlimited
                'show_blur': False
            }
        else:  # enterprise
            return {
                'plan': 'enterprise',
                'screenings_used': screenings_used,
                'screenings_limit': -1,
                'resumes_per_session_limit': -1,
                'screenings_remaining': -1,
                'show_blur': False
            }
    
    def upgrade_plan(self, email, new_plan):
        """Upgrade user's plan"""
        if email in self.users:
            if new_plan in ['free', 'pro', 'enterprise']:
                self.users[email]['plan'] = new_plan
                self.users[email]['plan_start_date'] = datetime.now().isoformat()
                # Reset screening count on upgrade
                if new_plan != 'free':
                    self.users[email]['screenings_used'] = 0
                self.save_users()
                return True
        return False
    
    def get_all_users_stats(self):
        """Get statistics of all users (for admin)"""
        total_users = len(self.users)
        
        plan_distribution = {
            'free': 0,
            'pro': 0,
            'enterprise': 0
        }
        
        google_users = 0
        email_users = 0
        
        for user in self.users.values():
            plan = user.get('plan', 'free')
            plan_distribution[plan] += 1
            
            if user.get('auth_provider') == 'google':
                google_users += 1
            else:
                email_users += 1
        
        return {
            'total_users': total_users,
            'plan_distribution': plan_distribution,
            'google_users': google_users,
            'email_users': email_users
        }