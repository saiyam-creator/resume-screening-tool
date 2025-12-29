from flask import Flask, render_template, request, jsonify, send_file, redirect, url_for, session as flask_session
import os
import PyPDF2
import docx
from werkzeug.utils import secure_filename
import re
from datetime import datetime
import io
from auth import AuthManager
from database import DatabaseManager

# Google OAuth imports
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

app = Flask(__name__)
app.secret_key = 'x7$mK9#pL2@qR5*nT8!vW3&zY6^aC4%bD1'  # Change this!
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

# Google OAuth Configuration
# REPLACE THIS WITH YOUR ACTUAL GOOGLE CLIENT ID FROM STEP 1
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID')

# Example (yours will be different):
# GOOGLE_CLIENT_ID = "123456789-abc123xyz456.apps.googleusercontent.com"

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Initialize managers
auth_manager = AuthManager()
db_manager = DatabaseManager()

# Job Keywords (keeping same as before)
JOB_KEYWORDS = {
    'Software Developer': {
        'must_have': ['python', 'java', 'javascript', 'programming', 'coding', 'software', 'development'],
        'good_to_have': ['react', 'node', 'django', 'flask', 'angular', 'vue', 'sql', 'mongodb', 'git', 'docker'],
        'bonus': ['microservices', 'devops', 'ci/cd', 'agile', 'scrum', 'rest api']
    },
    'Data Scientist': {
        'must_have': ['python', 'machine learning', 'data analysis', 'statistics', 'ml'],
        'good_to_have': ['tensorflow', 'pytorch', 'pandas', 'numpy', 'scikit-learn', 'deep learning'],
        'bonus': ['computer vision', 'big data', 'hadoop', 'spark']
    },
    'Digital Marketing': {
        'must_have': ['marketing', 'seo', 'digital', 'social media'],
        'good_to_have': ['google analytics', 'facebook ads', 'instagram', 'content marketing'],
        'bonus': ['conversion optimization', 'google ads', 'analytics']
    },
    'HR Manager': {
        'must_have': ['recruitment', 'hiring', 'hr', 'human resources'],
        'good_to_have': ['talent acquisition', 'payroll', 'employee relations', 'onboarding'],
        'bonus': ['hrms', 'labor laws', 'compensation', 'benefits']
    },
    'Business Analyst': {
        'must_have': ['business analysis', 'requirements', 'analysis'],
        'good_to_have': ['sql', 'excel', 'data analysis', 'documentation', 'stakeholder'],
        'bonus': ['power bi', 'tableau', 'process improvement']
    }
}

# [Keep all previous extraction functions - same as before]
def extract_text_from_pdf(file_path):
    text = ""
    try:
        with open(file_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            for page in pdf_reader.pages:
                text += page.extract_text() + " "
    except: pass
    return text.lower()

def extract_text_from_docx(file_path):
    text = ""
    try:
        doc = docx.Document(file_path)
        for para in doc.paragraphs:
            text += para.text + " "
    except: pass
    return text.lower()

def extract_text(file_path):
    if file_path.endswith('.pdf'):
        return extract_text_from_pdf(file_path)
    elif file_path.endswith('.docx'):
        return extract_text_from_docx(file_path)
    return ""

def extract_email(text):
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    emails = re.findall(email_pattern, text)
    return emails[0] if emails else "Not found"

def extract_phone(text):
    patterns = [r'\+?\d{1,3}[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', r'\+?\d{10,13}']
    for pattern in patterns:
        phones = re.findall(pattern, text)
        if phones: return phones[0]
    return "Not found"

def extract_experience(text):
    patterns = [r'(\d+)\+?\s*(?:years?|yrs?)\s*(?:of)?\s*(?:experience|exp)']
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches: return f"{matches[0]} years"
    return "Not specified"

def extract_education(text):
    degrees = ['phd', 'masters', 'm.tech', 'mba', 'bachelor', 'b.tech', 'b.e']
    for degree in degrees:
        if degree in text:
            return degree.upper()
    return "Not specified"

def extract_location(text):
    cities = ['mumbai', 'delhi', 'bangalore', 'hyderabad', 'chennai', 'pune']
    for city in cities:
        if city in text: return city.title()
    return "Not specified"

def extract_salary(text):
    patterns = [r'(\d+)\s*(?:lpa|lakhs?\s*per\s*annum)']
    for pattern in patterns:
        matches = re.findall(pattern, text, re.IGNORECASE)
        if matches: return f"{matches[0]} LPA"
    return "Not specified"

def extract_name(text):
    """Extract candidate name from resume (first line or after specific keywords)"""
    lines = text.split('\n')
    
    # Try first few lines
    for i, line in enumerate(lines[:5]):
        line = line.strip()
        # Skip empty lines and common headers
        if not line or len(line) < 3:
            continue
        if any(word in line.lower() for word in ['resume', 'cv', 'curriculum', 'profile', 'contact']):
            continue
        # If line looks like a name (2-4 words, each capitalized)
        words = line.split()
        if 2 <= len(words) <= 4 and all(w[0].isupper() if w else False for w in words):
            return line.title()
    
    # Fallback: look for "Name:" pattern
    for line in lines[:10]:
        if 'name' in line.lower() and ':' in line:
            name = line.split(':', 1)[1].strip()
            if len(name) > 2:
                return name.title()
    
    return "Candidate"  # Default fallback

def advanced_score_resume(resume_text, job_role, custom_skills, weights):
    keywords = JOB_KEYWORDS.get(job_role, {})
    must_have = keywords.get('must_have', [])
    good_to_have = keywords.get('good_to_have', [])
    bonus = keywords.get('bonus', [])
    
    if custom_skills:
        good_to_have.extend([s.strip().lower() for s in custom_skills.split(',')])
    
    must_matched = [k for k in must_have if k in resume_text]
    good_matched = [k for k in good_to_have if k in resume_text]
    bonus_matched = [k for k in bonus if k in resume_text]
    
    score = (len(must_matched) * weights['must_have'] + 
             len(good_matched) * weights['good_to_have'] + 
             len(bonus_matched) * weights['bonus'])
    
    return score, must_matched + good_matched + bonus_matched, {
        'must_have': must_matched,
        'good_to_have': good_matched,
        'bonus': bonus_matched
    }

def login_required(f):
    def wrapper(*args, **kwargs):
        token = flask_session.get('token')
        if not token:
            return redirect(url_for('login_page'))
        valid, email = auth_manager.validate_session(token)
        if not valid:
            flask_session.clear()
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper

@app.route('/')
def home():
    return render_template('landing.html')

@app.route('/pricing')
def pricing_page():
    return render_template('pricing.html')

@app.route('/login')
def login_page():
    return render_template('login.html', google_client_id=GOOGLE_CLIENT_ID)

@app.route('/register')
def register_page():
    return render_template('register.html', google_client_id=GOOGLE_CLIENT_ID)

@app.route('/dashboard')
@login_required
def dashboard():
    token = flask_session.get('token')
    _, email = auth_manager.validate_session(token)
    user_info = auth_manager.get_user_info(email)
    plan_info = auth_manager.get_plan_info(email)
    job_roles = list(JOB_KEYWORDS.keys())
    stats = db_manager.get_user_stats(email)
    
    return render_template('dashboard.html', 
                         user=user_info, 
                         plan_info=plan_info,
                         job_roles=job_roles,
                         stats=stats)

@app.route('/history')
@login_required
def history_page():
    token = flask_session.get('token')
    _, email = auth_manager.validate_session(token)
    history = db_manager.get_user_history(email, limit=20)
    return render_template('history.html', history=history)

@app.route('/api/register', methods=['POST'])
def api_register():
    data = request.json
    success, message = auth_manager.register_user(
        data.get('email'),
        data.get('password'),
        data.get('company_name'),
        data.get('full_name'),
        auth_provider='email'
    )
    
    if success:
        db_manager.log_activity(data.get('email'), 'User registered via email')
        return jsonify({'success': True, 'message': message})
    return jsonify({'success': False, 'error': message}), 400

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.json
    success, token, message = auth_manager.login_user(
        data.get('email'),
        data.get('password')
    )
    
    if success:
        flask_session['token'] = token
        db_manager.log_activity(data.get('email'), 'User logged in via email')
        return jsonify({'success': True, 'message': message})
    return jsonify({'success': False, 'error': message}), 401

@app.route('/api/google-login', methods=['POST'])
def api_google_login():
    """Handle Google OAuth login"""
    try:
        data = request.json
        token = data.get('credential')
        
        # Verify Google token
        idinfo = id_token.verify_oauth2_token(
            token, 
            google_requests.Request(), 
            GOOGLE_CLIENT_ID
        )
        
        # Get user info from Google
        email = idinfo['email']
        name = idinfo.get('name', email.split('@')[0])
        google_id = idinfo['sub']
        
        # Register or login
        success, session_token, message = auth_manager.register_or_login_google(
            email, name, google_id
        )
        
        if success:
            flask_session['token'] = session_token
            db_manager.log_activity(email, 'User logged in via Google')
            return jsonify({'success': True, 'message': message})
        
        return jsonify({'success': False, 'error': message}), 400
        
    except ValueError as e:
        return jsonify({'success': False, 'error': 'Invalid Google token'}), 401
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/logout', methods=['POST'])
@login_required
def api_logout():
    token = flask_session.get('token')
    _, email = auth_manager.validate_session(token)
    auth_manager.logout_user(token)
    flask_session.clear()
    db_manager.log_activity(email, 'User logged out')
    return jsonify({'success': True})

@app.route('/api/check-auth', methods=['GET'])
def check_auth():
    """Check if user is authenticated"""
    token = flask_session.get('token')
    if not token:
        return jsonify({'authenticated': False}), 401
    
    valid, email = auth_manager.validate_session(token)
    if not valid:
        return jsonify({'authenticated': False}), 401
    
    return jsonify({'authenticated': True, 'email': email})

@app.route('/api/upload', methods=['POST'])
@login_required
def api_upload():
    try:
        token = flask_session.get('token')
        _, email = auth_manager.validate_session(token)
        
        files = request.files.getlist('resumes')
        job_role = request.form.get('job_role')
        
        # Check plan limits FIRST
        can_process, error_msg = auth_manager.check_plan_limit(email, len(files))
        if not can_process:
            return jsonify({'error': error_msg, 'upgrade_required': True}), 403
        
        custom_skills = request.form.get('custom_skills', '')
        top_count = int(request.form.get('top_count', 10))
        
        weights = {
            'must_have': int(request.form.get('weight_must_have', 3)),
            'good_to_have': int(request.form.get('weight_good_to_have', 2)),
            'bonus': int(request.form.get('weight_bonus', 1))
        }
        
        session_id = db_manager.create_screening_session(
            email, job_role, len(files), top_count, custom_skills, None, None, None
        )
        
        results = []
        
        for file in files:
            if file.filename == '': continue
            
            filename = secure_filename(file.filename)
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(file_path)
            
            resume_text = extract_text(file_path)
            
            score, matched, categorized = advanced_score_resume(
                resume_text, job_role, custom_skills, weights
            )
            
            results.append({
                'filename': filename,
                'score': score,
                'matched_keywords': matched,
                'categorized_keywords': categorized,
                'total_keywords': len(matched),
                'email': extract_email(resume_text),
                'phone': extract_phone(resume_text),
                'experience': extract_experience(resume_text),
                'education': extract_education(resume_text),
                'location': extract_location(resume_text),
                'salary': extract_salary(resume_text)
            })
            
            os.remove(file_path)
        
        results.sort(key=lambda x: x['score'], reverse=True)
        top_resumes = results[:top_count]
        
        db_manager.save_resume_results(session_id, top_resumes)
        
        # Increment screening count for FREE plan users
        auth_manager.increment_screening_count(email)
        
        db_manager.log_activity(email, f'Screened {len(files)} resumes for {job_role}')
        
        # Get updated plan info
        plan_info = auth_manager.get_plan_info(email)
        
        stats = {
            'total_processed': len(results),
            'top_shown': len(top_resumes),
            'avg_score': round(sum(r['score'] for r in results) / len(results), 2) if results else 0,
            'max_score': max(r['score'] for r in results) if results else 0
        }
        
        return jsonify({
            'success': True,
            'top_resumes': top_resumes,
            'job_role': job_role,
            'stats': stats,
            'session_id': session_id,
            'plan_info': plan_info,
            'show_blur': plan_info.get('show_blur', False)  # Send blur flag
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export', methods=['POST'])
@login_required
def api_export():
    try:
        data = request.json
        resumes = data.get('resumes', [])
        job_role = data.get('job_role', 'Unknown')
        
        csv = "Rank,Filename,Score,Experience,Education,Location,Email,Phone,Matched Keywords\n"
        
        for idx, r in enumerate(resumes, 1):
            keywords = ', '.join(r.get('matched_keywords', []))
            csv += f"{idx},{r['filename']},{r['score']},{r['experience']},{r['education']},{r['location']},{r['email']},{r['phone']},\"{keywords}\"\n"
        
        output = io.BytesIO()
        output.write(csv.encode('utf-8'))
        output.seek(0)
        
        return send_file(output, mimetype='text/csv', as_attachment=True,
                        download_name=f'resumes_{job_role}_{datetime.now().strftime("%Y%m%d")}.csv')
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/create-order', methods=['POST'])
@login_required
def create_order():
    """Create Razorpay order for payment"""
    try:
        if not razorpay_client:
            return jsonify({'error': 'Payment gateway not configured. Please contact support.'}), 500
        
        token = flask_session.get('token')
        _, email = auth_manager.validate_session(token)
        user = auth_manager.get_user_info(email)
        
        data = request.json
        plan = data.get('plan')  # 'pro' or 'enterprise'
        
        # Define plan prices (in paise - INR)
        plan_prices = {
            'pro': 999900,        # ₹9,999
            'enterprise': 2999900  # ₹29,999
        }
        
        amount = plan_prices.get(plan, 999900)
        
        # Create Razorpay order
        order_data = {
            'amount': amount,
            'currency': 'INR',
            'payment_capture': 1,
            'notes': {
                'email': email,
                'plan': plan,
                'company': user.get('company_name', '')
            }
        }
        
        order = razorpay_client.order.create(data=order_data)
        
        # Log activity
        db_manager.log_activity(email, f'Initiated payment for {plan.upper()} plan')
        
        return jsonify({
            'success': True,
            'order_id': order['id'],
            'amount': order['amount'],
            'currency': order['currency'],
            'key_id': RAZORPAY_KEY_ID,
            'user_email': email,
            'user_name': user.get('full_name', ''),
            'user_phone': user.get('phone', '')
        })
        
    except Exception as e:
        print(f"Create order error: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/verify-payment', methods=['POST'])
@login_required
def verify_payment():
    """Verify Razorpay payment and upgrade user"""
    try:
        if not razorpay_client:
            return jsonify({'error': 'Payment gateway not configured'}), 500
        
        token = flask_session.get('token')
        _, email = auth_manager.validate_session(token)
        
        data = request.json
        
        # Verify payment signature
        params_dict = {
            'razorpay_order_id': data.get('order_id'),
            'razorpay_payment_id': data.get('payment_id'),
            'razorpay_signature': data.get('signature')
        }
        
        # This will raise error if signature doesn't match
        razorpay_client.utility.verify_payment_signature(params_dict)
        
        # Payment verified - upgrade user
        plan = data.get('plan')
        success = auth_manager.upgrade_plan(email, plan)
        
        if success:
            # Log activity
            db_manager.log_activity(email, f'Payment successful - Upgraded to {plan.upper()} plan')
            
            return jsonify({
                'success': True,
                'message': f'Payment successful! Your account has been upgraded to {plan.upper()} plan.'
            })
        else:
            return jsonify({'error': 'Failed to upgrade plan'}), 500
        
    except razorpay.errors.SignatureVerificationError:
        db_manager.log_activity(email, 'Payment verification failed')
        return jsonify({'error': 'Payment verification failed. Please contact support.'}), 400
    except Exception as e:
        print(f"Payment verification error: {e}")
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    print("\n" + "="*60)
    print("🎯 ResumeAI - Production Server Starting...")
    print("="*60)
    print(f"📱 Access at: http://localhost:5000")
    print(f"🔐 Google OAuth: {'Configured' if GOOGLE_CLIENT_ID != 'YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com' else 'NOT CONFIGURED'}")
    print("="*60 + "\n")
    app.run(debug=True, port=5000)