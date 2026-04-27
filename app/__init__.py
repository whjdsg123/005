from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_mail import Mail
from config import config

db = SQLAlchemy()
login_manager = LoginManager()
mail = Mail()

login_manager.login_view = 'auth.login'
login_manager.login_message = '请先登录后再访问此页面。'
login_manager.session_protection = 'strong'

def create_app(config_name):
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    config[config_name].init_app(app) if hasattr(config[config_name], 'init_app') else None
    
    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    
    from .main import main as main_blueprint
    app.register_blueprint(main_blueprint)
    
    from .auth import auth as auth_blueprint
    app.register_blueprint(auth_blueprint, url_prefix='/auth')
    
    from .books import books as books_blueprint
    app.register_blueprint(books_blueprint, url_prefix='/books')
    
    from .budget import budget as budget_blueprint
    app.register_blueprint(budget_blueprint, url_prefix='/budget')
    
    from .digital_works import digital_works as digital_works_blueprint
    app.register_blueprint(digital_works_blueprint, url_prefix='/digital')
    
    from .reservation import reservation as reservation_blueprint
    app.register_blueprint(reservation_blueprint, url_prefix='/reservation')
    
    from .messages import messages as messages_blueprint
    app.register_blueprint(messages_blueprint, url_prefix='/messages')
    
    if not app.debug or app.config.get('ENABLE_SCHEDULER', True):
        with app.app_context():
            from .scheduler import init_scheduler
            init_scheduler(app)
    
    return app
