import sqlite3
import json
from datetime import datetime

class DatabaseManager:
    """Manage resume screening data in SQLite"""
    
    def __init__(self, db_file='resume_screening.db'):
        self.db_file = db_file
        self.init_database()
    
    def get_connection(self):
        """Get database connection"""
        conn = sqlite3.connect(self.db_file)
        conn.row_factory = sqlite3.Row  # Return rows as dictionaries
        return conn
    
    def init_database(self):
        """Initialize database tables"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Screening sessions table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS screening_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                job_role TEXT NOT NULL,
                total_resumes INTEGER DEFAULT 0,
                top_count INTEGER DEFAULT 10,
                custom_skills TEXT,
                min_experience INTEGER,
                max_experience INTEGER,
                location_filter TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Resume results table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS resume_results (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                score REAL NOT NULL,
                email TEXT,
                phone TEXT,
                experience TEXT,
                education TEXT,
                location TEXT,
                salary TEXT,
                matched_keywords TEXT,
                categorized_keywords TEXT,
                rank INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (session_id) REFERENCES screening_sessions(id)
            )
        ''')
        
        # User activity log
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS activity_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_email TEXT NOT NULL,
                action TEXT NOT NULL,
                details TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def create_screening_session(self, user_email, job_role, total_resumes, 
                                 top_count, custom_skills, min_experience, 
                                 max_experience, location_filter):
        """Create a new screening session"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO screening_sessions 
            (user_email, job_role, total_resumes, top_count, custom_skills,
             min_experience, max_experience, location_filter)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (user_email, job_role, total_resumes, top_count, custom_skills,
              min_experience, max_experience, location_filter))
        
        session_id = cursor.lastrowid
        conn.commit()
        conn.close()
        
        return session_id
    
    def save_resume_results(self, session_id, resumes):
        """Save resume screening results"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        for rank, resume in enumerate(resumes, 1):
            cursor.execute('''
                INSERT INTO resume_results
                (session_id, filename, score, email, phone, experience, 
                 education, location, salary, matched_keywords, 
                 categorized_keywords, rank)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                session_id,
                resume.get('filename'),
                resume.get('score'),
                resume.get('email'),
                resume.get('phone'),
                resume.get('experience'),
                resume.get('education'),
                resume.get('location'),
                resume.get('salary'),
                json.dumps(resume.get('matched_keywords', [])),
                json.dumps(resume.get('categorized_keywords', {})),
                rank
            ))
        
        conn.commit()
        conn.close()
    
    def log_activity(self, user_email, action, details=None):
        """Log user activity"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO activity_log (user_email, action, details)
            VALUES (?, ?, ?)
        ''', (user_email, action, details))
        
        conn.commit()
        conn.close()
    
    def get_user_history(self, user_email, limit=10):
        """Get user's screening history"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT s.*, 
                   COUNT(r.id) as results_count
            FROM screening_sessions s
            LEFT JOIN resume_results r ON s.id = r.session_id
            WHERE s.user_email = ?
            GROUP BY s.id
            ORDER BY s.created_at DESC
            LIMIT ?
        ''', (user_email, limit))
        
        sessions = []
        for row in cursor.fetchall():
            sessions.append(dict(row))
        
        conn.close()
        return sessions
    
    def get_session_results(self, session_id, user_email):
        """Get results for a specific session"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Verify session belongs to user
        cursor.execute('''
            SELECT * FROM screening_sessions 
            WHERE id = ? AND user_email = ?
        ''', (session_id, user_email))
        
        session = cursor.fetchone()
        if not session:
            conn.close()
            return None
        
        # Get results
        cursor.execute('''
            SELECT * FROM resume_results
            WHERE session_id = ?
            ORDER BY rank ASC
        ''', (session_id,))
        
        results = []
        for row in cursor.fetchall():
            result = dict(row)
            result['matched_keywords'] = json.loads(result['matched_keywords'])
            result['categorized_keywords'] = json.loads(result['categorized_keywords'])
            results.append(result)
        
        conn.close()
        
        return {
            'session': dict(session),
            'results': results
        }
    
    def get_user_stats(self, user_email):
        """Get statistics for a user"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Total sessions
        cursor.execute('''
            SELECT COUNT(*) as total_sessions,
                   SUM(total_resumes) as total_resumes_processed
            FROM screening_sessions
            WHERE user_email = ?
        ''', (user_email,))
        
        stats = dict(cursor.fetchone())
        
        # Most used job roles
        cursor.execute('''
            SELECT job_role, COUNT(*) as count
            FROM screening_sessions
            WHERE user_email = ?
            GROUP BY job_role
            ORDER BY count DESC
            LIMIT 5
        ''', (user_email,))
        
        stats['top_job_roles'] = [dict(row) for row in cursor.fetchall()]
        
        # Recent activity
        cursor.execute('''
            SELECT created_at
            FROM screening_sessions
            WHERE user_email = ?
            ORDER BY created_at DESC
            LIMIT 1
        ''', (user_email,))
        
        last_activity = cursor.fetchone()
        stats['last_activity'] = dict(last_activity)['created_at'] if last_activity else None
        
        conn.close()
        return stats
    
    def get_all_stats(self):
        """Get overall platform statistics (for admin)"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Total sessions and resumes
        cursor.execute('''
            SELECT COUNT(*) as total_sessions,
                   SUM(total_resumes) as total_resumes_processed
            FROM screening_sessions
        ''')
        
        stats = dict(cursor.fetchone())
        
        # Sessions per day (last 7 days)
        cursor.execute('''
            SELECT DATE(created_at) as date, COUNT(*) as count
            FROM screening_sessions
            WHERE created_at >= datetime('now', '-7 days')
            GROUP BY DATE(created_at)
            ORDER BY date DESC
        ''')
        
        stats['sessions_per_day'] = [dict(row) for row in cursor.fetchall()]
        
        conn.close()
        return stats
    
    def search_resumes(self, user_email, search_term):
        """Search through resume results"""
        conn = self.get_connection()
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT r.*, s.job_role, s.created_at as session_date
            FROM resume_results r
            JOIN screening_sessions s ON r.session_id = s.id
            WHERE s.user_email = ? AND (
                r.filename LIKE ? OR
                r.email LIKE ? OR
                r.education LIKE ? OR
                r.location LIKE ?
            )
            ORDER BY r.created_at DESC
            LIMIT 50
        ''', (user_email, f'%{search_term}%', f'%{search_term}%', 
              f'%{search_term}%', f'%{search_term}%'))
        
        results = []
        for row in cursor.fetchall():
            result = dict(row)
            result['matched_keywords'] = json.loads(result['matched_keywords'])
            result['categorized_keywords'] = json.loads(result['categorized_keywords'])
            results.append(result)
        
        conn.close()
        return results