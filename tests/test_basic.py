import unittest
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import create_app, db
from config import Config
from app.models import User, Book, Budget

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    SECRET_KEY = 'test-secret-key'
    JWT_SECRET_KEY = 'test-jwt-secret-key'

class BasicTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.app_context = self.app.app_context()
        self.app_context.push()
        db.create_all()
        self.client = self.app.test_client()
    
    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.app_context.pop()
    
    def test_register_user(self):
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'password': 'testpass123',
            'email': 'test@example.com',
            'real_name': '测试用户'
        })
        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertIn('message', data)
        self.assertEqual(data['message'], '注册成功')
    
    def test_register_duplicate_username(self):
        self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'password': 'testpass123',
            'email': 'test1@example.com',
            'real_name': '测试用户1'
        })
        
        response = self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'password': 'testpass123',
            'email': 'test2@example.com',
            'real_name': '测试用户2'
        })
        self.assertEqual(response.status_code, 400)
    
    def test_login(self):
        self.client.post('/api/auth/register', json={
            'username': 'testuser',
            'password': 'testpass123',
            'email': 'test@example.com',
            'real_name': '测试用户'
        })
        
        response = self.client.post('/api/auth/login', json={
            'username': 'testuser',
            'password': 'testpass123'
        })
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn('access_token', data)
    
    def test_login_invalid_credentials(self):
        response = self.client.post('/api/auth/login', json={
            'username': 'nonexistent',
            'password': 'wrongpass'
        })
        self.assertEqual(response.status_code, 401)
    
    def test_get_books_unauthorized(self):
        response = self.client.get('/api/books/books')
        self.assertEqual(response.status_code, 200)
    
    def test_create_book_without_auth(self):
        response = self.client.post('/api/books/books', json={
            'title': '测试图书',
            'author': '测试作者'
        })
        self.assertEqual(response.status_code, 401)
    
    def test_budget_creation(self):
        with self.app.app_context():
            budget = Budget(
                category='文学',
                total_amount=10000.0,
                fiscal_year='2024'
            )
            db.session.add(budget)
            db.session.commit()
            
            saved_budget = Budget.query.filter_by(category='文学').first()
            self.assertIsNotNone(saved_budget)
            self.assertEqual(saved_budget.total_amount, 10000.0)
            self.assertEqual(saved_budget.remaining_amount, 10000.0)
    
    def test_user_password_hashing(self):
        user = User(
            username='hashuser',
            email='hash@example.com',
            real_name='哈希测试'
        )
        user.set_password('mypassword')
        
        self.assertNotEqual(user.password_hash, 'mypassword')
        self.assertTrue(user.check_password('mypassword'))
        self.assertFalse(user.check_password('wrongpassword'))
    
    def test_book_available_copies(self):
        book = Book(
            title='测试图书',
            author='测试作者',
            copy_number=5,
            available_copies=5
        )
        db.session.add(book)
        db.session.commit()
        
        self.assertEqual(book.available_copies, 5)
        
        book.available_copies -= 1
        db.session.commit()
        
        self.assertEqual(book.available_copies, 4)

if __name__ == '__main__':
    unittest.main()
